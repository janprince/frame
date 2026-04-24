from pathlib import Path

from clipforge.captions import (
    PHRASE_MAX_WORDS,
    _chunk_words,
    write_ass,
    write_srt,
)
from clipforge.models import CaptionMode, CaptionPosition, FontFamily, Word


def _sample_words() -> list[Word]:
    return [
        Word(start=10.0, end=10.3, text="I"),
        Word(start=10.3, end=10.7, text="lost"),
        Word(start=10.7, end=11.2, text="money"),
        Word(start=11.2, end=11.6, text="fast."),
    ]


def test_chunk_words_respects_limits():
    words = [Word(start=i * 0.3, end=i * 0.3 + 0.3, text=f"w{i}") for i in range(20)]
    phrases = _chunk_words(words)
    for p in phrases:
        assert len(p) <= PHRASE_MAX_WORDS


def test_chunk_words_breaks_on_punctuation():
    words = [
        Word(start=0.0, end=0.3, text="Hey"),
        Word(start=0.3, end=0.6, text="there."),
        Word(start=0.6, end=0.9, text="Next"),
        Word(start=0.9, end=1.2, text="idea"),
    ]
    phrases = _chunk_words(words)
    assert [w.text for w in phrases[0]] == ["Hey", "there."]


def test_normal_mode_has_no_highlight_markup(tmp_path: Path):
    out = write_ass(
        _sample_words(),
        clip_start=10.0,
        out=tmp_path / "cap.ass",
        mode=CaptionMode.normal,
        font=FontFamily.montserrat,
        position=CaptionPosition.bottom,
        resolution=(1080, 1920),
    )
    text = out.read_text()
    # Plain dialogue — no per-word colour overrides.
    assert "\\c&H0000F0FF" not in text
    dialogue = [l for l in text.splitlines() if l.startswith("Dialogue:")]
    # Single phrase → single line.
    assert len(dialogue) == 1
    assert "LOST" in dialogue[0] and "MONEY" in dialogue[0]


def test_highlighted_mode_emits_per_word_overlay(tmp_path: Path):
    out = write_ass(
        _sample_words(),
        clip_start=10.0,
        out=tmp_path / "cap.ass",
        mode=CaptionMode.highlighted,
        font=FontFamily.montserrat,
    )
    text = out.read_text()
    dialogue = [l for l in text.splitlines() if l.startswith("Dialogue:")]
    assert len(dialogue) == 4  # one line per word
    assert all("\\c&H0000F0FF" in l for l in dialogue)


def test_font_family_renders_correct_fontname(tmp_path: Path):
    for family, expected in [
        (FontFamily.montserrat, "Montserrat"),
        (FontFamily.inter, "Inter"),
        (FontFamily.poppins, "Poppins"),
        (FontFamily.system, "SF Pro Text"),
    ]:
        out = write_ass(
            _sample_words(),
            clip_start=10.0,
            out=tmp_path / f"{family.value}.ass",
            mode=CaptionMode.normal,
            font=family,
        )
        style_line = next(l for l in out.read_text().splitlines() if l.startswith("Style:"))
        assert style_line.split(",")[1] == expected


def test_responsive_size_stays_within_safe_area(tmp_path: Path):
    out = write_ass(
        _sample_words(),
        clip_start=10.0,
        out=tmp_path / "cap.ass",
        resolution=(1080, 1920),
    )
    style_line = next(l for l in out.read_text().splitlines() if l.startswith("Style:"))
    parts = style_line.split(",")
    fontsize = int(parts[2])
    margin_l = int(parts[19])
    margin_r = int(parts[20])
    margin_v = int(parts[21])
    # Moderate size — no longer the 104 monster the user complained about.
    assert 40 <= fontsize <= 80
    # Both margins give a generous safe gutter.
    assert margin_l >= 60 and margin_r >= 60
    # Vertical margin pushes captions well clear of the bottom edge.
    assert margin_v >= 150


def test_position_alignment_codes(tmp_path: Path):
    for pos, expected in [
        (CaptionPosition.bottom, "2"),
        (CaptionPosition.center, "5"),
        (CaptionPosition.top, "8"),
    ]:
        out = write_ass(
            _sample_words(),
            clip_start=10.0,
            out=tmp_path / f"{pos.value}.ass",
            position=pos,
        )
        style_line = next(l for l in out.read_text().splitlines() if l.startswith("Style:"))
        assert style_line.split(",")[18] == expected


def test_timeline_is_clip_relative(tmp_path: Path):
    out = write_ass(
        _sample_words(),
        clip_start=10.0,
        out=tmp_path / "cap.ass",
        mode=CaptionMode.normal,
    )
    first = next(l for l in out.read_text().splitlines() if l.startswith("Dialogue:"))
    assert ",0:00:00.00," in first


def test_srt_writer_emits_valid_cues(tmp_path: Path):
    out = write_srt(_sample_words(), clip_start=10.0, out=tmp_path / "cap.srt")
    text = out.read_text()
    assert "1\n00:00:00,000 --> " in text
    # SRT has no styling → no ASS markup should leak through.
    assert "\\c" not in text
    assert "{" not in text


def test_square_aspect_uses_same_short_edge_font_size(tmp_path: Path):
    # Square and vertical share the 1080 shorter edge → same fontsize.
    vertical = write_ass(
        _sample_words(), 10.0, tmp_path / "v.ass", resolution=(1080, 1920)
    )
    square = write_ass(
        _sample_words(), 10.0, tmp_path / "s.ass", resolution=(1080, 1080)
    )
    v_size = int(next(l for l in vertical.read_text().splitlines() if l.startswith("Style:")).split(",")[2])
    s_size = int(next(l for l in square.read_text().splitlines() if l.startswith("Style:")).split(",")[2])
    assert v_size == s_size
