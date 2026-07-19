"""In-memory job store + async pipeline runner.

A Job flows through six states; each service module advances the job and
appends an event. The runner is a single `asyncio.Task` per job, so two
videos can be processed concurrently but one job is serial — transcription
is CPU-bound and won't benefit from parallelism within a job.
"""
from __future__ import annotations

import asyncio
import time
import traceback
import uuid
from pathlib import Path
from threading import RLock

from clipforge.models import (
    MAX_CLIPS,
    Clip,
    ClipConfig,
    ClipScore,
    Job,
    JobEvent,
    JobState,
    Segment,
    TranscriptSegment,
)
from clipforge.services import (
    export,
    rendering,
    scoring,
    segmentation,
    selection,
    transcription,
)
from clipforge.settings import get_settings


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = RLock()

    def create(self, source_path: str, config: ClipConfig | None = None) -> Job:
        job = Job(
            id=uuid.uuid4().hex[:12],
            source_path=source_path,
            config=config or ClipConfig(),
        )
        with self._lock:
            self._jobs[job.id] = job
        self._event(job, JobState.queued, "Job created")
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def _event(self, job: Job, state: JobState, message: str = "") -> None:
        with self._lock:
            job.state = state
            job.events.append(JobEvent(ts=time.time(), state=state, message=message))

    def _progress(self, job: Job, value: float) -> None:
        with self._lock:
            job.progress = max(0.0, min(1.0, value))

    def _fail(self, job: Job, err: Exception) -> None:
        with self._lock:
            job.state = JobState.error
            job.error = f"{type(err).__name__}: {err}"
            job.events.append(
                JobEvent(ts=time.time(), state=JobState.error, message=job.error)
            )

    async def run(self, job: Job) -> None:
        """Drive the job through the full pipeline. Runs on the event loop."""
        settings = get_settings()
        out_dir = settings.jobs_dir / job.id
        out_dir.mkdir(parents=True, exist_ok=True)

        try:
            # --- 1. Extract audio -----------------------------------------
            self._event(job, JobState.extracting_audio, "Extracting audio track")
            self._progress(job, 0.05)
            audio_path = out_dir / "audio.wav"
            await asyncio.to_thread(
                transcription.extract_audio, Path(job.source_path), audio_path
            )

            # --- 2. Transcribe --------------------------------------------
            self._event(job, JobState.transcribing, "Transcribing with Whisper")
            self._progress(job, 0.15)
            transcript: list[TranscriptSegment] = await asyncio.to_thread(
                transcription.transcribe, audio_path, settings.whisper_model
            )
            job.transcript = transcript
            self._progress(job, 0.55)

            # --- 3. Find candidate clips ----------------------------------
            # Preferred path: hand the whole transcript to the LLM and let it
            # pick where the clips actually live (see services/selection.py).
            # Fallback path: mechanical silence/sentence windowing + LLM
            # ranking — same logic used before AI-driven selection.
            target_range = job.config.target_range
            # Cap snapped/rendered clips at the range's upper edge (the snap
            # pass extends to sentence boundaries, which can spill a few
            # seconds past the user-picked max).
            max_dur = float(target_range[1]) if target_range else None

            # How many clips to keep. None ("auto") → up to MAX_CLIPS of
            # whatever is strong; an int → exactly that many of the best.
            desired_count = job.config.clip_count_value
            final_limit = desired_count if desired_count is not None else MAX_CLIPS

            self._event(
                job,
                JobState.segmenting,
                f"Finding clips with {settings.llm_provider.value}",
            )
            pairs: list[tuple[Segment, ClipScore]] = await selection.find_clips(
                transcript,
                settings,
                target_range=target_range,
                max_clips=desired_count,
            )

            if not pairs:
                # Fallback — mechanical windowing, then LLM scoring.
                self._event(
                    job,
                    JobState.segmenting,
                    "LLM selection unavailable — building candidates mechanically",
                )
                raw_segments: list[Segment] = segmentation.build_segments(
                    transcript, target_range=target_range
                )
                fallback_segments: list[Segment] = segmentation.snap_all(
                    raw_segments,
                    transcript,
                    pad_before=1.5,
                    pad_after=1.5,
                    max_duration=max_dur,
                )
                if not fallback_segments:
                    raise RuntimeError("No usable segments found in transcript")
                self._event(
                    job,
                    JobState.scoring,
                    f"Scoring {len(fallback_segments)} segments via {settings.llm_provider.value}",
                )
                fallback_scores = await scoring.score_segments(
                    fallback_segments, settings
                )
                pairs = list(zip(fallback_segments, fallback_scores))

            # Snap every pick to sentence boundaries with a small context
            # buffer — no mid-sentence starts, no abrupt tails. Applies to
            # both LLM-picked and mechanical paths.
            self._event(job, JobState.scoring, "Snapping to sentence boundaries")
            all_words = segmentation.flatten_words(transcript)
            snapped_pairs: list[tuple[Segment, ClipScore]] = []
            for seg, sc in pairs:
                snapped = segmentation.snap_to_sentence_boundaries(
                    seg,
                    all_words,
                    pad_before=1.5,
                    pad_after=1.5,
                    max_duration=max_dur,
                )
                # Carry the original score over (id stays the same —
                # snap_to_sentence_boundaries preserves `segment.id`).
                snapped_pairs.append((snapped, sc))

            job.segments = [p[0] for p in snapped_pairs]
            self._progress(job, 0.65)

            # Apply the standalone gate and pick the top `final_limit` by score.
            segs_only = [p[0] for p in snapped_pairs]
            scores_only = [p[1] for p in snapped_pairs]
            top = scoring.pick_top(
                segs_only, scores_only, limit=final_limit, require_standalone=True
            )
            if not top:
                # Everything failed the standalone gate. Fall back to the
                # ranking without the gate so the user still gets *something*.
                print(
                    "[jobs] all candidates failed standalone validation; "
                    "falling back to unfiltered ranking"
                )
                top = scoring.pick_top(
                    segs_only, scores_only, limit=final_limit,
                    require_standalone=False,
                )
            self._progress(job, 0.70)

            # --- 5. Render clips ------------------------------------------
            render_msg = f"Rendering {len(top)} clips"
            if not rendering.has_subtitles_filter():
                render_msg += " (captions disabled: ffmpeg lacks libass — install ffmpeg-full)"
            self._event(job, JobState.rendering, render_msg)
            clips: list[Clip] = []
            for i, (seg, sc) in enumerate(top):
                clip_path = out_dir / f"clip_{i + 1:02d}.mp4"
                await asyncio.to_thread(
                    rendering.render_clip,
                    source=Path(job.source_path),
                    segment=seg,
                    out_path=clip_path,
                    config=job.config,
                    hook_title=sc.hook_title,
                )
                srt_path = clip_path.with_suffix(".srt")
                clips.append(
                    Clip(
                        id=seg.id,
                        start=seg.start,
                        end=seg.end,
                        text=seg.text,
                        score=sc.score,
                        reasons=sc.reasons,
                        hook_title=sc.hook_title,
                        preview_path=str(clip_path),
                        download_path=str(clip_path),
                        subtitle_path=str(srt_path) if srt_path.exists() else None,
                        config=job.config,
                    )
                )
                # distribute 0.70 -> 0.98 across rendered clips
                self._progress(job, 0.70 + 0.28 * ((i + 1) / len(top)))
                with self._lock:
                    job.clips = clips  # progressive reveal in the UI

            self._event(job, JobState.done, f"Done — {len(clips)} clips")
            self._progress(job, 1.0)

        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self._fail(job, e)


    async def regenerate_clip(
        self, job: Job, idx: int, new_config: ClipConfig
    ) -> Clip:
        """Re-render a single clip with a different config.

        Looks the original segment up on the job by clip id, runs the full
        render in a thread, replaces the Clip record in place, and returns
        the updated record. Raises on missing job / out-of-range idx /
        missing source segment.
        """
        if idx < 0 or idx >= len(job.clips):
            raise ValueError("clip index out of range")
        target_clip = job.clips[idx]
        segment = next((s for s in job.segments if s.id == target_clip.id), None)
        if segment is None:
            raise RuntimeError("source segment is no longer available")

        out_dir = get_settings().jobs_dir / job.id
        clip_path = out_dir / f"clip_{idx + 1:02d}.mp4"

        await asyncio.to_thread(
            rendering.render_clip,
            source=Path(job.source_path),
            segment=segment,
            out_path=clip_path,
            config=new_config,
            hook_title=target_clip.hook_title,
            # Restyling preserves the reviewed cut exactly. The configured
            # length band only constrains automatic selection.
            enforce_length_limit=False,
        )

        srt_path = clip_path.with_suffix(".srt")
        updated = Clip(
            id=target_clip.id,
            start=target_clip.start,
            end=target_clip.end,
            text=target_clip.text,
            score=target_clip.score,
            reasons=target_clip.reasons,
            hook_title=target_clip.hook_title,
            preview_path=str(clip_path),
            download_path=str(clip_path),
            subtitle_path=str(srt_path) if srt_path.exists() else None,
            config=new_config,
        )
        with self._lock:
            job.clips[idx] = updated
        return updated

    async def update_clip_range(
        self, job: Job, idx: int, *, start: float, end: float
    ) -> Clip:
        """Replace one clip's source boundaries and render that exact range."""
        if idx < 0 or idx >= len(job.clips):
            raise ValueError("clip index out of range")
        if end <= start:
            raise ValueError("clip end must be after its start")
        if end - start < 1.0:
            raise ValueError("clip must be at least 1 second long")
        if end - start > 180.0:
            raise ValueError("manual clips cannot be longer than 180 seconds")

        source = Path(job.source_path)
        media = await asyncio.to_thread(export.probe_media, source)
        transcript_end = max((seg.end for seg in job.transcript), default=0.0)
        source_duration = media.duration or transcript_end
        if source_duration > 0 and end > source_duration + 0.05:
            raise ValueError("clip end is beyond the source video")

        target_clip = job.clips[idx]
        segment = segmentation.segment_from_range(
            target_clip.id,
            job.transcript,
            start=start,
            end=end,
            fallback_text=target_clip.text,
        )
        config = target_clip.config or job.config
        out_dir = get_settings().jobs_dir / job.id
        clip_path = out_dir / f"clip_{idx + 1:02d}.mp4"

        await asyncio.to_thread(
            rendering.render_clip,
            source=source,
            segment=segment,
            out_path=clip_path,
            config=config,
            hook_title=target_clip.hook_title,
            enforce_length_limit=False,
        )

        srt_path = clip_path.with_suffix(".srt")
        updated = Clip(
            id=target_clip.id,
            start=segment.start,
            end=segment.end,
            text=segment.text,
            score=target_clip.score,
            reasons=target_clip.reasons,
            hook_title=target_clip.hook_title,
            preview_path=str(clip_path),
            download_path=str(clip_path),
            subtitle_path=str(srt_path) if srt_path.exists() else None,
            config=config,
        )
        with self._lock:
            job.clips[idx] = updated
            for segment_idx, existing in enumerate(job.segments):
                if existing.id == target_clip.id:
                    job.segments[segment_idx] = segment
                    break
            else:
                job.segments.append(segment)
        return updated


store = JobStore()


def kickoff(job: Job) -> asyncio.Task:
    """Schedule `store.run(job)` on the running event loop."""
    return asyncio.create_task(store.run(job))
