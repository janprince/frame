from pathlib import Path
from types import SimpleNamespace

import pytest

from clipforge import jobs
from clipforge.jobs import JobStore
from clipforge.models import Clip, ClipConfig, Job, Segment, TranscriptSegment, Word
from clipforge.services.export import MediaInfo


@pytest.mark.asyncio
async def test_manual_range_replaces_segment_and_clip(monkeypatch, tmp_path: Path):
    source = tmp_path / "source.mov"
    source.write_bytes(b"source")
    transcript = [
        TranscriptSegment(
            start=4.0,
            end=5.0,
            text="Earlier words.",
            words=[Word(start=4.0, end=5.0, text="Earlier words.")],
        ),
        TranscriptSegment(
            start=5.2,
            end=7.0,
            text="Original teaching.",
            words=[Word(start=5.2, end=7.0, text="Original teaching.")],
        ),
    ]
    original_segment = Segment(
        id="clip-a",
        start=5.2,
        end=7.0,
        text="Original teaching.",
        words=transcript[1].words,
    )
    job = Job(
        id="job-a",
        source_path=str(source),
        transcript=transcript,
        segments=[original_segment],
        clips=[
            Clip(
                id="clip-a",
                start=5.2,
                end=7.0,
                text="Original teaching.",
                score=88,
                config=ClipConfig(),
            )
        ],
    )
    render_args: dict = {}

    def fake_render_clip(**kwargs):
        render_args.update(kwargs)
        kwargs["out_path"].parent.mkdir(parents=True, exist_ok=True)
        kwargs["out_path"].write_bytes(b"rendered")
        kwargs["out_path"].with_suffix(".srt").write_text("captions")

    monkeypatch.setattr(
        jobs,
        "get_settings",
        lambda: SimpleNamespace(jobs_dir=tmp_path / "jobs"),
    )
    monkeypatch.setattr(
        jobs.export,
        "probe_media",
        lambda _source: MediaInfo(30, 1, 1920, 1080, 20.0, True),
    )
    monkeypatch.setattr(jobs.rendering, "render_clip", fake_render_clip)

    updated = await JobStore().update_clip_range(job, 0, start=4.0, end=7.5)

    assert (updated.start, updated.end) == (4.0, 7.5)
    assert updated.text == "Earlier words. Original teaching."
    assert (job.segments[0].start, job.segments[0].end) == (4.0, 7.5)
    assert render_args["enforce_length_limit"] is False
    assert render_args["segment"] == job.segments[0]
    assert updated.subtitle_path is not None


@pytest.mark.asyncio
async def test_manual_range_rejects_invalid_duration():
    job = Job(
        id="job-a",
        source_path="source.mov",
        clips=[Clip(id="clip-a", start=2, end=5, text="", score=80)],
    )

    with pytest.raises(ValueError, match="after"):
        await JobStore().update_clip_range(job, 0, start=5.0, end=4.0)
