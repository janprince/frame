"""Rank candidate segments by virality *and* context-completeness.

Dispatches to OpenAI or Anthropic (or a keyword-based heuristic when neither
is configured). The LLM is asked to return two independent signals per
segment:

    score         0-100 — classic viral potential
    standalone    bool  — does the clip stand on its own?
    completeness  0-100 — finer-grained self-containment rating

Downstream code uses `standalone` as a hard gate (discard if False) and
blends `completeness` into the final ranking so coherent clips float above
sensational-but-confusing ones.
"""
from __future__ import annotations

import json
from typing import Any

from clipforge.keywords import VIRAL_KEYWORDS
from clipforge.models import ClipScore, LLMProvider, Segment
from clipforge.settings import Settings

SYSTEM_PROMPT = """You are the fallback teaching editor for Jan Cosmic Foundation. Rank candidate segments from talks by Dr. Baffour Jan for short-form use and judge whether each clip stands on its own.

Dr. Jan's work points beyond belief and accumulated knowledge toward direct experience of the True Self. It often moves through external/inner balance, body-mind-Spirit, awareness, identity, suffering, fear, love, service, freedom, the Great Spirit, purpose, manifestation, or abundance as expressions of consciousness. Preserve the teaching's meaning. Do not reward generic hype, conflict, or sensational claims.

For each segment, output:
  • score (0-100): strength as a faithful, resonant teaching clip.
  • standalone (bool): true ONLY if the clip is fully understandable without any prior context.
  • completeness (0-100): how complete the idea feels — does it have a clear beginning, middle, and end? Does it deliver a payoff?
  • reasons: 1-3 short bullet points explaining your rating.
  • hook_title: a faithful 3-8 word title with no clickbait or invented promise.
  • core_point: one plain sentence stating exactly what the viewer learns.

A striking segment that starts mid-thought, contains unresolved pronouns, omits the audience question it answers, depends on an earlier story, or ends before the insight lands MUST get standalone=false. Prefer one whole teaching a stranger can understand cold.

Signals to weigh for score:
  • a clear opening question, distinction, paradox, reframe, or invitation inward
  • setup -> unfolding -> realization, guidance, or contemplative landing
  • a memorable analogy, contrast, or quotable line that serves the full point
  • universal human relevance: Self, mind, fear, suffering, love, death, freedom, purpose, work, service, or abundance
  • fidelity, clarity, emotional or contemplative resonance, and lack of filler

Return JSON: {"scores": [{"id": "...", "score": 0-100, "standalone": bool, "completeness": 0-100, "reasons": ["..."], "hook_title": "...", "core_point": "..."}]}
Include EVERY segment id from the input. Scores should have meaningful spread.
"""

# Shared JSON schema for both providers' structured-output modes.
_SCORES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "score": {"type": "number"},
                    "standalone": {"type": "boolean"},
                    "completeness": {"type": "number"},
                    "reasons": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "hook_title": {"type": "string"},
                    "core_point": {"type": "string"},
                },
                "required": [
                    "id", "score", "standalone", "completeness", "reasons",
                    "hook_title", "core_point",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": ["scores"],
    "additionalProperties": False,
}


def _build_payload(segments: list[Segment]) -> list[dict[str, Any]]:
    return [
        {"id": s.id, "duration": round(s.duration, 1), "text": s.text[:1200]}
        for s in segments
    ]


# ---------------------------------------------------------------------------
# Heuristic fallback
# ---------------------------------------------------------------------------

# Punctuation that signals a complete thought when it terminates the segment.
_TERMINAL_PUNCT = (".", "!", "?")


def _heuristic_standalone(seg: Segment) -> tuple[bool, float]:
    """Cheap self-containment guess when no LLM is available.

    Standalone heuristic: the segment ends on a terminal punctuation mark and
    starts with a capital letter (rough proxy for a fresh sentence).
    `completeness` scales with how many sentence terminators the clip
    contains — more closed sentences means a fuller arc.
    """
    text = seg.text.strip()
    if not text:
        return False, 0.0
    ends_ok = text.endswith(_TERMINAL_PUNCT)
    starts_ok = text[0].isupper() or text[0].isdigit()
    terminators = sum(text.count(p) for p in _TERMINAL_PUNCT)
    completeness = min(100.0, 40.0 + 15.0 * terminators)
    if not ends_ok:
        completeness = min(completeness, 45.0)
    return (ends_ok and starts_ok), completeness


def _heuristic_score(seg: Segment) -> ClipScore:
    text = seg.text.lower()
    hits = [k for k in VIRAL_KEYWORDS if k in text]
    exclam = text.count("!")
    question = text.count("?")
    base = 40 + 8 * len(hits) + 4 * exclam + 3 * question
    base += min(15, len(seg.words) // 20)
    standalone, completeness = _heuristic_standalone(seg)
    return ClipScore(
        id=seg.id,
        score=min(95.0, float(base)),
        standalone=standalone,
        completeness=completeness,
        reasons=(
            [f"keywords: {', '.join(sorted(hits)[:3])}"] if hits
            else ["heuristic fallback — no LLM key configured"]
        ),
        hook_title=_fallback_title(seg.text),
        core_point=" ".join(seg.text.split())[:240],
    )


def _fallback_title(text: str) -> str:
    """Create a restrained title when the LLM path is unavailable."""
    clean = " ".join(text.split()).strip(" -—:;,.!?")
    words = clean.split()
    if not words:
        return "A Teaching to Sit With"
    title = " ".join(words[:7])
    return title if len(words) <= 7 else f"{title}…"


def _heuristic(segments: list[Segment]) -> list[ClipScore]:
    return [_heuristic_score(s) for s in segments]


def _merge_with_fallback(
    segments: list[Segment], by_id: dict[str, dict[str, Any]]
) -> list[ClipScore]:
    out: list[ClipScore] = []
    for seg in segments:
        raw = by_id.get(seg.id)
        if raw:
            # Providers sometimes omit the new fields — fall back gracefully.
            heur_standalone, heur_completeness = _heuristic_standalone(seg)
            out.append(
                ClipScore(
                    id=seg.id,
                    score=float(raw.get("score", 0)),
                    standalone=bool(raw.get("standalone", heur_standalone)),
                    completeness=float(raw.get("completeness", heur_completeness)),
                    reasons=list(raw.get("reasons") or [])[:3],
                    hook_title=" ".join(
                        str(raw.get("hook_title") or _fallback_title(seg.text)).split()
                    )[:80],
                    core_point=" ".join(
                        str(raw.get("core_point") or seg.text).split()
                    )[:240],
                )
            )
        else:
            # LLM missed this ID — fill in with heuristic so we don't drop it.
            out.append(_heuristic_score(seg))
    return out


# ---------------------------------------------------------------------------
# OpenAI
# ---------------------------------------------------------------------------

async def _score_with_openai(
    segments: list[Segment], *, api_key: str, model: str
) -> list[ClipScore]:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=api_key)
    resp = await client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        temperature=0.2,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps({"segments": _build_payload(segments)}),
            },
        ],
    )
    raw = resp.choices[0].message.content or "{}"
    data = json.loads(raw)
    by_id = {s["id"]: s for s in data.get("scores", []) if "id" in s}
    return _merge_with_fallback(segments, by_id)


# ---------------------------------------------------------------------------
# Anthropic
# ---------------------------------------------------------------------------

async def _score_with_anthropic(
    segments: list[Segment], *, api_key: str, model: str
) -> list[ClipScore]:
    from anthropic import AsyncAnthropic

    client = AsyncAnthropic(api_key=api_key)
    resp = await client.messages.create(
        model=model,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        output_config={
            "format": {"type": "json_schema", "schema": _SCORES_SCHEMA},
        },
        messages=[
            {
                "role": "user",
                "content": json.dumps({"segments": _build_payload(segments)}),
            }
        ],
    )
    # With json_schema output, the first (and only) text block holds valid JSON.
    text = next((b.text for b in resp.content if b.type == "text"), "{}")
    data = json.loads(text)
    by_id = {s["id"]: s for s in data.get("scores", []) if "id" in s}
    return _merge_with_fallback(segments, by_id)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

async def score_segments(
    segments: list[Segment], settings: Settings
) -> list[ClipScore]:
    """Score segments using the configured provider, with graceful fallback."""
    if not segments:
        return []

    provider = settings.llm_provider

    # Explicit heuristic selection short-circuits.
    if provider == LLMProvider.heuristic:
        return _heuristic(segments)

    # Missing key for the selected provider → heuristic.
    if provider == LLMProvider.openai and not settings.openai_api_key:
        return _heuristic(segments)
    if provider == LLMProvider.anthropic and not settings.anthropic_api_key:
        return _heuristic(segments)

    try:
        if provider == LLMProvider.openai:
            return await _score_with_openai(
                segments,
                api_key=settings.openai_api_key or "",
                model=settings.openai_model,
            )
        if provider == LLMProvider.anthropic:
            return await _score_with_anthropic(
                segments,
                api_key=settings.anthropic_api_key or "",
                model=settings.anthropic_model,
            )
    except Exception as e:  # noqa: BLE001
        # Network outage, auth failure, rate limit — degrade rather than abort.
        print(f"[scoring] {provider.value} call failed ({e!r}); using heuristic")
        return _heuristic(segments)

    return _heuristic(segments)


# Final ranking = viral score weighted by completeness. A clip needs BOTH a
# strong hook AND a self-contained structure to float to the top; the 0.65 /
# 0.35 split keeps the LLM's virality signal dominant while letting a well-
# arced clip beat a sensational fragment.
_SCORE_WEIGHT = 0.65
_COMPLETENESS_WEIGHT = 0.35


def _final_score(sc: ClipScore) -> float:
    return _SCORE_WEIGHT * sc.score + _COMPLETENESS_WEIGHT * sc.completeness


def filter_standalone(
    pairs: list[tuple[Segment, ClipScore]],
) -> list[tuple[Segment, ClipScore]]:
    """Drop clips the validator flagged as not self-contained.

    Quality-over-quantity: callers may end up with fewer than the requested
    number of clips, which is the intended behaviour.
    """
    return [p for p in pairs if p[1].standalone]


def pick_top(
    segments: list[Segment],
    scores: list[ClipScore],
    *,
    limit: int = 5,
    require_standalone: bool = True,
) -> list[tuple[Segment, ClipScore]]:
    """Rank segments by `_final_score` and return the top `limit`.

    When `require_standalone` is True (default), clips the validator rejected
    are dropped *before* the top-N cut. Set to False for testing or when the
    caller wants to apply its own filtering.
    """
    by_id = {s.id: s for s in segments}
    paired = [(by_id[sc.id], sc) for sc in scores if sc.id in by_id]
    if require_standalone:
        paired = filter_standalone(paired)
    paired.sort(key=lambda p: _final_score(p[1]), reverse=True)
    return paired[:limit]
