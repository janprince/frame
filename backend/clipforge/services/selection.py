"""LLM-driven clip discovery.

This module replaces the mechanical "chop into 15–60s windows then rank"
pipeline with a single LLM call that sees the entire transcript and chooses
where the clips actually live.

Flow:
    1. Group the transcript's words into numbered sentences (split on .!?).
    2. Hand the full list to the LLM with a "find viral clips" prompt.
    3. LLM returns 5–8 picks as {start_i, end_i, score, standalone,
       completeness, reasons} — inclusive sentence-index ranges.
    4. Rehydrate each range into a `Segment` (with its matching words) +
       `ClipScore`.
    5. Caller snaps to sentence boundaries for padding, applies the
       standalone gate, and picks the top N.

Hallucinated timestamps are not possible because the LLM returns sentence
**indices**, which we look up directly in our sentence list. The LLM never
emits a raw float time.

Fallback: when no LLM is configured, the transcript is too long to fit in
context, or the API call fails, `find_clips` returns an empty list and the
caller falls back to `segmentation.build_segments` + `scoring.score_segments`.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any

from clipforge.models import (
    ClipScore,
    LLMProvider,
    Segment,
    TranscriptSegment,
    Word,
)
from clipforge.services.segmentation import flatten_words
from clipforge.settings import Settings

# A ~1h podcast transcribes to roughly 400–600 sentences. 800 is a generous
# ceiling that still fits comfortably in gpt-4o-mini's 128k context with room
# for the system prompt and response. Past this we fall back to the
# mechanical pipeline — proper long-form support will need a hierarchical
# pass (see docstring).
MAX_SENTENCES_FOR_LLM = 800

# Per-sentence text truncation in the payload — enough to carry meaning,
# small enough to keep the prompt tight. Most transcribed sentences are well
# under 200 chars; long monologues get snipped.
_MAX_SENTENCE_CHARS = 240

# How many clips we ask for. The caller will still cap at `limit` (default
# 5); asking for a few extra lets `pick_top` drop weak ones without leaving
# the user with 2 clips when they expected 5.
_TARGET_PICKS = 8

_TERMINATORS = (".", "!", "?")


@dataclass
class _Sentence:
    i: int
    start: float
    end: float
    text: str
    words: list[Word]


# ---------------------------------------------------------------------------
# Transcript → numbered sentences
# ---------------------------------------------------------------------------

def _is_terminator(word_text: str) -> bool:
    stripped = word_text.strip().rstrip("\"')]")
    return bool(stripped) and stripped[-1] in _TERMINATORS


def _build_sentences(transcript: list[TranscriptSegment]) -> list[_Sentence]:
    """Walk the flat word list, cutting after every terminator-carrying word.

    Whisper's own segment boundaries are ignored — they don't always align
    with grammatical sentences (mid-clause pauses, recogniser quirks). Using
    punctuation as the split signal gives the LLM a clean, numbered list of
    "thoughts" to reason about.
    """
    words = flatten_words(transcript)
    out: list[_Sentence] = []
    buf: list[Word] = []
    for w in words:
        buf.append(w)
        if _is_terminator(w.text):
            out.append(
                _Sentence(
                    i=len(out),
                    start=buf[0].start,
                    end=buf[-1].end,
                    text=" ".join(x.text.strip() for x in buf),
                    words=buf,
                )
            )
            buf = []
    # Trailing fragment that never saw a terminator — still surface it so
    # late-video content isn't invisible to the LLM.
    if buf:
        out.append(
            _Sentence(
                i=len(out),
                start=buf[0].start,
                end=buf[-1].end,
                text=" ".join(x.text.strip() for x in buf),
                words=buf,
            )
        )
    return out


# ---------------------------------------------------------------------------
# LLM prompt + schema
# ---------------------------------------------------------------------------

def _system_prompt(target_range: tuple[int, int] | None) -> str:
    if target_range is None:
        length_hint = (
            "Aim for 15–60 second picks; typical sweet spot is 20–45s."
        )
    else:
        lo, hi = target_range
        length_hint = (
            f"Each pick MUST be between {lo} and {hi} seconds long. "
            f"Do not return clips shorter than {lo}s or longer than {hi}s."
        )
    return (
        "You identify the best short-form video clips hiding inside a "
        "long-form transcript.\n\n"
        "Input: a numbered list of sentences spoken in the video. Each entry "
        "has an integer id `i`, a timestamp `t` (mm:ss), and the sentence "
        "text.\n\n"
        f"Your job: pick up to {_TARGET_PICKS} spans of consecutive "
        "sentences that would make excellent standalone short-form clips. "
        f"{length_hint}\n\n"
        "Optimise each pick for:\n"
        "  • strong hook in the FIRST sentence (something that makes a "
        "scroller stop)\n"
        "  • complete thought — beginning, middle, and a payoff\n"
        "  • emotional intensity, surprise, stakes, or conflict\n"
        "  • resonant themes: money, relationships, power, regret, fear, "
        "success\n\n"
        "Hard rules:\n"
        "  • DO NOT pick a span that starts mid-thought or references "
        "context the viewer can't see (set standalone=false instead of "
        "including it).\n"
        "  • DO NOT end before the point lands — extend to the closing "
        "sentence of the idea.\n"
        "  • Picks MUST NOT overlap in sentence-id range.\n"
        "  • Prefer the tightest span that still contains the full idea.\n\n"
        "For each pick return:\n"
        "  • start_i, end_i (ints) — inclusive sentence-id range\n"
        "  • score (0–100) — viral potential\n"
        "  • standalone (bool) — understandable without prior context (should "
        "be true for picks you actually want rendered)\n"
        "  • completeness (0–100) — how complete the thought feels\n"
        "  • reasons (1–3 short strings)\n\n"
        "Return JSON: "
        "{\"clips\": [{\"start_i\": int, \"end_i\": int, \"score\": number, "
        "\"standalone\": bool, \"completeness\": number, "
        "\"reasons\": [\"...\"]}]}\n"
    )


_CLIPS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "clips": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "start_i": {"type": "integer"},
                    "end_i": {"type": "integer"},
                    "score": {"type": "number"},
                    "standalone": {"type": "boolean"},
                    "completeness": {"type": "number"},
                    "reasons": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": [
                    "start_i",
                    "end_i",
                    "score",
                    "standalone",
                    "completeness",
                    "reasons",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": ["clips"],
    "additionalProperties": False,
}


def _format_time(t: float) -> str:
    m = int(t // 60)
    s = int(t % 60)
    return f"{m}:{s:02d}"


def _build_user_payload(sentences: list[_Sentence]) -> dict[str, Any]:
    return {
        "sentences": [
            {
                "i": s.i,
                "t": _format_time(s.start),
                "text": (
                    s.text
                    if len(s.text) <= _MAX_SENTENCE_CHARS
                    else s.text[: _MAX_SENTENCE_CHARS - 1] + "…"
                ),
            }
            for s in sentences
        ],
    }


# ---------------------------------------------------------------------------
# Parse LLM output → (Segment, ClipScore) pairs
# ---------------------------------------------------------------------------

def _pick_to_pair(
    raw: dict[str, Any],
    sentences: list[_Sentence],
    all_words: list[Word],
) -> tuple[Segment, ClipScore] | None:
    try:
        start_i = int(raw["start_i"])
        end_i = int(raw["end_i"])
    except (KeyError, ValueError, TypeError):
        return None

    n = len(sentences)
    if n == 0:
        return None
    start_i = max(0, min(start_i, n - 1))
    end_i = max(start_i, min(end_i, n - 1))

    start_t = sentences[start_i].start
    end_t = sentences[end_i].end
    if end_t - start_t < 1.0:  # degenerate — drop
        return None

    words = [w for w in all_words if w.start >= start_t and w.end <= end_t]
    text = " ".join(s.text for s in sentences[start_i : end_i + 1]).strip()

    seg_id = uuid.uuid4().hex[:10]
    segment = Segment(
        id=seg_id, start=start_t, end=end_t, text=text, words=words
    )
    score = ClipScore(
        id=seg_id,
        score=float(raw.get("score", 50.0)),
        standalone=bool(raw.get("standalone", True)),
        completeness=float(raw.get("completeness", 60.0)),
        reasons=list(raw.get("reasons") or [])[:3],
    )
    return segment, score


# ---------------------------------------------------------------------------
# Provider calls
# ---------------------------------------------------------------------------

async def _call_openai(
    payload: dict[str, Any],
    *,
    system_prompt: str,
    api_key: str,
    model: str,
) -> dict[str, Any]:
    from openai import AsyncOpenAI

    client = AsyncOpenAI(api_key=api_key)
    resp = await client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        temperature=0.2,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(payload)},
        ],
    )
    return json.loads(resp.choices[0].message.content or "{}")


async def _call_anthropic(
    payload: dict[str, Any],
    *,
    system_prompt: str,
    api_key: str,
    model: str,
) -> dict[str, Any]:
    from anthropic import AsyncAnthropic

    client = AsyncAnthropic(api_key=api_key)
    resp = await client.messages.create(
        model=model,
        max_tokens=4096,
        system=system_prompt,
        output_config={
            "format": {"type": "json_schema", "schema": _CLIPS_SCHEMA},
        },
        messages=[
            {"role": "user", "content": json.dumps(payload)},
        ],
    )
    text = next((b.text for b in resp.content if b.type == "text"), "{}")
    return json.loads(text)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

async def find_clips(
    transcript: list[TranscriptSegment],
    settings: Settings,
    *,
    target_range: tuple[int, int] | None = None,
) -> list[tuple[Segment, ClipScore]]:
    """Ask the configured LLM to find viral clips in the transcript.

    Returns a list of (segment, score) pairs. Returns an empty list when:
        • no LLM is configured (heuristic provider, or missing key),
        • the transcript is empty or too long for a single-shot pass,
        • the API call or JSON parsing fails.

    Callers should fall back to the mechanical pipeline on an empty result.
    """
    if not transcript:
        return []

    sentences = _build_sentences(transcript)
    if not sentences or len(sentences) > MAX_SENTENCES_FOR_LLM:
        if len(sentences) > MAX_SENTENCES_FOR_LLM:
            print(
                f"[selection] transcript has {len(sentences)} sentences "
                f"(> {MAX_SENTENCES_FOR_LLM}); falling back to mechanical"
            )
        return []

    provider = settings.llm_provider
    if provider == LLMProvider.heuristic:
        return []
    if provider == LLMProvider.openai and not settings.openai_api_key:
        return []
    if provider == LLMProvider.anthropic and not settings.anthropic_api_key:
        return []

    system_prompt = _system_prompt(target_range)
    payload = _build_user_payload(sentences)

    try:
        if provider == LLMProvider.openai:
            raw = await _call_openai(
                payload,
                system_prompt=system_prompt,
                api_key=settings.openai_api_key or "",
                model=settings.openai_model,
            )
        elif provider == LLMProvider.anthropic:
            raw = await _call_anthropic(
                payload,
                system_prompt=system_prompt,
                api_key=settings.anthropic_api_key or "",
                model=settings.anthropic_model,
            )
        else:
            return []
    except Exception as e:  # noqa: BLE001
        print(f"[selection] {provider.value} call failed ({e!r}); falling back")
        return []

    clips_raw = raw.get("clips") or []
    if not isinstance(clips_raw, list):
        return []

    all_words = flatten_words(transcript)
    pairs: list[tuple[Segment, ClipScore]] = []
    seen_ranges: set[tuple[int, int]] = set()
    for item in clips_raw:
        if not isinstance(item, dict):
            continue
        # Dedupe by exact (start_i, end_i) — prompt forbids overlap but
        # models occasionally repeat themselves.
        rng = (int(item.get("start_i", -1)), int(item.get("end_i", -1)))
        if rng in seen_ranges:
            continue
        seen_ranges.add(rng)

        pair = _pick_to_pair(item, sentences, all_words)
        if pair is not None:
            pairs.append(pair)

    return pairs
