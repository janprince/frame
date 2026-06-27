"""Resolve the ffmpeg / ffprobe binaries explicitly.

Why this exists: when macOS launches a packaged `.app` from Finder, the process
PATH is the minimal launchd PATH (`/usr/bin:/bin:/usr/sbin:/sbin`) — it does
NOT include `/opt/homebrew/bin` or `/usr/local/bin` where Homebrew installs
ffmpeg. A bare `subprocess.run(["ffmpeg", ...])` therefore raises
`FileNotFoundError` in the shipped build even though it works fine under
`pnpm tauri dev` (which inherits your interactive shell PATH).

Resolution order (first hit wins):
  1. $CLIPFORGE_FFMPEG / $CLIPFORGE_FFPROBE   — explicit override
  2. bundled inside the PyInstaller payload   — sys._MEIPASS (onefile) or
     alongside the executable (onedir / dev)  — the shipped path
  3. PATH via shutil.which                     — standard dev / CLI runs
  4. common Homebrew + /usr/local locations    — Finder-launched fallback

The captions pipeline needs a libass-enabled ffmpeg; the binary bundled by
`build_sidecar.sh` is compiled with it. If only a system ffmpeg without libass
is found, caption burn-in degrades gracefully — see
`rendering.has_subtitles_filter`.
"""
from __future__ import annotations

import os
import shutil
import sys
from functools import lru_cache
from pathlib import Path

# Probed only as a last resort, for apps launched from Finder where PATH is bare.
_COMMON_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin")


def _bundle_dirs() -> list[Path]:
    dirs: list[Path] = []
    # PyInstaller --onefile extracts bundled data to a temp dir at sys._MEIPASS.
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        dirs.append(Path(meipass))
    # onedir builds (and `python -m clipforge` dev runs) keep binaries next to
    # the executable / interpreter.
    try:
        dirs.append(Path(sys.executable).resolve().parent)
    except OSError:
        pass
    return dirs


def _resolve(name: str, env_var: str) -> str:
    override = os.environ.get(env_var)
    if override and Path(override).exists():
        return override

    for d in _bundle_dirs():
        cand = d / name
        if cand.exists() and os.access(cand, os.X_OK):
            return str(cand)

    found = shutil.which(name)
    if found:
        return found

    for d in _COMMON_DIRS:
        cand = Path(d) / name
        if cand.exists() and os.access(cand, os.X_OK):
            return str(cand)

    # Nothing found — return the bare name so the call site raises a clear
    # FileNotFoundError that the pipeline surfaces to the user.
    return name


@lru_cache(maxsize=1)
def ffmpeg_path() -> str:
    return _resolve("ffmpeg", "CLIPFORGE_FFMPEG")


@lru_cache(maxsize=1)
def ffprobe_path() -> str:
    return _resolve("ffprobe", "CLIPFORGE_FFPROBE")
