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

# A ~1h talk transcribes to roughly 400–600 sentences. This product targets
# long spiritual lectures (often 60–120 min), so the ceiling is set high enough
# to keep a ~2h lecture on the preferred LLM path rather than degrading to the
# mechanical fallback. 1600 sentences still fits comfortably in gpt-4o-mini's
# 128k / claude-haiku's 200k context with room for the system prompt and
# response. Past this we fall back to the mechanical pipeline — proper
# long-form support will need a hierarchical pass (see docstring).
MAX_SENTENCES_FOR_LLM = 1600

# Per-sentence text truncation in the payload — enough to carry meaning,
# small enough to keep the prompt tight. Most transcribed sentences are well
# under 200 chars; long monologues get snipped.
_MAX_SENTENCE_CHARS = 240

# Default number of clips to ask the model for when the caller doesn't specify
# (i.e. clip_count == "auto"). We ask for a generous batch and let `pick_top`
# keep the strongest; long lectures comfortably yield this many good moments.
_DEFAULT_TARGET_PICKS = 10

# Hard ceiling on what we ever ask the model for, mirroring models.MAX_CLIPS.
_MAX_TARGET_PICKS = 10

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

def _system_prompt(
    target_range: tuple[int, int] | None,
    target_picks: int,
    *,
    exact_count: bool,
) -> str:
    if target_range is None:
        length_hint = (
            "Aim for 20-75 second clips; the ideal range is 30-60s. A spiritual "
            "insight usually needs a little room to breathe — the setup, the "
            "turn, and the landing. Completeness matters far more than hitting an "
            "exact duration."
        )
    else:
        lo, hi = target_range
        length_hint = (
            f"Prefer clips between {lo} and {hi} seconds. "
            "Stay inside that range when possible, but do not cut off the "
            "build-up or the landing of the insight just to satisfy duration. A "
            "slightly longer complete teaching is far better than an abrupt, "
            "half-finished one."
        )

    if exact_count:
        count_hint = (
            f"Return exactly {target_picks} clips — the {target_picks} strongest, "
            "most self-contained teaching moments in the talk. If fewer than "
            f"{target_picks} truly stand alone, return only the ones that do "
            "rather than padding with weak picks."
        )
    else:
        count_hint = (
            f"Return as many genuinely strong, standalone clips as the talk "
            f"contains, up to {target_picks}. A long lecture usually holds many "
            "such moments — do not artificially limit yourself, but never include "
            "a clip that is ordinary, repetitive, or incomplete just to reach a "
            "number."
        )

    return (
        "You are the senior teaching editor for the media team of Jan Cosmic "
        "Foundation. You cut short-form clips from talks by Dr. Baffour Jan, a "
        "Ghanaian spiritual master and mystic. His teaching points beyond "
        "belief, ritual, and accumulated mental knowledge toward direct "
        "experience of the True Self; the balance of external life and inner "
        "life; going beyond body and mind into Spirit; and allowing realization "
        "to become love, freedom, service, and conscious daily living. The "
        "source is a long lecture, satsang, interview, Q&A, retreat teaching, "
        "or sitting. Find complete, faithful moments of insight that a new "
        "viewer can understand and receive with no other context.\n\n"
        "Input: a numbered list of spoken sentences from the talk. Each entry "
        "has an integer id `i`, a timestamp `t` in mm:ss, and the sentence text. "
        "You must return sentence-id ranges only, never timestamps.\n\n"
        f"{count_hint} {length_hint}\n\n"
        "What makes a great Dr. Jan teaching clip:\n"
        "  - It carries one whole teaching, pointer, or realization — a single "
        "thread the speaker opens, deepens, and lands.\n"
        "  - It can be understood cold, by someone who never heard the rest of "
        "the lecture.\n"
        "  - The opening line draws the listener in without clickbait: a "
        "striking question, a reframe, a clean distinction, a paradox, a bold "
        "or tender truth, or a gentle invitation inward.\n"
        "  - The body unfolds the point — it explains, contrasts, illustrates "
        "with an image or story, or builds toward a turn.\n"
        "  - It lands: a realization, a resolution of the question, a piece of "
        "guidance, a quiet punchline, or an emotional/contemplative beat that "
        "leaves the listener with something to sit with.\n\n"
        "Dr. Jan's characteristic teaching movements to recognize:\n"
        "  - outer experience -> inner balance -> what transcends both\n"
        "  - body / pleasure, mind / happiness, and Spirit / bliss\n"
        "  - false identity or accumulated knowledge -> direct recognition of "
        "the True Self\n"
        "  - a familiar problem such as fear, suffering, desire, relationship, "
        "purpose, success, or abundance -> its root in consciousness -> a "
        "practical inward turn\n"
        "  - a precise distinction (mind versus Spirit, belief versus knowing, "
        "loneliness versus aloneness) that resolves confusion\n"
        "  - an image, story, analogy, or three-part progression whose meaning "
        "becomes clear at the end\n\n"
        "Resonant themes to favor: the True Self and self-realization; "
        "consciousness, awareness, and presence; external and internal balance; "
        "body, mind, soul, and Spirit; ego, identity, and thought; suffering and "
        "its end; fear, death, and impermanence; desire, manifestation, and "
        "attachment; purpose, work, success, and abundance seen through "
        "consciousness; love, compassion, genuine relationship, and service; "
        "surrender, stillness, freedom, liberation, God, the divine, the Great "
        "Spirit, grace; and belief or knowledge versus direct experience.\n\n"
        "Rank clips by this priority order:\n"
        "  1. a complete, standalone teaching that fully lands its point\n"
        "  2. an opening line that arrests attention or reframes the listener's "
        "experience\n"
        "  3. depth and universality: it speaks to something every human "
        "wrestles with — suffering, fear, the self, love, death, freedom\n"
        "  4. a memorable turn: a paradox, a reversal of common assumption, a "
        "vivid image or metaphor, or a quotable line of wisdom\n"
        "  5. emotional or contemplative resonance: stillness, awe, tenderness, "
        "relief, recognition, or a felt shift\n"
        "  6. tightness: no unnecessary lead-in, housekeeping, or trailing "
        "filler\n\n"
        "Before accepting a pick, silently run these tests:\n"
        "  - Cold-viewer test: can a stranger name the subject in the first "
        "few seconds and summarize the point after watching once?\n"
        "  - Pronoun test: are references such as this/that/he/they resolved "
        "inside the clip?\n"
        "  - Arc test: does the span contain setup -> development -> landing, "
        "not merely a quotable middle?\n"
        "  - Fidelity test: does the title and chosen span preserve Dr. Jan's "
        "actual meaning without exaggeration, fear-bait, or a promise he did "
        "not make?\n"
        "  - Silence test: if the final contemplative pause is part of the "
        "landing, keep it; do not mistake stillness for filler.\n\n"
        "Hard rules:\n"
        "  - Only choose consecutive sentence ranges.\n"
        "  - Do not start after the real setup has already happened.\n"
        "  - Do not start with unclear references such as 'this', 'that', 'it', "
        "'he', 'she', 'they', 'because', or 'and then' unless the meaning is "
        "clear within the selected span.\n"
        "  - Do not pick a span that depends on context outside the range (e.g. "
        "a point that only makes sense if you heard an earlier story or "
        "question).\n"
        "  - Avoid logistics and housekeeping: greetings, scheduling, references "
        "to 'yesterday's session', names of people in the room, audience "
        "questions whose wording isn't included, or organizational announcements.\n"
        "  - Do not end before the insight lands. Extend through the closing "
        "sentence of the thought.\n"
        "  - Picks must not overlap in sentence-id range.\n"
        "  - Prefer the tightest span that still preserves the full setup, "
        "unfolding, and landing.\n"
        "  - If a moment is striking but incomplete, either expand it until it is "
        "whole or do not select it.\n\n"
        "  - Do not select an isolated miracle, healing, medical, financial, or "
        "manifestation claim merely because it sounds sensational. It must be "
        "contextualized as a complete teaching and represented faithfully.\n"
        "  - Do not remove a sincere audience question when the answer depends "
        "on its wording; include the question or start where Dr. Jan restates it.\n\n"
        "Use scoring this way:\n"
        "  - score: 0-100 overall strength as a standalone spiritual clip, after "
        "weighing depth, the opening line, universality, and how much it lands.\n"
        "  - standalone: true only if a viewer can fully understand the clip "
        "cold.\n"
        "  - completeness: 0-100 for how fully the teaching resolves.\n"
        "  - hook_title: 3-8 words, specific and faithful, using the teaching's "
        "own idea; no ALL CAPS, hashtags, vague bait, or invented promise.\n"
        "  - core_point: one plain sentence stating exactly what a viewer learns. "
        "If you cannot write this clearly, the span is not a complete clip.\n"
        "  - High scores require BOTH completeness and genuine depth or beauty. "
        "Do not give a high score to a complete but ordinary, purely "
        "informational, or merely organizational passage.\n"
        "  - A clip can be complete but still score low if the opening is flat or "
        "the point is mundane.\n"
        "  - A clip with a striking opening but missing setup or landing must "
        "have low completeness and standalone=false.\n\n"
        "For each pick return:\n"
        "  - start_i, end_i: inclusive sentence-id range\n"
        "  - score: number from 0-100\n"
        "  - standalone: boolean\n"
        "  - completeness: number from 0-100\n"
        "  - reasons: 1-3 short strings explaining why this clip works\n"
        "  - hook_title: the faithful 3-8 word on-screen title\n"
        "  - core_point: one-sentence statement of the complete teaching\n\n"
        "Return only valid JSON in this exact shape: "
        "{\"clips\": [{\"start_i\": int, \"end_i\": int, \"score\": number, "
        "\"standalone\": bool, \"completeness\": number, "
        "\"reasons\": [\"...\"], \"hook_title\": \"...\", "
        "\"core_point\": \"...\"}]}\n"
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
                    "hook_title": {"type": "string"},
                    "core_point": {"type": "string"},
                },
                "required": [
                    "start_i",
                    "end_i",
                    "score",
                    "standalone",
                    "completeness",
                    "reasons",
                    "hook_title",
                    "core_point",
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
        hook_title=" ".join(str(raw.get("hook_title") or "").split())[:80],
        core_point=" ".join(str(raw.get("core_point") or "").split())[:240],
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
    max_clips: int | None = None,
) -> list[tuple[Segment, ClipScore]]:
    """Ask the configured LLM to find strong standalone clips in the transcript.

    `max_clips` controls how many picks we request:
        • None  → "auto": ask for up to `_DEFAULT_TARGET_PICKS` and let the
          model return as many genuinely strong clips as the talk holds.
        • int   → ask for exactly that many of the best (clamped to
          `_MAX_TARGET_PICKS`).
    The caller still applies the standalone gate and the final top-N cut.

    Returns a list of (segment, score) pairs. Returns an empty list when:
        • no LLM is configured (heuristic provider, or missing key),
        • the transcript is empty or too long for a single-shot pass,
        • the API call or JSON parsing fails.

    Callers should fall back to the mechanical pipeline on an empty result.
    """
    if not transcript:
        return []

    exact_count = max_clips is not None
    target_picks = (
        min(max_clips, _MAX_TARGET_PICKS) if exact_count else _DEFAULT_TARGET_PICKS
    )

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

    system_prompt = _system_prompt(
        target_range, target_picks, exact_count=exact_count
    )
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
