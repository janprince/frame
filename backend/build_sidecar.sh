#!/usr/bin/env bash
# Build the PyInstaller sidecar binary and drop it into the Tauri binaries dir.
# Tauri requires the binary to be named `<basename>-<target-triple>`.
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

echo "Building for triple: $TRIPLE"

# Install deps (idempotent)
if ! command -v uv >/dev/null; then
  echo "uv not installed; run: curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
  exit 1
fi

uv sync --extra dev

# Build — --collect-all faster_whisper pulls in the CTranslate2 native libs.
uv run pyinstaller \
  --name clipforge-server \
  --onefile \
  --console \
  --collect-all faster_whisper \
  --collect-all ctranslate2 \
  --hidden-import uvicorn.lifespan.on \
  --hidden-import uvicorn.lifespan.off \
  --hidden-import uvicorn.protocols.http.auto \
  --hidden-import uvicorn.protocols.websockets.auto \
  --hidden-import uvicorn.loops.auto \
  clipforge/__main__.py

OUT_DIR="../app/src-tauri/binaries"
mkdir -p "$OUT_DIR"
cp "dist/clipforge-server" "$OUT_DIR/clipforge-server-$TRIPLE"
chmod +x "$OUT_DIR/clipforge-server-$TRIPLE"
echo "Sidecar built: $OUT_DIR/clipforge-server-$TRIPLE"
