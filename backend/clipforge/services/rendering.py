"""FFmpeg pipelines: cut → aspect-conform → optionally burn captions.

All three steps happen in a single ffmpeg pass (one encode). The video
filter chain is built from `ClipConfig`:

    [aspect]   scale+crop to target resolution with 'cover' behavior
    [subs]     libass burn-in, driven by captions.write_ass — only added
               when `config.burn_captions=True` AND the installed ffmpeg
               supports the `subtitles` filter (libass).

Regardless of burn, we always write a sidecar `.srt` alongside the clip so
the user can re-import captions into another editor.
"""
from __future__ import annotations

import functools
import subprocess
from pathlib import Path

from clipforge.captions import write_ass, write_srt
from clipforge.ffmpeg import ffmpeg_path
from clipforge.models import (
    AspectRatio,
    CaptionPosition,
    ClipConfig,
    CropMode,
    Segment,
    VerticalTemplate,
)


# ---------------------------------------------------------------------------
# Font bundling
# ---------------------------------------------------------------------------
# Drop .ttf/.otf files into `clipforge/fonts/` and libass will pick them up
# via the `fontsdir` option. Absent directory → libass falls back to the
# system font, which is fine for "system" family.

_FONTS_DIR = Path(__file__).resolve().parents[1] / "fonts"


def _fontsdir_option() -> str | None:
    if _FONTS_DIR.is_dir() and any(_FONTS_DIR.iterdir()):
        return str(_FONTS_DIR)
    return None


def _escape_for_filter(value: str) -> str:
    """Escape chars special to ffmpeg's filtergraph parser.

    Used for paths passed inline to a filter like `subtitles=...`. Inside the
    filtergraph, the parser treats `\\ : ' [ ] , ;` as special; wrapping in
    single quotes avoids most of those, but we still need to backslash-escape
    any embedded single quotes and the leading `:` of Windows-style drives.
    """
    return value.replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")


@functools.lru_cache(maxsize=1)
def has_subtitles_filter() -> bool:
    """True iff the ffmpeg on PATH was built with libass (i.e. the
    `subtitles` filter is registered). Result is cached — the binary
    doesn't change during a process lifetime."""
    try:
        out = subprocess.run(
            [ffmpeg_path(), "-hide_banner", "-filters"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False
    return any(line.split()[1:2] == ["subtitles"] for line in out.stdout.splitlines())


class FFmpegError(RuntimeError):
    """Wraps a non-zero ffmpeg exit with the tail of its stderr attached."""


def _run_ffmpeg(cmd: list[str], cwd: Path | None = None) -> None:
    try:
        subprocess.run(cmd, check=True, capture_output=True, cwd=cwd)
    except subprocess.CalledProcessError as e:
        stderr = (e.stderr or b"").decode("utf-8", errors="replace")
        tail = "\n".join(stderr.strip().splitlines()[-8:])
        raise FFmpegError(
            f"ffmpeg exited with {e.returncode}\n{tail}"
        ) from None


def build_aspect_filter(
    aspect: AspectRatio,
    crop: CropMode,
    vertical_template: VerticalTemplate = VerticalTemplate.full_frame,
) -> str:
    """Build the visual canvas for the selected aspect and vertical template."""
    w, h = {
        AspectRatio.vertical: (1080, 1920),
        AspectRatio.square: (1080, 1080),
        AspectRatio.landscape: (1920, 1080),
    }[aspect]
    # `crop` ignored for now — placeholder for future face-tracked offsets.
    _ = crop
    if aspect == AspectRatio.vertical:
        if vertical_template == VerticalTemplate.teaching:
            # A 16:9 teaching window between two calm black fields. The title
            # is drawn into the upper field and captions live in the lower one.
            return (
                "scale=1080:720:force_original_aspect_ratio=decrease,"
                "pad=1080:720:(ow-iw)/2:(oh-ih)/2:color=0x09090b,"
                "pad=1080:1920:0:420:color=0x050506"
            )
        if vertical_template == VerticalTemplate.focus:
            # Keep the familiar portrait crop but give it a deliberate inset
            # frame, useful for intimate, single-speaker teachings.
            return (
                "scale=940:1540:force_original_aspect_ratio=increase,"
                "crop=940:1540,"
                "pad=1080:1920:70:190:color=0x0d0d10"
            )
        if vertical_template == VerticalTemplate.editorial:
            # Picture leads in the upper two thirds; the lower solid panel
            # guarantees calm, readable captions on visually busy footage.
            return (
                "scale=1080:1280:force_original_aspect_ratio=increase,"
                "crop=1080:1280,"
                "pad=1080:1920:0:0:color=0x111116"
            )
        if vertical_template == VerticalTemplate.social_focus:
            # A 4:5-ish centre crop carries much more of the speaker than the
            # landscape teaching frame. White above holds the hook; the small
            # black footer stays clear of Reels/TikTok account chrome.
            return (
                "scale=1080:1360:force_original_aspect_ratio=increase,"
                "crop=1080:1360,"
                "pad=1080:1720:0:360:color=0xffffff,"
                "pad=1080:1920:0:0:color=0x050506"
            )
    return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"


def _clip_end(segment: Segment, target_range: tuple[int, int] | None) -> float:
    """Respect the upper edge of the user-selected length band.

    The snap pass upstream already tries to keep segments inside the range,
    but sentence-boundary extension can push a clip a few seconds over.
    We cap at `max_seconds` here as a final belt-and-braces safety.
    """
    if target_range is None:
        return segment.end
    _min, max_seconds = target_range
    return min(segment.end, segment.start + float(max_seconds))


def render_clip(
    source: Path,
    segment: Segment,
    out_path: Path,
    *,
    config: ClipConfig,
    hook_title: str = "",
    enforce_length_limit: bool = True,
) -> Path:
    """Cut segment, conform to aspect, burn captions (optional), write SRT.

    Returns the video output path. A matching `.srt` is always written next
    to it (same stem + `.srt`). When `config.burn_captions=True` and the
    local ffmpeg supports libass, captions are also burned into the video.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ass_path = out_path.with_suffix(".ass")
    srt_path = out_path.with_suffix(".srt")

    # Automatic selections respect the requested length band. A manual range
    # edit is authoritative, however, and opts out so an intentional extension
    # is not silently truncated back to the original 15–30/30–60/60–90 band.
    end = _clip_end(segment, config.target_range) if enforce_length_limit else segment.end
    vertical_template = (
        config.vertical_template
        if config.aspect_ratio == AspectRatio.vertical
        else VerticalTemplate.full_frame
    )
    vf_parts = [
        build_aspect_filter(
            config.aspect_ratio,
            config.crop_mode,
            vertical_template,
        )
    ]

    # Always emit a sidecar SRT — cheap, and needed when burn_captions=False.
    if segment.words:
        write_srt(segment.words, clip_start=segment.start, out=srt_path)

    # Burn captions via libass when requested + supported.
    wants_burn = config.burn_captions and bool(segment.words)
    if wants_burn and has_subtitles_filter():
        caption_position = (
            config.caption_position
            if vertical_template
            not in (
                VerticalTemplate.teaching,
                VerticalTemplate.editorial,
                VerticalTemplate.social_focus,
            )
            else CaptionPosition.bottom
        )
        write_ass(
            segment.words,
            clip_start=segment.start,
            out=ass_path,
            mode=config.caption_mode,
            font=config.font_family,
            size=config.caption_size,
            position=caption_position,
            text_case=config.caption_case,
            accent=config.caption_accent,
            background=config.caption_background,
            vertical_template=vertical_template,
            hook_title=hook_title,
            clip_duration=max(0.0, end - segment.start),
            resolution=config.resolution,
        )
        # Pass bare filename — ffmpeg's cwd is set to out_path.parent below.
        escaped = _escape_for_filter(ass_path.name)
        subs = f"subtitles='{escaped}'"
        fontsdir = _fontsdir_option()
        if fontsdir:
            subs += f":fontsdir='{_escape_for_filter(fontsdir)}'"
        vf_parts.append(subs)

    vf = ",".join(vf_parts)

    cmd = [
        ffmpeg_path(), "-y",
        "-ss", f"{segment.start:.3f}",
        "-to", f"{end:.3f}",
        "-i", str(source),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart",
        out_path.name,
    ]
    _run_ffmpeg(cmd, cwd=out_path.parent)

    # Clean up the ASS file when we didn't need it for burn-in — leaves a
    # tidier jobs directory. SRT stays for user download.
    if not wants_burn and ass_path.exists():
        try:
            ass_path.unlink()
        except OSError:
            pass

    return out_path
