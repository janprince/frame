# ClipForge

AI-powered desktop app that ingests a long-form video and outputs 3–5 vertical
short clips with styled captions from the most viral moments.

**Stack**: Tauri (Rust) + React + TypeScript desktop shell · Python FastAPI
sidecar · faster-whisper (local) · OpenAI `gpt-4o-mini` · FFmpeg.

---

## Repository layout

```
Frame/
├── app/        # Tauri + React + TS frontend + Rust sidecar launcher
└── backend/    # Python FastAPI sidecar (transcription, scoring, rendering)
```

## Prerequisites

- macOS 12+ on Apple Silicon or Intel
- **ffmpeg** — `brew install ffmpeg-full` (NOT `ffmpeg` — the default Homebrew
  bottle omits libass, which disables burn-in captions. `ffmpeg-full` is
  keg-only, so also run `brew link ffmpeg-full` after install.)
- **Rust** — `brew install rustup-init && rustup-init`
- **Node + pnpm** — `brew install pnpm`  (pnpm installs Node via its own manager)
- **uv** (Python package manager) — `curl -LsSf https://astral.sh/uv/install.sh | sh`
- **Python 3.11 or 3.12** — `uv python install 3.12`

## One-time setup

```bash
# Backend deps + cached Whisper weights
cd backend
uv sync --extra dev

# Frontend deps
cd ../app
pnpm install

# Tauri app icons (generates from a source PNG; see `pnpm tauri icon --help`)
# If you don't have a source icon yet, any 1024x1024 PNG works:
pnpm tauri icon path/to/source-icon.png
```

## Run in dev

Two modes — pick one depending on what you're iterating on:

### A) Full Tauri app (sidecar included)

First build the Python sidecar binary once (or whenever backend deps change):

```bash
cd backend
./build_sidecar.sh     # drops clipforge-server-<triple> into app/src-tauri/binaries/
```

Then:

```bash
cd app
pnpm tauri dev
```

The Tauri shell spawns the sidecar, captures its ephemeral port from stdout,
and the React app calls `invoke('get_api_url')` to get `http://127.0.0.1:<port>`.

### B) Frontend + backend separately (faster iteration)

```bash
# Terminal 1 — backend
cd backend
uv run uvicorn clipforge.server:app --port 8765

# Terminal 2 — frontend (pure Vite, no Tauri)
cd app
pnpm dev
# Visit http://127.0.0.1:1420 in your browser.
```

In this mode the frontend falls back to `http://127.0.0.1:8765` (see
`src/lib/api.ts → apiBase()`).

## LLM provider (OpenAI / Anthropic / Offline)

Open Settings from the bottom of the sidebar (or ⌘K → "Settings" once it's
wired into the palette), pick a provider, paste the matching key, and Save.
Keys live in memory in the sidecar process — nothing is written to disk.

| Provider  | Default model      | Notes |
|-----------|--------------------|-------|
| OpenAI    | `gpt-4o-mini`      | JSON mode via `response_format`. Fastest to set up. |
| Anthropic | `claude-haiku-4-5` | Structured output via `output_config.format`. |
| Offline   | —                  | Keyword-only heuristic. No key required; lower ranking quality. |

For non-Tauri dev runs, set one of these in your shell before starting the
backend:

```bash
export OPENAI_API_KEY=sk-...         # or
export ANTHROPIC_API_KEY=sk-ant-...
# Optional overrides:
export CLIPFORGE_LLM_PROVIDER=anthropic   # openai | anthropic | heuristic
export CLIPFORGE_ANTHROPIC_MODEL=claude-haiku-4-5
export CLIPFORGE_OPENAI_MODEL=gpt-4o-mini
```

If the selected provider's key is missing or its API call fails, scoring
transparently degrades to the keyword heuristic — the pipeline still
completes.

## Run the tests

```bash
cd backend
uv run pytest
```

## Build a distributable `.dmg`

```bash
cd backend && ./build_sidecar.sh
cd ../app && pnpm tauri build
# Output: app/src-tauri/target/release/bundle/dmg/ClipForge_0.1.0_aarch64.dmg
```

## How the pipeline flows

```
video file
  → extract_audio (ffmpeg)           # 16kHz mono WAV
  → transcribe (faster-whisper)      # word-level timestamps
  → find_clips (LLM, preferred)      # picks sentence ranges; falls back to
                                     #   build_segments + score_segments if
                                     #   there's no key, transcript > 800
                                     #   sentences, or the API fails
  → snap_to_sentence_boundaries      # ±1.5s pad, never mid-sentence
  → render_clip (ffmpeg + libass)    # 9:16 / 1:1 / 16:9 + burn-in ASS captions
  → top 5 MP4s in ~/Library/Application Support/ClipForge/jobs/<id>/
```

Job state is polled from `GET /jobs/{id}` at 1Hz. Clips appear in the UI
progressively as they finish rendering.

## Keyboard shortcuts

- ⌘K — command palette (new project, jump to a recent job)
- ⌘B — toggle the sidebar

## Non-goals (MVP)

No timeline editor, no B-roll, no subject-aware cropping (center-crop only),
macOS only.
