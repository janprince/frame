from unittest.mock import AsyncMock, patch

import pytest

from clipforge.models import LLMProvider, TranscriptSegment, Word
from clipforge.services import selection
from clipforge.services.selection import (
    MAX_SENTENCES_FOR_LLM,
    _build_sentences,
    _build_user_payload,
    _pick_to_pair,
    _system_prompt,
    _Sentence,
    find_clips,
    flatten_words,
)
from clipforge.settings import Settings


def _settings(**overrides) -> Settings:
    s = Settings()
    for k, v in overrides.items():
        setattr(s, k, v)
    return s


def _mk_transcript(words: list[Word]) -> list[TranscriptSegment]:
    return [
        TranscriptSegment(
            start=words[0].start,
            end=words[-1].end,
            text=" ".join(w.text for w in words),
            words=words,
        )
    ]


def test_build_sentences_splits_on_terminators():
    words = [
        Word(start=0.0, end=0.3, text="Hello"),
        Word(start=0.3, end=0.6, text="there."),
        Word(start=0.6, end=0.9, text="How"),
        Word(start=0.9, end=1.2, text="are"),
        Word(start=1.2, end=1.5, text="you?"),
        Word(start=1.5, end=1.8, text="Good"),  # trailing fragment — no terminator
    ]
    sentences = _build_sentences(_mk_transcript(words))
    # Two full sentences + 1 trailing fragment.
    assert len(sentences) == 3
    assert [s.i for s in sentences] == [0, 1, 2]
    assert sentences[0].text == "Hello there."
    assert sentences[1].text == "How are you?"
    assert sentences[2].text == "Good"
    # Per-sentence bounds match first/last word.
    assert sentences[0].start == 0.0 and sentences[0].end == 0.6
    assert sentences[1].start == 0.6 and sentences[1].end == 1.5


def test_user_payload_includes_timestamp_and_truncates_text():
    long_text = "word " * 100
    sentences = [
        _Sentence(i=0, start=0.0, end=2.0, text=long_text, words=[]),
        _Sentence(i=1, start=62.5, end=63.0, text="short.", words=[]),
    ]
    payload = _build_user_payload(sentences)
    assert payload["sentences"][0]["i"] == 0
    assert payload["sentences"][0]["t"] == "0:00"
    assert payload["sentences"][1]["t"] == "1:02"
    # Long sentence is truncated with an ellipsis.
    assert payload["sentences"][0]["text"].endswith("…")
    assert len(payload["sentences"][0]["text"]) <= 240


def test_system_prompt_auto_length_prioritizes_completeness():
    prompt = _system_prompt(None, 10, exact_count=False)
    assert "Completeness matters far more than hitting an exact duration." in prompt
    assert "spiritual master and mystic" in prompt
    assert "standalone" in prompt
    assert "lands" in prompt


def test_system_prompt_target_range_prefers_complete_thought():
    prompt = _system_prompt((30, 60), 10, exact_count=False)
    assert "Prefer clips between 30 and 60 seconds." in prompt
    assert "slightly longer complete teaching" in prompt
    assert "half-finished" in prompt


def test_system_prompt_auto_count_asks_for_as_many_strong_clips():
    prompt = _system_prompt(None, 10, exact_count=False)
    assert "as many genuinely strong, standalone clips" in prompt
    assert "up to 10" in prompt


def test_system_prompt_exact_count_requests_a_fixed_number():
    prompt = _system_prompt(None, 5, exact_count=True)
    assert "Return exactly 5 clips" in prompt


def test_system_prompt_favors_spiritual_themes():
    prompt = _system_prompt(None, 10, exact_count=False)
    assert "self-realization" in prompt
    assert "ego" in prompt
    assert "suffering" in prompt
    assert "Jan Cosmic Foundation" in prompt
    assert "direct experience" in prompt
    assert "Cold-viewer test" in prompt
    assert "hook_title" in prompt
    # No leftover TikTok/viral framing from the generic prompt.
    assert "viral" not in prompt
    assert "TikTok" not in prompt


def test_pick_to_pair_rehydrates_range():
    words = [
        Word(start=0.0, end=0.3, text="Hello"),
        Word(start=0.3, end=0.6, text="there."),
        Word(start=0.6, end=0.9, text="How"),
        Word(start=0.9, end=1.2, text="are"),
        Word(start=1.2, end=1.5, text="you?"),
    ]
    sentences = _build_sentences(_mk_transcript(words))
    all_words = flatten_words(_mk_transcript(words))
    pair = _pick_to_pair(
        {
            "start_i": 0,
            "end_i": 1,
            "score": 80,
            "standalone": True,
            "completeness": 75,
            "reasons": ["r1", "r2"],
            "hook_title": "Return to the True Self",
            "core_point": "Freedom begins when identity is seen clearly.",
        },
        sentences,
        all_words,
    )
    assert pair is not None
    seg, sc = pair
    assert seg.start == 0.0
    assert seg.end == 1.5
    assert [w.text for w in seg.words] == ["Hello", "there.", "How", "are", "you?"]
    assert sc.score == 80
    assert sc.standalone is True
    assert sc.completeness == 75
    assert sc.reasons == ["r1", "r2"]
    assert sc.hook_title == "Return to the True Self"
    assert sc.core_point == "Freedom begins when identity is seen clearly."


def test_pick_to_pair_clamps_out_of_range_indices():
    words = [Word(start=0.0, end=0.8, text="One."), Word(start=0.8, end=1.6, text="Two.")]
    sentences = _build_sentences(_mk_transcript(words))
    pair = _pick_to_pair(
        {"start_i": -5, "end_i": 999, "score": 50},
        sentences,
        flatten_words(_mk_transcript(words)),
    )
    assert pair is not None
    seg, _ = pair
    assert seg.start == 0.0
    assert seg.end == 1.6


def test_pick_to_pair_drops_degenerate_range():
    # Start and end on the same zero-length word → pair is dropped.
    words = [
        Word(start=5.0, end=5.0, text="Huh."),
        Word(start=5.5, end=5.8, text="Next."),
    ]
    sentences = _build_sentences(_mk_transcript(words))
    assert (
        _pick_to_pair(
            {"start_i": 0, "end_i": 0, "score": 50},
            sentences,
            flatten_words(_mk_transcript(words)),
        )
        is None
    )


async def test_find_clips_returns_empty_on_heuristic_provider():
    words = [Word(start=0.0, end=0.5, text="Hello."), Word(start=0.5, end=1.0, text="World.")]
    out = await find_clips(
        _mk_transcript(words), _settings(llm_provider=LLMProvider.heuristic)
    )
    assert out == []


async def test_find_clips_returns_empty_without_api_key():
    words = [Word(start=0.0, end=0.5, text="Hello."), Word(start=0.5, end=1.0, text="World.")]
    out = await find_clips(
        _mk_transcript(words),
        _settings(llm_provider=LLMProvider.openai, openai_api_key=None),
    )
    assert out == []


async def test_find_clips_returns_empty_for_huge_transcripts():
    # Synthetic transcript with more sentences than the single-shot ceiling.
    words = []
    for i in range(MAX_SENTENCES_FOR_LLM + 5):
        words.append(Word(start=i * 1.0, end=i * 1.0 + 0.5, text=f"Sentence{i}."))
    out = await find_clips(
        _mk_transcript(words),
        _settings(llm_provider=LLMProvider.openai, openai_api_key="sk-test"),
    )
    assert out == []


async def test_find_clips_parses_openai_response():
    words = [
        Word(start=0.0, end=0.3, text="Hello"),
        Word(start=0.3, end=0.6, text="there."),
        Word(start=0.6, end=0.9, text="I"),
        Word(start=0.9, end=1.2, text="won."),
        Word(start=1.2, end=1.5, text="Really."),
    ]
    fake_response = {
        "clips": [
            {
                "start_i": 0,
                "end_i": 1,
                "score": 72,
                "standalone": True,
                "completeness": 80,
                "reasons": ["hook"],
            }
        ]
    }
    with patch.object(
        selection, "_call_openai", new=AsyncMock(return_value=fake_response)
    ):
        out = await find_clips(
            _mk_transcript(words),
            _settings(llm_provider=LLMProvider.openai, openai_api_key="sk-test"),
        )
    assert len(out) == 1
    seg, sc = out[0]
    assert seg.start == 0.0
    assert seg.end == 1.2
    assert sc.score == 72
    assert sc.standalone is True


async def test_find_clips_dedupes_repeated_ranges():
    words = [
        Word(start=0.0, end=0.8, text="A."),
        Word(start=0.8, end=1.6, text="B."),
        Word(start=1.6, end=2.4, text="C."),
    ]
    fake_response = {
        "clips": [
            {"start_i": 0, "end_i": 1, "score": 60, "standalone": True, "completeness": 60, "reasons": []},
            {"start_i": 0, "end_i": 1, "score": 99, "standalone": True, "completeness": 99, "reasons": []},
            {"start_i": 1, "end_i": 2, "score": 70, "standalone": True, "completeness": 70, "reasons": []},
        ]
    }
    with patch.object(
        selection, "_call_openai", new=AsyncMock(return_value=fake_response)
    ):
        out = await find_clips(
            _mk_transcript(words),
            _settings(llm_provider=LLMProvider.openai, openai_api_key="sk-test"),
        )
    assert len(out) == 2  # duplicate dropped
    assert {(p[1].score) for p in out} == {60, 70}


async def test_find_clips_returns_empty_on_api_failure():
    words = [Word(start=0.0, end=0.3, text="Hello."), Word(start=0.3, end=0.6, text="World.")]
    with patch.object(
        selection, "_call_openai", new=AsyncMock(side_effect=RuntimeError("boom"))
    ):
        out = await find_clips(
            _mk_transcript(words),
            _settings(llm_provider=LLMProvider.openai, openai_api_key="sk-test"),
        )
    assert out == []
