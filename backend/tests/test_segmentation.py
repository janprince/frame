from clipforge.models import TranscriptSegment, Word
from clipforge.services.segmentation import build_segments


def _mk(start: float, end: float, text: str) -> TranscriptSegment:
    return TranscriptSegment(
        start=start,
        end=end,
        text=text,
        words=[Word(start=start, end=end, text=text)],
    )


def test_splits_on_sentence_after_min_duration():
    # 0..16s across three whisper segments, then another sentence starts.
    transcript = [
        _mk(0.0, 5.0, "Let me tell you about money."),
        _mk(5.0, 10.0, "I lost everything in a week"),
        _mk(10.0, 16.0, "and then I won it all back."),
        _mk(16.2, 22.0, "Now about relationships, things got weird."),
    ]
    segs = build_segments(transcript)
    assert len(segs) >= 1
    # First segment should end at 16.0 (sentence boundary past MIN_DURATION).
    assert segs[0].end == 16.0
    assert "won it all back" in segs[0].text


def test_splits_on_silence_gap():
    transcript = [
        _mk(0.0, 8.0, "something something words"),
        _mk(8.0, 16.0, "more words without punctuation"),
        _mk(17.0, 25.0, "after a long pause we resume"),  # 1.0s gap
    ]
    segs = build_segments(transcript)
    assert len(segs) >= 2
    assert segs[0].end == 16.0


def test_caps_at_max_duration():
    # Long monologue with no punctuation.
    transcript = [
        _mk(i * 5.0, i * 5.0 + 5.0, f"chunk {i} words and words")
        for i in range(20)
    ]
    segs = build_segments(transcript)
    for s in segs:
        assert s.duration <= 60.0 + 0.01


def test_fixed_15s_target_narrows_bounds():
    transcript = [
        _mk(i * 3.0, i * 3.0 + 3.0, f"words {i} here") for i in range(20)
    ]
    segs = build_segments(transcript, target_seconds=15)
    for s in segs[:-1]:  # last may be short leftover
        assert 12.0 <= s.duration <= 18.0 + 0.01


def test_fixed_60s_target_allows_long_segments():
    transcript = [
        _mk(i * 5.0, i * 5.0 + 5.0, f"no punctuation here words {i}")
        for i in range(30)
    ]
    segs = build_segments(transcript, target_seconds=60)
    for s in segs[:-1]:
        assert 48.0 <= s.duration <= 70.0 + 0.01
