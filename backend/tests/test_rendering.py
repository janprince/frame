from clipforge.models import (
    AspectRatio,
    ClipConfig,
    ClipLength,
    CropMode,
    Segment,
    VerticalTemplate,
)
from clipforge.services.rendering import _clip_end, build_aspect_filter


def test_aspect_filter_vertical():
    f = build_aspect_filter(AspectRatio.vertical, CropMode.center)
    assert "1080:1920" in f
    assert "force_original_aspect_ratio=increase" in f
    assert "crop=1080:1920" in f


def test_aspect_filter_square():
    f = build_aspect_filter(AspectRatio.square, CropMode.center)
    assert "1080:1080" in f
    assert "crop=1080:1080" in f


def test_aspect_filter_landscape():
    f = build_aspect_filter(AspectRatio.landscape, CropMode.center)
    assert "1920:1080" in f
    assert "crop=1920:1080" in f


def test_vertical_teaching_template_builds_three_band_canvas():
    f = build_aspect_filter(
        AspectRatio.vertical, CropMode.center, VerticalTemplate.teaching
    )
    assert "scale=1080:720" in f
    assert "pad=1080:1920:0:420" in f


def test_vertical_focus_template_uses_inset_portrait():
    f = build_aspect_filter(
        AspectRatio.vertical, CropMode.center, VerticalTemplate.focus
    )
    assert "crop=940:1540" in f
    assert "pad=1080:1920:70:190" in f


def test_vertical_editorial_template_reserves_lower_panel():
    f = build_aspect_filter(
        AspectRatio.vertical, CropMode.center, VerticalTemplate.editorial
    )
    assert "crop=1080:1280" in f
    assert "pad=1080:1920:0:0" in f


def test_vertical_social_focus_uses_white_hook_and_tall_center_crop():
    f = build_aspect_filter(
        AspectRatio.vertical, CropMode.center, VerticalTemplate.social_focus
    )
    assert "crop=1080:1360" in f
    assert "pad=1080:1720:0:360:color=0xffffff" in f
    assert "pad=1080:1920:0:0:color=0x050506" in f


def test_clip_end_auto_returns_segment_end():
    seg = Segment(id="x", start=10.0, end=40.0, text="", words=[])
    assert _clip_end(seg, None) == 40.0


def test_clip_end_caps_at_range_max():
    seg = Segment(id="x", start=10.0, end=40.0, text="", words=[])
    # 30-second segment, range caps at start+30 → 40.0.
    assert _clip_end(seg, (15, 30)) == 40.0
    # Tighter range: caps at start+20 → 30.0.
    assert _clip_end(seg, (15, 20)) == 30.0


def test_clip_end_does_not_extend_short_segments():
    seg = Segment(id="x", start=10.0, end=20.0, text="", words=[])
    # Segment only 10s long; max 30s → don't invent content past end.
    assert _clip_end(seg, (15, 30)) == 20.0


def test_clip_config_resolution_matches_aspect():
    assert ClipConfig(aspect_ratio=AspectRatio.vertical).resolution == (1080, 1920)
    assert ClipConfig(aspect_ratio=AspectRatio.square).resolution == (1080, 1080)
    assert ClipConfig(aspect_ratio=AspectRatio.landscape).resolution == (1920, 1080)


def test_clip_config_target_range_auto_is_none():
    assert ClipConfig().target_range is None


def test_clip_config_target_range_parses_enum_value():
    assert ClipConfig(clip_length=ClipLength.s15_30).target_range == (15, 30)
    assert ClipConfig(clip_length=ClipLength.s30_60).target_range == (30, 60)
    assert ClipConfig(clip_length=ClipLength.s60_90).target_range == (60, 90)
