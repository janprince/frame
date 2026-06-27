"""Timeline-export formats for NLEs (DaVinci Resolve).

Three outputs, all derived from the source-relative `Clip.start`/`Clip.end`
seconds already stored on the job:

  * FCPXML — the reliable path. References the source media by file path, so
    Resolve relinks in one import with no timecode guessing. Builds a timeline
    of the clips cut from the source.
  * EDL (CMX3600) — auto-builds a timeline too, but relinks by reel/timecode,
    which fails when the source media's timecode extents don't match (common
    with phone/screen-recording .mov files). FCPXML avoids this.
  * Marker CSV — drop a named, coloured marker at each clip's in-point on a
    timeline that holds the full source video placed at 00:00:00:00.

Timecodes are NON-DROP FRAME. The source frame rate is probed with ffprobe;
the true frame index (`round(seconds * fps)`) is displayed against a
`round(fps)` timebase, which is exactly the non-drop convention Resolve reads.
"""
from __future__ import annotations

import csv
import io
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape, quoteattr

from clipforge.ffmpeg import ffprobe_path
from clipforge.models import Job

# DaVinci marker colour cycled across clips so adjacent markers are easy to tell
# apart in the timeline ruler. These are valid Resolve marker colour names.
_MARKER_COLORS = ("Green", "Blue", "Cyan", "Yellow", "Pink", "Purple")
_DEFAULT_FPS = 30.0


@dataclass
class MediaInfo:
    """Probed source properties needed to build a frame-accurate FCPXML."""
    fps_num: int          # frame-rate numerator   (e.g. 30000)
    fps_den: int          # frame-rate denominator (e.g. 1001)
    width: int
    height: int
    duration: float       # seconds
    has_audio: bool

    @property
    def fps(self) -> float:
        return self.fps_num / self.fps_den if self.fps_den else _DEFAULT_FPS


def probe_media(source: Path) -> MediaInfo:
    """Probe fps (as an exact fraction), resolution, duration, audio presence.

    Falls back to sane 1080p30 defaults if ffprobe is unavailable or the file
    can't be read, so export still produces a (slightly off) usable file.
    """
    fallback = MediaInfo(30, 1, 1920, 1080, 0.0, True)
    try:
        out = subprocess.run(
            [
                ffprobe_path(),
                "-v", "error",
                "-show_entries",
                "stream=codec_type,r_frame_rate,width,height:format=duration",
                "-of", "json",
                str(source),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        data = json.loads(out.stdout)
        streams = data.get("streams", [])
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        has_audio = any(s.get("codec_type") == "audio" for s in streams)
        if not video:
            return fallback
        num, den = (video.get("r_frame_rate") or "30/1").split("/")
        fps_num, fps_den = int(num), int(den)
        if fps_num <= 0 or fps_den <= 0:
            fps_num, fps_den = 30, 1
        duration = float(data.get("format", {}).get("duration") or 0.0)
        return MediaInfo(
            fps_num=fps_num,
            fps_den=fps_den,
            width=int(video.get("width") or 1920),
            height=int(video.get("height") or 1080),
            duration=duration,
            has_audio=has_audio,
        )
    except (subprocess.CalledProcessError, FileNotFoundError, KeyError,
            IndexError, ValueError, ZeroDivisionError):
        return fallback


def probe_frame_rate(source: Path) -> float:
    """Return the source video's frame rate, or a 30fps default on failure."""
    try:
        out = subprocess.run(
            [
                ffprobe_path(),
                "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=r_frame_rate",
                "-of", "json",
                str(source),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        rate = json.loads(out.stdout)["streams"][0]["r_frame_rate"]
        num, den = rate.split("/")
        fps = float(num) / float(den)
        return fps if fps > 0 else _DEFAULT_FPS
    except (subprocess.CalledProcessError, FileNotFoundError, KeyError,
            IndexError, ValueError, ZeroDivisionError):
        return _DEFAULT_FPS


def seconds_to_timecode(seconds: float, fps: float) -> str:
    """Seconds → non-drop `HH:MM:SS:FF` against a round(fps) timebase."""
    base = max(1, round(fps))
    total_frames = int(round(max(0.0, seconds) * fps))
    frames = total_frames % base
    total_seconds = total_frames // base
    ss = total_seconds % 60
    mm = (total_seconds // 60) % 60
    hh = total_seconds // 3600
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{frames:02d}"


def build_edl(job: Job, fps: float) -> str:
    """CMX3600 EDL: one event per clip, cut from the source in order."""
    source_name = Path(job.source_path).name
    title = Path(job.source_path).stem or "ClipForge"
    lines = [f"TITLE: ClipForge - {title}", "FCM: NON-DROP FRAME", ""]

    record = 0.0  # running position on the new timeline, in seconds
    for i, clip in enumerate(job.clips, start=1):
        src_in = seconds_to_timecode(clip.start, fps)
        src_out = seconds_to_timecode(clip.end, fps)
        rec_in = seconds_to_timecode(record, fps)
        duration = max(0.0, clip.end - clip.start)
        record += duration
        rec_out = seconds_to_timecode(record, fps)

        # Reel "AX" (auxiliary) + a FROM CLIP NAME comment lets Resolve relink
        # the event to the source media by name. "AA/V" = video + stereo audio.
        lines.append(
            f"{i:03d}  AX       AA/V  C        "
            f"{src_in} {src_out} {rec_in} {rec_out}"
        )
        lines.append(f"* FROM CLIP NAME: {source_name}")
        lines.append(f"* COMMENT: Clip {i} (score {round(clip.score)})")
        lines.append("")

    return "\n".join(lines) + "\n"


def build_marker_csv(job: Job, fps: float) -> str:
    """CSV of markers placed at each clip's in-point on the full-source timeline.

    Assumes the user has dropped the original video at 00:00:00:00, so a
    marker's record timecode equals the clip's source in-point.
    """
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "#", "Source In", "Source Out", "Duration (s)",
        "Record In", "Color", "Name", "Score", "Notes",
    ])
    for i, clip in enumerate(job.clips, start=1):
        tc_in = seconds_to_timecode(clip.start, fps)
        writer.writerow([
            i,
            tc_in,
            seconds_to_timecode(clip.end, fps),
            f"{max(0.0, clip.end - clip.start):.2f}",
            tc_in,  # marker sits at the in-point on a 0-based source timeline
            _MARKER_COLORS[(i - 1) % len(_MARKER_COLORS)],
            f"Clip {i}",
            round(clip.score),
            " ".join((clip.text or "").split()),
        ])
    return buf.getvalue()


def build_fcpxml(job: Job, media: MediaInfo) -> str:
    """FCPXML 1.8 timeline of the clips, relinked to the source by file path.

    All times are frame-aligned rationals built from the exact fps fraction
    (`frames * fps_den / fps_num`), which Resolve reads without rounding drift.
    `asset-clip` carries both video and audio. Unlike EDL, the asset's `src`
    is the absolute media path, so Resolve relinks on import without matching
    timecode extents.
    """
    n, d = media.fps_num, media.fps_den

    def t(seconds: float) -> str:
        frames = int(round(max(0.0, seconds) * media.fps))
        return f"{frames * d}/{n}s" if frames else "0s"

    frame_dur = f"{d}/{n}s"
    src_path = Path(job.source_path)
    # file:// URL with each path segment percent-encoded.
    src_url = "file://" + quote(str(src_path.resolve()))
    asset_name = src_path.stem or "source"

    asset_duration = t(media.duration) if media.duration else frame_dur
    audio_attrs = ' hasAudio="1" audioSources="1" audioChannels="2"' if media.has_audio else ""

    clip_xml: list[str] = []
    offset = 0.0
    for i, clip in enumerate(job.clips, start=1):
        dur = max(0.0, clip.end - clip.start)
        clip_xml.append(
            f'        <asset-clip ref="r2" offset={quoteattr(t(offset))} '
            f'name={quoteattr(f"Clip {i}")} start={quoteattr(t(clip.start))} '
            f'duration={quoteattr(t(dur))} format="r1" tcFormat="NDF"'
            f'{" audioRole=\"dialogue\"" if media.has_audio else ""}>'
        )
        note = " ".join((clip.text or "").split())
        if note:
            clip_xml.append(f"          <note>{escape(note)}</note>")
        clip_xml.append("        </asset-clip>")
        offset += dur

    seq_duration = t(offset) if offset else frame_dur
    project_name = f"{asset_name} - ClipForge"

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.8">
  <resources>
    <format id="r1" name="ClipForgeFormat" frameDuration="{frame_dur}" width="{media.width}" height="{media.height}"/>
    <asset id="r2" name={quoteattr(asset_name)} src={quoteattr(src_url)} start="0s" duration="{asset_duration}" format="r1" hasVideo="1"{audio_attrs}/>
  </resources>
  <library>
    <event name="ClipForge">
      <project name={quoteattr(project_name)}>
        <sequence format="r1" duration="{seq_duration}" tcStart="0s" tcFormat="NDF">
          <spine>
{chr(10).join(clip_xml)}
          </spine>
        </sequence>
      </project>
    </event>
  </library>
</fcpxml>
"""
