"""ASS subtitle generator driven by user-configurable (mode, font, size).

Two user-visible axes combine into the final look:

    caption_mode   normal        → one Dialogue line per phrase
                   highlighted   → per-word overlay; active word is coloured
    font_family    montserrat (default) | inter | poppins | system
    caption_size   responsive_medium — scales with output resolution so
                   captions never overflow the safe area on 1080×1920 /
                   1080×1080 / 1920×1080.

Also emits a plain `.srt` file when the caller passes `srt_out=...`, so the
render pipeline can ship captions alongside the video when the user opts out
of burning them in.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from clipforge.models import (
    CaptionMode,
    CaptionPosition,
    CaptionSize,
    FontFamily,
    Word,
)

# Phrase chunking tuned for mobile short-form: 2–6 readable words per screen.
# Punctuation forces a flush so captions stay grammatically whole.
PHRASE_MIN_WORDS = 2
PHRASE_MAX_WORDS = 6
PHRASE_MAX_SEC = 2.2
_PHRASE_BREAK_CHARS = ".!?,;:"

# Hard cap on characters per caption line. libass wraps automatically, but
# setting this is a backstop when a single word is very long.
_MAX_LINE_CHARS = 28


# ---------------------------------------------------------------------------
# Font registry
# ---------------------------------------------------------------------------
# Values are the libass/ffmpeg fontname strings that match either the bundled
# TTFs (see clipforge/fonts) or the system fallback. "system" resolves to the
# macOS default; libass will substitute if a requested face isn't installed.

_FONT_NAMES: dict[FontFamily, str] = {
    FontFamily.montserrat: "Montserrat",
    FontFamily.inter: "Inter",
    FontFamily.poppins: "Poppins",
    FontFamily.system: "SF Pro Text",
}


def font_name(family: FontFamily) -> str:
    return _FONT_NAMES[family]


# ---------------------------------------------------------------------------
# Responsive sizing
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _SizeProfile:
    # Fraction of the video's *shorter* edge used for the font size. Scaling
    # off the shorter edge means a 1080-wide vertical renders the same size
    # as a 1080-tall square — captions don't explode on landscape.
    font_ratio: float
    # Outline and shadow scale with font size to stay readable on busy bg.
    outline_ratio: float
    shadow_ratio: float
    # Inner margin (percentage of width) — keeps captions clear of the safe
    # area so they never touch the edges.
    horizontal_margin_ratio: float
    # Vertical margin from the anchored edge (bottom / top). Ignored for
    # center alignment.
    vertical_margin_ratio: float


_SIZE_PROFILES: dict[CaptionSize, _SizeProfile] = {
    CaptionSize.responsive_medium: _SizeProfile(
        font_ratio=0.055,           # 1080 → 59px, safely within mobile safe area
        outline_ratio=0.05,         # ~3px stroke at 59px font
        shadow_ratio=0.02,
        horizontal_margin_ratio=0.08,  # 8% gutter each side → ~86px @ 1080
        vertical_margin_ratio=0.12,    # 12% from the bottom → ~230px @ 1920
    ),
}


@dataclass(frozen=True)
class _Metrics:
    fontsize: int
    outline: float
    shadow: float
    margin_lr: int
    margin_v: int


def _compute_metrics(
    size: CaptionSize, resolution: tuple[int, int], position: CaptionPosition
) -> _Metrics:
    profile = _SIZE_PROFILES[size]
    width, height = resolution
    short_edge = min(width, height)
    fontsize = max(40, round(short_edge * profile.font_ratio))
    outline = max(1.5, fontsize * profile.outline_ratio)
    shadow = max(0.0, fontsize * profile.shadow_ratio)
    margin_lr = max(24, round(width * profile.horizontal_margin_ratio))
    if position == CaptionPosition.center:
        margin_v = 0
    else:
        margin_v = max(48, round(height * profile.vertical_margin_ratio))
    return _Metrics(
        fontsize=fontsize,
        outline=outline,
        shadow=shadow,
        margin_lr=margin_lr,
        margin_v=margin_v,
    )


# ---------------------------------------------------------------------------
# Colours (&HAABBGGRR)
# ---------------------------------------------------------------------------

_PRIMARY_COLOUR = "&H00FFFFFF"        # white body
_HIGHLIGHT_COLOUR = "&H0000F0FF"      # saturated yellow (BGR = FF F0 00)
_OUTLINE_COLOUR = "&H00000000"        # black stroke
_BACK_COLOUR = "&H00000000"           # shadow


# ---------------------------------------------------------------------------
# ASS header helpers
# ---------------------------------------------------------------------------

_ALIGNMENT: dict[CaptionPosition, int] = {
    CaptionPosition.bottom: 2,
    CaptionPosition.center: 5,
    CaptionPosition.top: 8,
}


def _script_info(width: int, height: int) -> str:
    # `WrapStyle: 0` = smart wrap — prefer breaking at the lower of two lines.
    # `ScaledBorderAndShadow: yes` keeps stroke thickness proportional when
    # the clip is played back scaled (Reels, TikTok previews).
    return (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "ScaledBorderAndShadow: yes\n"
        "WrapStyle: 0\n"
    )


def _style_section(
    font: FontFamily, metrics: _Metrics, position: CaptionPosition
) -> str:
    alignment = _ALIGNMENT[position]
    return (
        "\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Clip,{font_name(font)},{metrics.fontsize},"
        f"{_PRIMARY_COLOUR},{_PRIMARY_COLOUR},{_OUTLINE_COLOUR},{_BACK_COLOUR},"
        f"1,0,0,0,100,100,0,0,1,"
        f"{metrics.outline:.2f},{metrics.shadow:.2f},{alignment},"
        f"{metrics.margin_lr},{metrics.margin_lr},{metrics.margin_v},1\n"
    )


def _events_header() -> str:
    return (
        "\n[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text\n"
    )


# ---------------------------------------------------------------------------
# Time / text helpers
# ---------------------------------------------------------------------------

def _fmt_ass_time(t: float) -> str:
    if t < 0:
        t = 0.0
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t - h * 3600 - m * 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _fmt_srt_time(t: float) -> str:
    if t < 0:
        t = 0.0
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t - h * 3600 - m * 60
    whole = int(s)
    ms = round((s - whole) * 1000)
    return f"{h:02d}:{m:02d}:{whole:02d},{ms:03d}"


def _token(word: Word) -> str:
    return word.text.strip().upper()


def _ends_phrase(text: str) -> bool:
    stripped = text.strip().rstrip("\"')]")
    return bool(stripped) and stripped[-1] in _PHRASE_BREAK_CHARS


# ---------------------------------------------------------------------------
# Phrase chunking — break on punctuation / word cap / time cap / line length
# ---------------------------------------------------------------------------

def _chunk_words(words: list[Word]) -> list[list[Word]]:
    phrases: list[list[Word]] = []
    buf: list[Word] = []
    buf_start: float | None = None
    buf_chars = 0
    for w in words:
        if buf_start is None:
            buf_start = w.start
            buf_chars = 0
        buf.append(w)
        running = w.end - buf_start
        buf_chars += len(_token(w)) + 1  # +1 for space
        hit_word_cap = len(buf) >= PHRASE_MAX_WORDS
        hit_time_cap = running >= PHRASE_MAX_SEC
        hit_punct = _ends_phrase(w.text) and len(buf) >= PHRASE_MIN_WORDS
        hit_line_cap = buf_chars >= _MAX_LINE_CHARS * 2 and len(buf) >= PHRASE_MIN_WORDS
        if hit_word_cap or hit_time_cap or hit_punct or hit_line_cap:
            phrases.append(buf)
            buf = []
            buf_start = None
            buf_chars = 0
    if buf:
        phrases.append(buf)
    return phrases


# ---------------------------------------------------------------------------
# Dialogue builders
# ---------------------------------------------------------------------------

def _build_normal(phrase: list[Word], clip_start: float) -> list[str]:
    first = phrase[0].start - clip_start
    last = phrase[-1].end - clip_start
    text = " ".join(_token(w) for w in phrase)
    return [
        f"Dialogue: 0,{_fmt_ass_time(first)},{_fmt_ass_time(last)},Clip,,0,0,0,,{text}"
    ]


def _build_highlighted(phrase: list[Word], clip_start: float) -> list[str]:
    """Emit one Dialogue line per word; the active word uses highlight colour.

    Every line shows the full phrase text; the i-th line runs only while the
    i-th word is being spoken and recolours that word. This gives a true
    "only the current word is highlighted" effect without relying on libass
    karaoke timing quirks.
    """
    tokens = [_token(w) for w in phrase]
    lines: list[str] = []
    for i, w in enumerate(phrase):
        # Guard against zero-duration words (faster-whisper occasionally
        # emits them at the head of a segment).
        w_start = max(w.start, phrase[0].start)
        w_end = max(w.end, w_start + 0.05)
        start_t = w_start - clip_start
        end_t = w_end - clip_start
        parts: list[str] = []
        for j, tok in enumerate(tokens):
            if j == i:
                parts.append(f"{{\\c{_HIGHLIGHT_COLOUR}}}{tok}{{\\c{_PRIMARY_COLOUR}}}")
            else:
                parts.append(tok)
            if j != len(tokens) - 1:
                parts.append(" ")
        lines.append(
            f"Dialogue: 0,{_fmt_ass_time(start_t)},{_fmt_ass_time(end_t)},Clip,,0,0,0,,"
            f"{''.join(parts)}"
        )
    return lines


_BUILDERS = {
    CaptionMode.normal: _build_normal,
    CaptionMode.highlighted: _build_highlighted,
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def write_ass(
    words: list[Word],
    clip_start: float,
    out: Path,
    *,
    mode: CaptionMode = CaptionMode.normal,
    font: FontFamily = FontFamily.montserrat,
    size: CaptionSize = CaptionSize.responsive_medium,
    position: CaptionPosition = CaptionPosition.bottom,
    resolution: tuple[int, int] = (1080, 1920),
) -> Path:
    """Write an ASS file whose timeline is relative to `clip_start`.

    `resolution` is the output video size — PlayRes matches it so pixel
    units in the style (fontsize, margins, outline) render identically
    across aspect ratios.
    """
    width, height = resolution
    metrics = _compute_metrics(size, resolution, position)
    build = _BUILDERS[mode]

    out.parent.mkdir(parents=True, exist_ok=True)

    lines: list[str] = [
        _script_info(width, height),
        _style_section(font, metrics, position),
        _events_header(),
    ]
    for phrase in _chunk_words(words):
        for dialogue in build(phrase, clip_start):
            lines.append(dialogue + "\n")

    out.write_text("".join(lines), encoding="utf-8")
    return out


def write_srt(
    words: list[Word],
    clip_start: float,
    out: Path,
) -> Path:
    """Write a plain SRT file (no styling) for external editors.

    Phrases are chunked using the same rules as `write_ass`. Word-level
    highlighting is flattened — SRT has no markup for per-word colour.
    """
    out.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for idx, phrase in enumerate(_chunk_words(words), start=1):
        start = max(0.0, phrase[0].start - clip_start)
        end = max(start + 0.05, phrase[-1].end - clip_start)
        text = " ".join(w.text.strip() for w in phrase)
        lines.append(f"{idx}\n{_fmt_srt_time(start)} --> {_fmt_srt_time(end)}\n{text}\n\n")
    out.write_text("".join(lines), encoding="utf-8")
    return out
