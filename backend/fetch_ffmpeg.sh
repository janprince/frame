#!/usr/bin/env bash
# Fetch a static, libass-enabled ffmpeg + ffprobe for the target triple and
# drop them into backend/vendor/ffmpeg/<triple>/. build_sidecar.sh bundles
# whatever is found there into the PyInstaller payload so the shipped app does
# not depend on a system ffmpeg.
#
# Contract:
#   - If vendor/ffmpeg/<triple>/{ffmpeg,ffprobe} already exist, this is a no-op
#     (delete them to force a re-fetch). You may also drop your own binaries
#     there manually — that is the supported override if the download URLs rot.
#   - Override the source with FFMPEG_URL / FFPROBE_URL (zip or raw binary).
#
# The download URLs below point at well-known full-feature static builds, but
# CDNs change; if a fetch fails, grab a static libass build yourself and place
# the two binaries in vendor/ffmpeg/<triple>/.
set -euo pipefail

cd "$(dirname "$0")"

TRIPLE="${TAURI_TARGET_TRIPLE:-}"
if [[ -z "$TRIPLE" ]]; then
  ARCH="$(uname -m)"
  if [[ "$ARCH" == "arm64" ]]; then
    TRIPLE="aarch64-apple-darwin"
  else
    TRIPLE="x86_64-apple-darwin"
  fi
fi

DEST="vendor/ffmpeg/$TRIPLE"
mkdir -p "$DEST"

# Defaults — full static builds with libass. Override via env if these 404.
case "$TRIPLE" in
  aarch64-apple-darwin)
    : "${FFMPEG_URL:=https://www.osxexperts.net/ffmpeg711arm.zip}"
    : "${FFPROBE_URL:=https://www.osxexperts.net/ffprobe711arm.zip}"
    ;;
  x86_64-apple-darwin)
    : "${FFMPEG_URL:=https://evermeet.cx/ffmpeg/getrelease/ffmpeg/zip}"
    : "${FFPROBE_URL:=https://evermeet.cx/ffmpeg/getrelease/ffprobe/zip}"
    ;;
  *)
    echo "Unknown triple '$TRIPLE' — set FFMPEG_URL/FFPROBE_URL manually." >&2
    ;;
esac

fetch_one() {
  local name="$1" url="$2" out="$DEST/$1"
  if [[ -x "$out" ]]; then
    echo "✓ $name already present ($out)"
    return 0
  fi
  if [[ -z "${url:-}" ]]; then
    echo "✗ no URL for $name and none present at $out" >&2
    return 1
  fi
  echo "Downloading $name from $url"
  local tmp
  tmp="$(mktemp -d)"
  if ! curl -fSL "$url" -o "$tmp/dl"; then
    echo "✗ download failed for $name" >&2
    rm -rf "$tmp"
    return 1
  fi
  # Source may be a zip or a bare binary.
  if unzip -tq "$tmp/dl" >/dev/null 2>&1; then
    unzip -oq "$tmp/dl" -d "$tmp/x"
    # Pick the extracted file named exactly $name (or the first executable).
    local found
    found="$(find "$tmp/x" -type f -name "$name" | head -n1)"
    [[ -z "$found" ]] && found="$(find "$tmp/x" -type f | head -n1)"
    cp "$found" "$out"
  else
    cp "$tmp/dl" "$out"
  fi
  chmod +x "$out"
  rm -rf "$tmp"
  echo "✓ $name → $out"
}

fetch_one ffmpeg "${FFMPEG_URL:-}"
fetch_one ffprobe "${FFPROBE_URL:-}"

# Sanity check: libass (the `subtitles` filter) drives caption burn-in.
if [[ -x "$DEST/ffmpeg" ]]; then
  if "$DEST/ffmpeg" -hide_banner -filters 2>/dev/null | grep -qw subtitles; then
    echo "✓ bundled ffmpeg has libass (subtitles filter present)"
  else
    echo "⚠ bundled ffmpeg lacks the subtitles filter — caption burn-in will" \
         "be disabled at runtime. Swap in a libass-enabled build if you need it." >&2
  fi
fi
