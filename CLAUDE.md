# ClipForge — agent orientation

macOS desktop app. User drops a long video, ClipForge finds the best short-form clips with styled captions and renders them to 9:16 / 1:1 / 16:9 MP4s.

**Stack:** Tauri (Rust shell) + React + TypeScript frontend • Python 3.11+ FastAPI sidecar • `faster-whisper` (local) • OpenAI `gpt-4o-mini` or Anthropic `claude-haiku-4-5` • FFmpeg with libass.

This is a monorepo. Track the whole `Frame/` directory — the Tauri shell bundles the Python sidecar as an external binary, so backend/frontend ship and version together.

---

## Layout

```
Frame/
├── app/                         Tauri desktop shell (Rust + React)
│   ├── src/                     React UI
│   │   ├── App.tsx              root shell; hosts the sidebar, the floating
│   │   │                        sidebar-toggle button, and the ⌘K palette
│   │   ├── pages/
│   │   │   ├── UploadPage.tsx   drop → preview → config → start job
│   │   │   └── ProcessingPage.tsx  polls job state, renders clip grid, opens ClipDetail
│   │   ├── components/
│   │   │   ├── ClipCard.tsx     clickable card in the grid
│   │   │   ├── ClipDetail.tsx   modal: larger preview, transcript, quick restyle
│   │   │   ├── ClipRangeEditor.tsx  source-range rail, in/out handles, sentence snap
│   │   │   ├── CommandPalette.tsx  ⌘K palette (new project, recents)
│   │   │   ├── Dropzone.tsx     drop target + native file picker
│   │   │   ├── OutputConfigPanel.tsx  aspect/length/caption_mode + Advanced section
│   │   │   ├── SettingsDialog.tsx  provider + API key
│   │   │   ├── sidebar/Sidebar.tsx  three-section nav (Primary / Tools / Recent)
│   │   │   └── ui/              shadcn-style primitives (button, dialog, segmented, …)
│   │   └── lib/
│   │       ├── api.ts           typed client for the FastAPI sidecar
│   │       ├── utils.ts         `cn`, `fmtTime`
│   │       └── windowChrome.ts  shared titlebar/traffic-light/toggle constants
│   ├── src-tauri/               Rust side; spawns the sidecar, exposes `get_api_url` IPC
│   └── tauri.conf.json          window config (titleBarStyle=Overlay, hiddenTitle=true,
│                                trafficLightPosition — keep in sync with windowChrome.ts)
│
└── backend/                     Python FastAPI sidecar
    └── clipforge/
        ├── server.py            FastAPI routes
        ├── jobs.py              in-memory job store + async pipeline runner
        ├── models.py            Pydantic wire types (CHANGE WITH CARE — shared with UI)
        ├── captions.py          ASS + SRT generator, responsive sizing
        ├── keywords.py          viral keyword list (heuristic scorer fallback only)
        ├── settings.py          runtime settings (provider, keys, whisper model)
        ├── ffmpeg.py            resolves the ffmpeg/ffprobe binary (bundled > PATH)
        ├── fonts/               optional bundled .ttf/.otf; libass picks them up if present
        └── services/
            ├── transcription.py  ffmpeg audio extract + faster-whisper word timestamps
            ├── selection.py      LLM clip finder (preferred path) — see "Pipeline" below
            ├── segmentation.py   mechanical fallback + sentence-boundary snap
            ├── scoring.py        LLM scorer for the fallback path
            ├── rendering.py      single-pass ffmpeg cut → aspect → burn captions
            └── export.py         EDL + marker-CSV timeline export for DaVinci
```

---

## Pipeline

`jobs.py:JobStore.run` drives each job through these states:

```
queued
 → extracting_audio   transcription.extract_audio        16kHz mono WAV
 → transcribing       transcription.transcribe           word-level timestamps
 → segmenting         selection.find_clips (preferred)   → list[(Segment, ClipScore)]
                      ─ fallback ────────────────────
                      segmentation.build_segments        15–60s candidates
                      scoring.score_segments             rank via LLM
 → scoring            segmentation.snap_to_sentence_boundaries   pad ±1.5s, snap edges
                      scoring.pick_top(require_standalone=True)  drop "needs context" clips
 → rendering          rendering.render_clip              per clip: ffmpeg + optional burn
 → done
```

Key properties of this pipeline to preserve when editing:

- **Selection is preferred over segmentation.** `selection.find_clips` hands the LLM the full transcript as numbered sentences with timestamps and asks for `{start_i, end_i, score, standalone, completeness, reasons}`. The LLM returns *sentence indices*, not raw timestamps — hallucinated times are impossible. Fallback to the mechanical path only triggers on: no LLM key, transcript > `MAX_SENTENCES_FOR_LLM` (800), or API/JSON failure.
- **Every pick is snapped to sentence boundaries.** `snap_to_sentence_boundaries` walks back to a sentence start and forward to the next `.!?`, then pads 1.5s on each side (clamped by adjacent sentence edges). This is what guarantees no mid-sentence cuts.
- **`standalone` is a hard gate.** `pick_top(require_standalone=True)` drops clips the LLM/heuristic flagged as needing prior context. Final ranking is `0.65·score + 0.35·completeness`.
- **Fallback-on-empty, not failure.** Any LLM failure degrades to the heuristic — the pipeline still produces clips even offline.

---

## Config (wire format)

`ClipConfig` in `models.py` is the shared schema. Frontend's `OutputConfig` mirrors it:

```ts
{
  aspect_ratio: "9:16" | "1:1" | "16:9",
  clip_length: "auto" | "15-30" | "30-60" | "60-90",    // ranges, not fixed durations
  clip_count: "auto" | "3" | "5" | "8" | "10",           // "auto" → up to MAX_CLIPS strong clips
  caption_mode: "normal" | "highlighted",                // word-highlight toggle
  font_family: "montserrat" | "inter" | "poppins" | "system",
  caption_size: "responsive_medium",
  caption_position: "bottom" | "center" | "top",
  burn_captions: boolean,                                // false → .srt sidecar only
  crop_mode: "center" | "face" | "smart",                // only center is implemented
  // caption_style exists for backwards compat — ignored by the renderer
}
```

`ClipLength.target_range` parses the enum value into `(min, max)` seconds. `auto` → `None`, which falls back to 15–60s in both paths.

`ClipConfig.clip_count_value` parses the count: `"auto"` → `None` (the LLM is asked for as many genuinely strong, standalone clips as the talk holds; `jobs.py` then keeps up to `models.MAX_CLIPS = 10`), a number → exactly that many of the best (clamped to `MAX_CLIPS`). `selection.find_clips(max_clips=...)` switches the prompt between "return exactly N" and "return up to N strong ones"; `pick_top(limit=final_limit)` applies the final cut.

---

## Non-obvious conventions

- **`caption_style` is deprecated.** Still accepted in request bodies (so older clients don't 422) but the renderer only reads `caption_mode` + `font_family` + `caption_size`. Don't re-add per-preset logic.
- **Captions were too big before — keep them responsive.** `captions._compute_metrics` scales off the *shorter edge* of the output resolution (1080 → 59px font). Don't reintroduce literal font sizes.
- **SRT is always written when words exist.** Even when `burn_captions=True`, the `.srt` sidecar is produced. `subtitle_path` on the Clip only gets set when the file was actually emitted.
- **`config` is snapshotted per clip.** `Clip.config` records the config used to render *that specific clip*, which is what the detail view's quick-restyle reads. The regenerate endpoint writes a new config onto the Clip record.
- **LLM-path sentence count cap.** `selection.MAX_SENTENCES_FOR_LLM = 1600` (≈2 hours of speech — this build targets long spiritual lectures, so the cap is set high to keep them on the LLM path). Past this the module returns `[]` and the pipeline falls back. Hierarchical chunking is a future-work hook; the comment in `selection.py` flags it.
- **Selection prompt is tuned for spiritual content.** `selection._system_prompt` is written for long lectures/satsangs from a contemporary mystic (Dr. Baffour Jan; in the spirit of Sadhguru/Eckhart Tolle/Mooji/Osho). It looks for complete, standalone *teachings* (setup → unfolding → the insight landing) and favors themes like the Self, awareness/presence, ego, suffering, fear, death, love, surrender, freedom, and the divine — not the generic "viral hook / money / status" framing. It explicitly skips housekeeping (greetings, scheduling, un-quoted audience questions). The output schema (sentence-id ranges + score/standalone/completeness/reasons) is unchanged.
- **Never shell out to a bare `"ffmpeg"`/`"ffprobe"`.** Use `clipforge.ffmpeg.ffmpeg_path()` / `ffprobe_path()`. A Finder-launched `.app` gets the minimal launchd PATH (no `/opt/homebrew/bin`), so a bare lookup raises `FileNotFoundError` in the packaged build even though it works under `pnpm tauri dev`. The resolver prefers a binary bundled in the PyInstaller payload (`sys._MEIPASS`), then PATH, then common Homebrew dirs; override with `$CLIPFORGE_FFMPEG`/`$CLIPFORGE_FFPROBE`. `build_sidecar.sh` calls `fetch_ffmpeg.sh` to download a static libass build into `backend/vendor/ffmpeg/<triple>/` (gitignored) and `--add-binary`s it. If that build lacks libass, caption burn-in degrades gracefully (see `has_subtitles_filter`).
- **Fonts are libass-resolved.** `rendering._fontsdir_option()` returns `backend/clipforge/fonts/` if non-empty, and passes it as `fontsdir` to the `subtitles` filter. Drop `Montserrat-*.ttf` etc. in there to guarantee rendering across machines. Without bundled fonts, libass falls back to system matches.
- **API keys persist in the macOS Keychain, not on disk.** `src-tauri/src/lib.rs` exposes `get_secret`/`set_secret`/`delete_secret` IPC commands (keyring crate, service `com.clipforge.app`). `app/src/lib/secrets.ts` wraps them; `SettingsDialog` writes the key on save, and `App.tsx` calls `bootstrapSidecarSettings()` on launch to re-push the stored key into the in-memory sidecar via `POST /settings`. The provider choice lives in `localStorage`. The Python side still never writes keys to disk.
- **DaVinci export.** `services/export.py` turns `Clip.start`/`Clip.end` (source-relative seconds) into three formats: **FCPXML** (`/jobs/{id}/export/fcpxml`, the recommended path — relinks the source by absolute file path, so it imports as a timeline in one step), CMX3600 EDL (`/jobs/{id}/export/edl`, relinks by reel/timecode and *fails* when the source's timecode extents don't match — common with `.mov` recordings), and a marker CSV (`/jobs/{id}/export/markers.csv`). FCPXML times are frame-aligned rationals built from the exact `r_frame_rate` fraction (probed via `export.probe_media`); EDL/CSV use NON-DROP FRAME timecode. Buttons live in `ProcessingPage` header when a job has clips.
- **Manual clip ranges are authoritative.** `POST /jobs/{id}/clips/{idx}/range` rebuilds a `Segment` from `Job.transcript`, replaces the matching `job.segments` entry, and renders with `enforce_length_limit=False`. This keeps newly included words/captions, later restyles, and DaVinci exports aligned with the reviewed cut. The source preview is streamed by `GET /jobs/{id}/source`. Manual ranges are limited to 1–180 seconds.
- **Titlebar geometry lives in `lib/windowChrome.ts`.** Both the macOS traffic-light position (set via `trafficLightPosition` in `tauri.conf.json`) and the floating sidebar-toggle button derive their coordinates from the same constants there. The non-obvious bit: Tauri's `trafficLightPosition.y` is *padding added to the titlebar container height*, not a button-frame top — the visible light center lands at `TRAFFIC_LIGHT_Y + 2`. The file's comments explain the math; don't reverse-engineer it again.
- **`data-tauri-drag-region`** must sit on the sidebar's top inset and the main column's drag strip — both reserve `TITLEBAR_HEIGHT` and let the user drag the window from titlebar negative space. The sidebar body itself must NOT be a drag region.
- **Icons are Phosphor (`@phosphor-icons/react`).** Use the `weight` prop ("regular" default, "bold" for emphasis, "fill" for play glyphs / sparkles), never `strokeWidth`. The sidebar uses 14px icons (`h-3.5 w-3.5`) at default weight; primary CTAs pair a 14px icon with the label.
- **Button sizing comes from `components/ui/button.tsx`.** Defaults: `default` 32px (`h-8`), `sm` 28px (`h-7`), `icon` 32px (`h-8 w-8`). Sidebar rows are 28px (`h-7`), recent items 24px (`h-6`). Don't reintroduce taller `h-9`/`h-10` defaults — the visual language is intentionally compact to read as a macOS-native app.
- **Job state is in-memory only.** `JobStore` uses a dict + RLock. Jobs don't survive sidecar restart. Clip MP4s and `.srt` files do persist on disk under `~/Library/Application Support/ClipForge/jobs/<id>/`.

---

## Running the project

```bash
# Backend (dev, standalone)
cd backend
uv sync --extra dev
uv run uvicorn clipforge.server:app --port 8765

# Frontend (dev, standalone — falls back to http://127.0.0.1:8765)
cd app
pnpm install
pnpm dev

# Full Tauri app (needs the sidecar binary built first)
cd backend && ./build_sidecar.sh
cd app && pnpm tauri dev

# Tests
cd backend && uv run pytest -q
cd app && pnpm tsc --noEmit
```

Provider keys live only in the sidecar process memory. The Tauri shell pushes them over `POST /settings` on startup from the macOS keychain — nothing touches disk on the Python side.

---

## Where to look for common tasks

| Task                                         | Start here                                          |
| -------------------------------------------- | --------------------------------------------------- |
| Change what the LLM is asked for             | `services/selection.py:_system_prompt`              |
| Change scoring rubric (fallback path)        | `services/scoring.py:SYSTEM_PROMPT`                 |
| Change clip-length semantics                 | `models.py:ClipLength` + `target_range` property    |
| Change caption style / size / font mapping   | `captions.py` (`_SIZE_PROFILES`, `_FONT_NAMES`)     |
| Change sentence-snap padding                 | `services/segmentation.py:snap_to_sentence_boundaries` args |
| Add a new config field                       | `models.py` → `api.ts` types → `OutputConfigPanel`  |
| Add a new API endpoint                       | `server.py` (wire it to `JobStore` where relevant)  |
| Adjust titlebar / traffic-light alignment    | `app/src/lib/windowChrome.ts` + `tauri.conf.json`   |
| Adjust button / sidebar row heights          | `components/ui/button.tsx`, `sidebar/Sidebar.tsx`   |
| Add a new sidebar tool                       | append to `TOOLS` in `sidebar/Sidebar.tsx`          |
| Add a ⌘K palette command                     | `components/CommandPalette.tsx` (`commands` array)  |
| Change/bundle the ffmpeg binary              | `clipforge/ffmpeg.py`, `fetch_ffmpeg.sh`, `build_sidecar.sh` |
| Change API-key persistence                   | `src-tauri/src/lib.rs` (keychain cmds) + `lib/secrets.ts` |
| Change a timeline-export format              | `services/export.py` + `/export/*` routes in `server.py` |
| Bundle a font                                | drop `.ttf` into `backend/clipforge/fonts/`         |

---

## Tests

`backend/tests/` — unit-level only. No integration tests for the full ffmpeg pipeline (they'd need a real video + ffmpeg+libass). Current coverage:

- `test_captions.py` — ASS/SRT output shape, responsive sizing, font selection, caption modes
- `test_segmentation.py` — windowing bounds, sentence + silence splits, range semantics
- `test_scoring.py` — heuristic fallback, `pick_top` ordering, standalone filtering
- `test_selection.py` — sentence building, payload shape, range-rehydration, dedupe, fallback conditions (mocks the LLM call)
- `test_rendering.py` — aspect filters, `_clip_end` range capping, `target_range` property

Run with `uv run pytest -q` from `backend/`. Frontend has no test suite yet — `tsc --noEmit` is the guard.

---

## What's intentionally *not* in scope (per README Non-goals + current design)

- Multi-track timeline editing, clip splitting/reordering, B-roll, and subject-aware crop (center crop only). Single-clip in/out adjustment is supported in `ClipRangeEditor`.
- Multi-hour videos via the LLM path (800-sentence cap triggers fallback).
- Windows / Linux builds (macOS 12+ only).
- Persisted job history (in-memory store, reset on sidecar restart).

If a request conflicts with one of these, surface the tradeoff before implementing.
