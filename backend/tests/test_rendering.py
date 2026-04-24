from clipforge.models import AspectRatio, ClipConfig, CropMode, Segment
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


def test_clip_end_fixed_caps_at_target():
    seg = Segment(id="x", start=10.0, end=40.0, text="", words=[])
    assert _clip_end(seg, 15) == 25.0


def test_clip_end_fixed_does_not_extend_short_segments():
    seg = Segment(id="x", start=10.0, end=20.0, text="", words=[])
    # Segment only 10s long; target 30s → don't invent content past end.
    assert _clip_end(seg, 30) == 20.0


def test_clip_config_resolution_matches_aspect():
    assert ClipConfig(aspect_ratio=AspectRatio.vertical).resolution == (1080, 1920)
    assert ClipConfig(aspect_ratio=AspectRatio.square).resolution == (1080, 1080)
    assert ClipConfig(aspect_ratio=AspectRatio.landscape).resolution == (1920, 1080)


def test_clip_config_target_seconds_auto_is_none():
    assert ClipConfig().target_seconds is None
