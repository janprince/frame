"""FastAPI surface for the Tauri sidecar.

Endpoints
  GET  /healthz                              — liveness probe
  GET  /settings                             — provider snapshot (no raw keys)
  POST /settings                             — push provider + keys from UI
  POST /jobs                                 — kick off a new pipeline
  GET  /jobs/{id}                            — job state + events + clips
  GET  /jobs/{id}/clips/{n}/file             — stream the rendered MP4
  GET  /jobs/{id}/clips/{n}/subtitles        — download the sidecar .srt
  POST /jobs/{id}/clips/{n}/regenerate       — re-render with a new ClipConfig
  POST /jobs/{id}/clips/{n}/range            — change source in/out and re-render
  GET  /jobs/{id}/export/fcpxml               — FCPXML (relinks media by path)
  GET  /jobs/{id}/export/edl                  — CMX3600 EDL (timeline of clips)
  GET  /jobs/{id}/export/markers.csv          — clip markers for the source NLE
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response

from clipforge import __version__
from clipforge.jobs import kickoff, store
from clipforge.models import (
    Clip,
    ClipConfig,
    CreateJobRequest,
    Job,
    UpdateClipRangeRequest,
    UpdateSettingsRequest,
)
from clipforge.services import export
from clipforge.settings import get_settings, redacted, update_settings

app = FastAPI(title="ClipForge Sidecar", version=__version__)

# Tauri webview lives on tauri://localhost (or http://localhost:1420 in dev).
# Simpler to just allow all origins on loopback — we only bind 127.0.0.1 anyway.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz() -> dict:
    s = get_settings()
    return {
        "ok": True,
        "version": __version__,
        "data_dir": str(s.data_dir),
        **redacted(),
    }


@app.get("/settings")
def get_settings_endpoint() -> dict:
    """Return current settings sans raw API keys (UI bootstrap)."""
    return redacted()


@app.post("/settings")
def post_settings(req: UpdateSettingsRequest) -> dict:
    update_settings(
        llm_provider=req.llm_provider,
        openai_api_key=req.openai_api_key,
        openai_model=req.openai_model,
        anthropic_api_key=req.anthropic_api_key,
        anthropic_model=req.anthropic_model,
        whisper_model=req.whisper_model,
    )
    return {"ok": True, **redacted()}


@app.post("/jobs", response_model=Job)
async def create_job(req: CreateJobRequest) -> Job:
    src = Path(req.path).expanduser()
    if not src.exists() or not src.is_file():
        raise HTTPException(status_code=400, detail=f"File not found: {src}")
    job = store.create(str(src), config=req.config)
    kickoff(job)
    return job


@app.get("/jobs/{job_id}", response_model=Job)
def get_job(job_id: str) -> Job:
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    return job


def _require_clip(job_id: str, idx: int) -> tuple[Job, Clip]:
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    if idx < 0 or idx >= len(job.clips):
        raise HTTPException(status_code=404, detail="clip index out of range")
    return job, job.clips[idx]


@app.get("/jobs/{job_id}/source")
def get_job_source(job_id: str) -> FileResponse:
    """Stream the original media for manual range preview and seeking."""
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    path = Path(job.source_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="source video missing")
    return FileResponse(path)


@app.get("/jobs/{job_id}/clips/{idx}/file")
def get_clip_file(job_id: str, idx: int) -> FileResponse:
    _, clip = _require_clip(job_id, idx)
    path = clip.preview_path
    if not path or not Path(path).exists():
        raise HTTPException(status_code=404, detail="clip file missing")
    return FileResponse(path, media_type="video/mp4", filename=Path(path).name)


@app.get("/jobs/{job_id}/clips/{idx}/subtitles")
def get_clip_subtitles(job_id: str, idx: int) -> FileResponse:
    """Return the `.srt` written alongside the clip.

    Always available when the pipeline produced word-level timestamps, even
    when captions were burned into the video — letting the user take the
    same captions into another editor.
    """
    _, clip = _require_clip(job_id, idx)
    path = clip.subtitle_path
    if not path or not Path(path).exists():
        raise HTTPException(status_code=404, detail="subtitles not available")
    return FileResponse(
        path,
        media_type="application/x-subrip",
        filename=Path(path).name,
    )


def _export_job(job_id: str) -> tuple[Job, float]:
    """Look the job up and probe its source frame rate for export."""
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    if not job.clips:
        raise HTTPException(status_code=409, detail="job has no clips yet")
    fps = export.probe_frame_rate(Path(job.source_path))
    return job, fps


@app.get("/jobs/{job_id}/export/fcpxml")
def export_fcpxml(job_id: str) -> Response:
    """FCPXML — the reliable Resolve import (relinks media by file path)."""
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    if not job.clips:
        raise HTTPException(status_code=409, detail="job has no clips yet")
    media = export.probe_media(Path(job.source_path))
    body = export.build_fcpxml(job, media)
    stem = Path(job.source_path).stem or "clipforge"
    return Response(
        content=body,
        media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="{stem}.fcpxml"'},
    )


@app.get("/jobs/{job_id}/export/edl")
def export_edl(job_id: str) -> Response:
    """CMX3600 EDL — import into Resolve to rebuild a timeline of the clips."""
    job, fps = _export_job(job_id)
    body = export.build_edl(job, fps)
    stem = Path(job.source_path).stem or "clipforge"
    return Response(
        content=body,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{stem}.edl"'},
    )


@app.get("/jobs/{job_id}/export/markers.csv")
def export_markers_csv(job_id: str) -> Response:
    """CSV of clip markers to drop on a timeline holding the full source."""
    job, fps = _export_job(job_id)
    body = export.build_marker_csv(job, fps)
    stem = Path(job.source_path).stem or "clipforge"
    return Response(
        content=body,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{stem}-markers.csv"'
        },
    )


@app.post("/jobs/{job_id}/clips/{idx}/regenerate", response_model=Clip)
async def regenerate_clip(job_id: str, idx: int, new_config: ClipConfig) -> Clip:
    """Re-render a single clip with a new caption/font/burn config.

    The source cut (start/end/words/text) is preserved — only the render
    settings change. Used by the clip detail view's "change style" action.
    """
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    try:
        return await store.regenerate_clip(job, idx, new_config)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(e)) from None


@app.post("/jobs/{job_id}/clips/{idx}/range", response_model=Clip)
async def update_clip_range(
    job_id: str, idx: int, requested: UpdateClipRangeRequest
) -> Clip:
    """Apply exact source-relative in/out points and re-render one clip."""
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    try:
        return await store.update_clip_range(
            job,
            idx,
            start=requested.start,
            end=requested.end,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(e)) from None
