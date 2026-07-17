import pytest

from clipforge.models import ClipScore, LLMProvider, Segment
from clipforge.services.scoring import filter_standalone, pick_top, score_segments
from clipforge.settings import Settings


def _mk(id_: str, text: str, duration: float = 20.0) -> Segment:
    return Segment(id=id_, start=0, end=duration, text=text, words=[])


def _settings(**overrides) -> Settings:
    s = Settings()
    for k, v in overrides.items():
        setattr(s, k, v)
    return s


async def test_explicit_heuristic_provider_skips_llm():
    segs = [_mk("a", "Awareness of the true Self brings freedom from fear.")]
    scores = await score_segments(segs, _settings(llm_provider=LLMProvider.heuristic))
    assert len(scores) == 1
    assert "heuristic" in " ".join(scores[0].reasons).lower() or scores[0].score > 0


async def test_missing_openai_key_falls_back_to_heuristic():
    segs = [
        _mk("a", "Awareness of the true Self brings freedom from fear."),
        _mk("b", "just a boring sentence about weather"),
    ]
    scores = await score_segments(
        segs,
        _settings(llm_provider=LLMProvider.openai, openai_api_key=None),
    )
    by_id = {s.id: s for s in scores}
    assert by_id["a"].score > by_id["b"].score


async def test_missing_anthropic_key_falls_back_to_heuristic():
    segs = [_mk("a", "Consciousness, presence, and love reveal inner freedom.")]
    scores = await score_segments(
        segs,
        _settings(llm_provider=LLMProvider.anthropic, anthropic_api_key=None),
    )
    assert len(scores) == 1
    assert scores[0].score > 40.0  # keyword hits boost it above baseline


def test_pick_top_respects_limit_and_order():
    segs = [_mk(f"s{i}", f"seg {i}") for i in range(10)]
    # All standalone + equal completeness so the ordering is driven purely by `score`.
    scores = [
        ClipScore(id=f"s{i}", score=float(i * 10), reasons=[], standalone=True, completeness=50.0)
        for i in range(10)
    ]
    picked = pick_top(segs, scores, limit=5)
    assert [p[0].id for p in picked] == ["s9", "s8", "s7", "s6", "s5"]


def test_pick_top_drops_non_standalone_clips():
    segs = [_mk(f"s{i}", f"seg {i}") for i in range(4)]
    # Highest viral score is non-standalone and must be discarded.
    scores = [
        ClipScore(id="s0", score=10.0, standalone=True, completeness=80.0),
        ClipScore(id="s1", score=30.0, standalone=True, completeness=60.0),
        ClipScore(id="s2", score=95.0, standalone=False, completeness=20.0),
        ClipScore(id="s3", score=70.0, standalone=True, completeness=90.0),
    ]
    picked = pick_top(segs, scores, limit=5)
    ids = [p[0].id for p in picked]
    assert "s2" not in ids
    # Completeness weight should lift s3 above s1.
    assert ids[0] == "s3"


def test_filter_standalone_helper():
    segs = [_mk("a", "x"), _mk("b", "y")]
    scores = [
        ClipScore(id="a", score=50.0, standalone=True),
        ClipScore(id="b", score=50.0, standalone=False),
    ]
    paired = list(zip(segs, scores))
    assert [p[0].id for p in filter_standalone(paired)] == ["a"]


@pytest.mark.asyncio
async def test_empty_input_returns_empty():
    out = await score_segments([], _settings())
    assert out == []
