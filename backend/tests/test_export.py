from xml.dom import minidom

from clipforge.models import Clip, Job
from clipforge.services.export import (
    MediaInfo,
    build_edl,
    build_fcpxml,
    build_marker_csv,
    seconds_to_timecode,
)


def _job() -> Job:
    return Job(
        id="abc123",
        source_path="/videos/My Talk.mp4",
        clips=[
            Clip(id="c1", start=10.0, end=25.0, text="hello world", score=87.4),
            Clip(id="c2", start=100.0, end=130.0, text="  spaced   text ", score=72.0),
        ],
    )


def test_seconds_to_timecode_integer_fps():
    assert seconds_to_timecode(0.0, 30.0) == "00:00:00:00"
    assert seconds_to_timecode(1.0, 30.0) == "00:00:01:00"
    assert seconds_to_timecode(1.5, 30.0) == "00:00:01:15"
    assert seconds_to_timecode(3661.0, 30.0) == "01:01:01:00"


def test_seconds_to_timecode_frames_roll_over_at_base():
    # 29.97 displays against a base-30 (non-drop) timebase: frames stay < 30.
    tc = seconds_to_timecode(2.0, 29.97)
    hh, mm, ss, ff = tc.split(":")
    assert int(ff) < 30


def test_build_edl_has_one_event_per_clip():
    edl = build_edl(_job(), 30.0)
    assert "TITLE: ClipForge - My Talk" in edl
    assert "FCM: NON-DROP FRAME" in edl
    assert "001  AX" in edl
    assert "002  AX" in edl
    # Source filename carried as the relink hint.
    assert edl.count("* FROM CLIP NAME: My Talk.mp4") == 2
    # First clip: 10s..25s source, 0s..15s record.
    assert "00:00:10:00 00:00:25:00 00:00:00:00 00:00:15:00" in edl


def test_build_edl_record_times_are_contiguous():
    edl = build_edl(_job(), 30.0)
    # Second event starts where the first ended (15s) on the timeline.
    assert "00:01:40:00 00:02:10:00 00:00:15:00 00:00:45:00" in edl


def test_build_fcpxml_is_well_formed_and_references_source():
    media = MediaInfo(fps_num=30000, fps_den=1001, width=1920, height=1080,
                      duration=600.0, has_audio=True)
    xml = build_fcpxml(_job(), media)
    # Parses as valid XML.
    dom = minidom.parseString(xml)
    # Frame-aligned rational frame duration from the exact fps fraction.
    fmt = dom.getElementsByTagName("format")[0]
    assert fmt.getAttribute("frameDuration") == "1001/30000s"
    # Asset relinks by absolute file path.
    asset = dom.getElementsByTagName("asset")[0]
    assert asset.getAttribute("src").startswith("file://")
    assert "My%20Talk.mp4" in asset.getAttribute("src")
    # One asset-clip per clip, all pointing at the asset.
    clips = dom.getElementsByTagName("asset-clip")
    assert len(clips) == 2
    assert all(c.getAttribute("ref") == "r2" for c in clips)
    # Second clip is offset by the first clip's duration (15s) — frame-aligned
    # rational at 30000/1001 fps: round(15 * 29.97) = 450 frames.
    assert clips[1].getAttribute("offset") == "450450/30000s"
    # First clip starts 10s into the source.
    assert clips[0].getAttribute("start") == "300300/30000s"


def test_build_marker_csv_shape():
    csv_text = build_marker_csv(_job(), 30.0)
    lines = csv_text.strip().splitlines()
    assert lines[0].startswith("#,Source In,Source Out")
    assert len(lines) == 3  # header + 2 clips
    assert "00:00:10:00" in lines[1]
    # Transcript whitespace is collapsed.
    assert "spaced text" in lines[2]
