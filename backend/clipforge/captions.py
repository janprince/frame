"""ASS subtitle generator driven by composable caption controls.

Two user-visible axes combine into the final look:

    caption_mode   normal        → one Dialogue line per phrase
                   highlighted   → per-word overlay; active word is coloured
    font_family    montserrat (default) | inter | poppins | system
    caption_size   responsive small / medium / large profiles
    caption_case   uppercase | sentence
    accent         gold | yellow | cyan | white
    background     outline-only | translucent phrase backplate

All size profiles scale with output resolution so captions stay inside the
safe area on 1080×1920 / 1080×1080 / 1920×1080.

Also emits a plain `.srt` file when the caller passes `srt_out=...`, so the
render pipeline can ship captions alongside the video when the user opts out
of burning them in.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from clipforge.models import (
    CaptionAccent,
    CaptionBackground,
    CaptionCase,
    CaptionMode,
    CaptionPosition,
    CaptionSize,
    FontFamily,
    VerticalTemplate,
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
    CaptionSize.responsive_small: _SizeProfile(
        font_ratio=0.046,
        outline_ratio=0.05,
        shadow_ratio=0.02,
        horizontal_margin_ratio=0.09,
        vertical_margin_ratio=0.12,
    ),
    CaptionSize.responsive_medium: _SizeProfile(
        font_ratio=0.055,           # 1080 → 59px, safely within mobile safe area
        outline_ratio=0.05,         # ~3px stroke at 59px font
        shadow_ratio=0.02,
        horizontal_margin_ratio=0.08,  # 8% gutter each side → ~86px @ 1080
        vertical_margin_ratio=0.12,    # 12% from the bottom → ~230px @ 1920
    ),
    CaptionSize.responsive_large: _SizeProfile(
        font_ratio=0.066,
        outline_ratio=0.05,
        shadow_ratio=0.02,
        horizontal_margin_ratio=0.07,
        vertical_margin_ratio=0.12,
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


def _metrics_for_template(
    metrics: _Metrics, vertical_template: VerticalTemplate
) -> _Metrics:
    """Apply template-owned vertical anchors without changing user sizing.

    Teaching captions sit just below the landscape frame instead of at the
    bottom of the 9:16 canvas. Social Focus captions sit inside the lower part
    of its portrait picture, above the platform-account/control safe area.
    """
    margin_v = metrics.margin_v
    if vertical_template == VerticalTemplate.teaching:
        margin_v = 520
    elif vertical_template == VerticalTemplate.social_focus:
        margin_v = 430
    return _Metrics(
        fontsize=metrics.fontsize,
        outline=metrics.outline,
        shadow=metrics.shadow,
        margin_lr=metrics.margin_lr,
        margin_v=margin_v,
    )


# ---------------------------------------------------------------------------
# Colours (&HAABBGGRR)
# ---------------------------------------------------------------------------

_PRIMARY_COLOUR = "&H00FFFFFF"        # white body
_ACCENT_COLOURS: dict[CaptionAccent, str] = {
    CaptionAccent.gold: "&H005DC9F4",   # warm JCF gold (RGB F4 C9 5D)
    CaptionAccent.yellow: "&H0000F0FF", # saturated yellow
    CaptionAccent.cyan: "&H00F0DC4D",   # cyan (RGB 4D DC F0)
    CaptionAccent.white: _PRIMARY_COLOUR,
}
_OUTLINE_COLOUR = "&H00000000"        # black stroke
_SHADOW_COLOUR = "&H00000000"         # shadow
_BOX_COLOUR = "&H78000000"            # translucent black caption plate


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
    font: FontFamily,
    metrics: _Metrics,
    position: CaptionPosition,
    background: CaptionBackground,
) -> str:
    alignment = _ALIGNMENT[position]
    border_style = 3 if background == CaptionBackground.translucent else 1
    outline = max(8.0, metrics.fontsize * 0.16) if border_style == 3 else metrics.outline
    shadow = 0.0 if border_style == 3 else metrics.shadow
    outline_colour = _BOX_COLOUR if border_style == 3 else _OUTLINE_COLOUR
    back_colour = _BOX_COLOUR if border_style == 3 else _SHADOW_COLOUR
    return (
        "\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Clip,{font_name(font)},{metrics.fontsize},"
        f"{_PRIMARY_COLOUR},{_PRIMARY_COLOUR},{outline_colour},{back_colour},"
        f"1,0,0,0,100,100,0,0,{border_style},"
        f"{outline:.2f},{shadow:.2f},{alignment},"
        f"{metrics.margin_lr},{metrics.margin_lr},{metrics.margin_v},1\n"
    )


def _title_style_section(
    font: FontFamily,
    resolution: tuple[int, int],
    vertical_template: VerticalTemplate,
) -> str:
    width, height = resolution
    title_size = max(48, round(min(width, height) * 0.068))
    margin_lr = max(72, round(width * 0.09))
    if vertical_template == VerticalTemplate.social_focus:
        # Black title on the white band, lowered below platform status chrome.
        primary = "&H00000000"
        outline = "&H00FFFFFF"
        outline_width = 0.0
        margin_v = 140
    else:
        # Teaching: bring the title down toward the landscape frame.
        primary = "&H00D8EDF5"
        outline = "&H00000000"
        outline_width = 2.0
        margin_v = 245
    return (
        f"Style: Hook,{font_name(font)},{title_size},"
        f"{primary},{primary},{outline},&H00000000,"
        f"1,0,0,0,100,100,0.5,0,1,{outline_width:.2f},0.00,8,"
        f"{margin_lr},{margin_lr},{margin_v},1\n"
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


def _token(word: Word, text_case: CaptionCase = CaptionCase.uppercase) -> str:
    text = word.text.strip()
    return text.upper() if text_case == CaptionCase.uppercase else text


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
        buf_chars += len(w.text.strip()) + 1  # +1 for space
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

def _build_normal(
    phrase: list[Word], clip_start: float, text_case: CaptionCase
) -> list[str]:
    first = phrase[0].start - clip_start
    last = phrase[-1].end - clip_start
    text = " ".join(_token(w, text_case) for w in phrase)
    return [
        f"Dialogue: 0,{_fmt_ass_time(first)},{_fmt_ass_time(last)},Clip,,0,0,0,,{text}"
    ]


def _build_highlighted(
    phrase: list[Word],
    clip_start: float,
    text_case: CaptionCase,
    accent: CaptionAccent,
) -> list[str]:
    """Emit one Dialogue line per word; the active word uses highlight colour.

    Every line shows the full phrase text; the i-th line runs only while the
    i-th word is being spoken and recolours that word. This gives a true
    "only the current word is highlighted" effect without relying on libass
    karaoke timing quirks.
    """
    tokens = [_token(w, text_case) for w in phrase]
    highlight_colour = _ACCENT_COLOURS[accent]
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
                parts.append(f"{{\\c{highlight_colour}}}{tok}{{\\c{_PRIMARY_COLOUR}}}")
            else:
                parts.append(tok)
            if j != len(tokens) - 1:
                parts.append(" ")
        lines.append(
            f"Dialogue: 0,{_fmt_ass_time(start_t)},{_fmt_ass_time(end_t)},Clip,,0,0,0,,"
            f"{''.join(parts)}"
        )
    return lines


def _escape_ass_text(text: str) -> str:
    """Escape generated title text before placing it in an ASS event."""
    return " ".join(text.replace("\\", "").replace("{", "").replace("}", "").split())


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
    text_case: CaptionCase = CaptionCase.uppercase,
    accent: CaptionAccent = CaptionAccent.gold,
    background: CaptionBackground = CaptionBackground.none,
    vertical_template: VerticalTemplate = VerticalTemplate.full_frame,
    hook_title: str = "",
    clip_duration: float = 0.0,
    resolution: tuple[int, int] = (1080, 1920),
) -> Path:
    """Write an ASS file whose timeline is relative to `clip_start`.

    `resolution` is the output video size — PlayRes matches it so pixel
    units in the style (fontsize, margins, outline) render identically
    across aspect ratios.
    """
    width, height = resolution
    metrics = _compute_metrics(size, resolution, position)
    metrics = _metrics_for_template(metrics, vertical_template)

    out.parent.mkdir(parents=True, exist_ok=True)

    styles = _style_section(font, metrics, position, background)
    title_templates = (VerticalTemplate.teaching, VerticalTemplate.social_focus)
    if vertical_template in title_templates and hook_title:
        styles += _title_style_section(font, resolution, vertical_template)

    lines: list[str] = [
        _script_info(width, height),
        styles,
        _events_header(),
    ]
    if (
        vertical_template in title_templates
        and hook_title
        and clip_duration > 0
    ):
        title = _escape_ass_text(hook_title)
        if vertical_template == VerticalTemplate.teaching:
            title = title.upper()
        lines.append(
            "Dialogue: 0,0:00:00.00,"
            f"{_fmt_ass_time(clip_duration)},Hook,,0,0,0,,{title}\n"
        )
    for phrase in _chunk_words(words):
        if mode == CaptionMode.highlighted:
            dialogues = _build_highlighted(phrase, clip_start, text_case, accent)
        else:
            dialogues = _build_normal(phrase, clip_start, text_case)
        for dialogue in dialogues:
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
