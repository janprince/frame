# ClipForge

ClipForge is a macOS desktop app for turning long-form videos into short,
captioned clips. Drop in a source video, choose the output format, and the app
transcribes the audio, finds strong standalone moments, ranks them, and renders
ready-to-share MP4 clips.

The app runs as a Tauri desktop shell with a React interface and a local FastAPI
sidecar. Video processing happens on the user's machine with FFmpeg and
faster-whisper. Moment selection can use OpenAI, Anthropic, or a built-in
offline keyword heuristic.

## Features

- Import a local video and generate multiple short clips from it.
- Output to `9:16`, `1:1`, or `16:9`.
- Choose automatic or bounded clip lengths: `15-30s`, `30-60s`, or `60-90s`.
- Render burned-in captions or export sidecar `.srt` subtitles.
- Switch between normal captions and word-by-word highlighted captions.
- Pick caption font and position.
- Preview clips, download MP4s, download subtitles, and regenerate a clip with
  new caption styling.
- Adjust a selected clip's in/out points from the review screen, preview the
  source range, snap to sentence boundaries, and re-render only that clip.
- Use OpenAI, Anthropic, or offline heuristic scoring.

## Tech Stack

- **Desktop shell:** Tauri 2, Rust
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS
- **Backend sidecar:** Python 3.11/3.12, FastAPI, Pydantic
- **Video/audio:** FFmpeg, libass, faster-whisper
- **Packaging:** PyInstaller for the backend sidecar, Tauri bundler for macOS

## Repository Layout

```text
Frame/
|-- app/
|   |-- src/                 # React UI
|   `-- src-tauri/           # Tauri shell, Rust commands, bundled sidecar config
|-- backend/
|   |-- clipforge/           # FastAPI app and processing pipeline
|   |-- tests/               # Backend test suite
|   |-- build_sidecar.sh     # PyInstaller sidecar build script
|   `-- pyproject.toml
|-- icons/                   # Source icon assets
`-- README.md
```

## Prerequisites

ClipForge currently targets macOS 12+.

Install the required system tools:

```bash
brew install rustup-init pnpm
rustup-init
curl -LsSf https://astral.sh/uv/install.sh | sh
uv python install 3.12
```

Install FFmpeg with libass support so burned-in captions work:

```bash
brew install ffmpeg-full
brew link ffmpeg-full
```

The default Homebrew `ffmpeg` formula may not include libass. If caption
burn-in fails, confirm that `ffmpeg -filters` includes `ass`.

## Setup

Install backend dependencies:

```bash
cd backend
uv sync --extra dev
```

Install frontend dependencies:

```bash
cd ../app
pnpm install
```

## Running Locally

There are two useful development modes.

### Full Desktop App

Build the Python sidecar first. This creates the Tauri-compatible sidecar
binary in `app/src-tauri/binaries/`.

```bash
cd backend
./build_sidecar.sh
```

Start the Tauri app:

```bash
cd ../app
pnpm tauri:dev
```

In this mode, Tauri launches the sidecar automatically on an ephemeral local
port. The React app asks Tauri for the sidecar URL through `get_api_url`.

### Browser UI With Separate Backend

This mode is faster when you are iterating on the UI or backend API.

Start the backend on the frontend's fallback development port:

```bash
cd backend
uv run uvicorn clipforge.server:app --host 127.0.0.1 --port 8765
```

Start Vite:

```bash
cd ../app
pnpm dev
```

Open `http://127.0.0.1:1420`.

## Configuration

ClipForge can score candidate clips with OpenAI, Anthropic, or the offline
heuristic provider.

In the desktop app, open **Settings** from the sidebar and choose a provider.
Keys are kept in the running sidecar process and are not written to disk by the
Python backend.

For separate backend development, configure providers with environment
variables before starting `uvicorn`:

```bash
export OPENAI_API_KEY=sk-...
export ANTHROPIC_API_KEY=sk-ant-...

# Optional overrides
export CLIPFORGE_LLM_PROVIDER=openai       # openai | anthropic | heuristic
export CLIPFORGE_OPENAI_MODEL=gpt-4o-mini
export CLIPFORGE_ANTHROPIC_MODEL=claude-haiku-4-5
export CLIPFORGE_WHISPER=base
```

Provider selection defaults to:

1. `OPENAI_API_KEY`, if present
2. `ANTHROPIC_API_KEY`, if present
3. `heuristic`, if no LLM key is available

If an LLM call fails or no key is configured, the pipeline falls back to
heuristic scoring so jobs can still complete.

## Processing Pipeline

```text
source video
  -> extract audio with FFmpeg
  -> transcribe with faster-whisper
  -> group transcript into candidate moments
  -> score and select standalone clips with LLM or heuristic scoring
  -> snap cuts to sentence boundaries
  -> render MP4 clips with FFmpeg
  -> write subtitles when sidecar .srt output is selected
```

Rendered jobs are stored under:

```text
~/Library/Application Support/ClipForge/jobs/<job-id>/
```

The frontend polls `GET /jobs/{id}` while a job is running and displays clips as
soon as they are available.

## Backend API

The sidecar exposes a local FastAPI server bound to `127.0.0.1`.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/healthz` | Liveness check and redacted runtime settings |
| `GET` | `/settings` | Current provider/model settings without raw API keys |
| `POST` | `/settings` | Update provider, model, and in-memory API key settings |
| `POST` | `/jobs` | Start a new video processing job |
| `GET` | `/jobs/{id}` | Fetch job state, events, transcript data, and clips |
| `GET` | `/jobs/{id}/clips/{idx}/file` | Stream a rendered MP4 |
| `GET` | `/jobs/{id}/clips/{idx}/subtitles` | Download a rendered `.srt` file |
| `GET` | `/jobs/{id}/source` | Stream the original video for range preview |
| `POST` | `/jobs/{id}/clips/{idx}/regenerate` | Re-render one clip with new output settings |
| `POST` | `/jobs/{id}/clips/{idx}/range` | Change one clip's source in/out points and re-render it |

## Scripts

Frontend scripts are defined in `app/package.json`:

```bash
pnpm dev            # Start Vite
pnpm build          # Type-check and build frontend assets
pnpm preview        # Preview the production frontend build
pnpm tauri:dev      # Run the Tauri app in development
pnpm tauri:build    # Build the Tauri app bundle
```

Backend commands:

```bash
uv sync --extra dev
uv run uvicorn clipforge.server:app --host 127.0.0.1 --port 8765
uv run pytest
./build_sidecar.sh
```

## Testing

Run the backend tests:

```bash
cd backend
uv run pytest
```

Build the frontend:

```bash
cd app
pnpm build
```

## Building a macOS App

Build the sidecar, then build the Tauri bundle:

```bash
cd backend
./build_sidecar.sh

cd ../app
pnpm tauri:build
```

The generated app and DMG are written under:

```text
app/src-tauri/target/release/bundle/
```

## Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `Cmd+K` | Open the command palette |
| `Cmd+B` | Toggle the sidebar |

## Current Limitations

- macOS is the only supported desktop target.
- Crop modes beyond center crop are accepted by the API but not implemented in
  the renderer yet.
- Manual editing is intentionally limited to one clip's in/out points; there
  is no multi-track timeline, clip splitting, transitions, or rearrangement.
- B-roll, speaker tracking, and subject-aware reframing are out of scope for
  the current MVP.
