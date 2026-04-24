from clipforge.models import AspectRatio, ClipConfig, ClipLength, CropMode, Segment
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
