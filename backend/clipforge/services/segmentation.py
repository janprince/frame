"""Group Whisper segments into candidate clips + snap them to complete thoughts.

Two stages live here:

1. `build_segments` — aggregate raw Whisper segments into 15–60s candidates,
   preferring sentence boundaries and long silences as split points.

2. `snap_to_sentence_boundaries` — adjust a candidate clip's start/end so it
   begins at a sentence start and ends at a sentence end, optionally padding
   a small context buffer around each edge. This is what makes clips
   "standalone" — no mid-sentence cuts, no dangling thoughts.

When `target_seconds` is None we use the auto MIN/MAX pool (15–60s). When a
fixed length is requested, we tighten the bounds around that target so the
scored pool matches what will actually be rendered — renders then trim to
exactly `target_seconds`.
"""
from __future__ import annotations

import re
import uuid

from clipforge.models import Segment, TranscriptSegment, Word

AUTO_MIN_DURATION = 15.0
AUTO_MAX_DURATION = 60.0
MIN_SILENCE_GAP = 0.5
SENTENCE_END = re.compile(r"[.!?]['\")\]]?\s*$")


def _bounds(target_range: tuple[int, int] | None) -> tuple[float, float]:
    """Resolve a user-selected range into concrete (min, max) seconds.

    `None` → wide 'auto' band. Otherwise the range is passed through
    verbatim — the snap-to-sentence-boundaries pass trims anything that
    extends past the max.
    """
    if target_range is None:
        return AUTO_MIN_DURATION, AUTO_MAX_DURATION
    lo, hi = target_range
    return float(lo), float(hi)


def _is_sentence_end(text: str) -> bool:
    return bool(SENTENCE_END.search(text.strip()))


def _word_is_sentence_end(word: Word) -> bool:
    return _is_sentence_end(word.text)


def build_segments(
    transcript: list[TranscriptSegment],
    *,
    target_range: tuple[int, int] | None = None,
) -> list[Segment]:
    out: list[Segment] = []
    if not transcript:
        return out

    min_dur, max_dur = _bounds(target_range)

    buf_start = transcript[0].start
    buf_text_parts: list[str] = []
    buf_words: list[Word] = []
    prev_end = transcript[0].start

    def flush(end: float) -> None:
        if not buf_text_parts:
            return
        if end - buf_start < 1.0:  # drop unusably short
            return
        out.append(
            Segment(
                id=uuid.uuid4().hex[:10],
                start=buf_start,
                end=end,
                text=" ".join(buf_text_parts).strip(),
                words=list(buf_words),
            )
        )

    for seg in transcript:
        gap = seg.start - prev_end
        running = prev_end - buf_start

        # Force a break on long silence after we already have enough content.
        if buf_text_parts and running >= min_dur and gap >= MIN_SILENCE_GAP:
            flush(prev_end)
            buf_start = seg.start
            buf_text_parts = []
            buf_words = []

        buf_text_parts.append(seg.text.strip())
        buf_words.extend(seg.words)
        prev_end = seg.end

        running = seg.end - buf_start

        # Close on sentence boundary once we have enough duration.
        if running >= min_dur and _is_sentence_end(seg.text):
            flush(seg.end)
            buf_start = seg.end
            buf_text_parts = []
            buf_words = []
            continue

        # Hard cap: split even mid-sentence.
        if running >= max_dur:
            flush(seg.end)
            buf_start = seg.end
            buf_text_parts = []
            buf_words = []

    flush(prev_end)
    return out


# ---------------------------------------------------------------------------
# Boundary snapping + context expansion
# ---------------------------------------------------------------------------

def flatten_words(transcript: list[TranscriptSegment]) -> list[Word]:
    """Flatten the per-segment word lists into a single time-ordered list.

    Whisper already emits segments in order, but sort defensively in case a
    custom transcript source violates that.
    """
    out: list[Word] = []
    for seg in transcript:
        out.extend(seg.words)
    out.sort(key=lambda w: w.start)
    return out


def segment_from_range(
    segment_id: str,
    transcript: list[TranscriptSegment],
    *,
    start: float,
    end: float,
    fallback_text: str = "",
) -> Segment:
    """Build an exact manual cut from the retained full transcript.

    The boundaries stay exactly where the editor put them; unlike automatic
    selection, this path deliberately does not snap or apply padding. Words
    that overlap either edge are retained so extending a cut immediately
    gains the matching captions.
    """
    words = [
        word
        for word in flatten_words(transcript)
        if word.end > start and word.start < end
    ]
    text = " ".join(word.text.strip() for word in words).strip()
    if not text:
        text = " ".join(
            seg.text.strip()
            for seg in transcript
            if seg.end > start and seg.start < end
        ).strip()
    return Segment(
        id=segment_id,
        start=start,
        end=end,
        text=text or fallback_text,
        words=words,
    )


def _find_sentence_start_index(
    all_words: list[Word], target_time: float, min_time: float
) -> int:
    """Index of the first word of the sentence containing/just after `target_time`.

    Walk *backwards* from the word nearest `target_time` until we hit either
    the word immediately following a sentence terminator, or `min_time`
    (caller-supplied floor that prevents unbounded expansion).
    """
    if not all_words:
        return 0
    # i = first word whose start >= target_time (or last word otherwise).
    i = 0
    while i < len(all_words) and all_words[i].start < target_time:
        i += 1
    # Back off one so we're on the word currently being spoken at target_time
    # (rather than the next one).
    i = max(0, min(i, len(all_words) - 1))
    # Walk back until we find a word whose predecessor ended a sentence.
    while i > 0 and all_words[i].start >= min_time:
        prev = all_words[i - 1]
        if _word_is_sentence_end(prev):
            return i
        i -= 1
    return i


def _find_sentence_end_index(
    all_words: list[Word], target_time: float, max_time: float
) -> int:
    """Index of the word that ends the sentence at/after `target_time`.

    Walks forward until we hit a sentence-terminating word or `max_time`.
    """
    if not all_words:
        return -1
    # i = first word whose end >= target_time.
    i = 0
    while i < len(all_words) and all_words[i].end < target_time:
        i += 1
    i = max(0, min(i, len(all_words) - 1))
    while i < len(all_words) - 1 and all_words[i].end <= max_time:
        if _word_is_sentence_end(all_words[i]):
            return i
        i += 1
    return i


def snap_to_sentence_boundaries(
    segment: Segment,
    all_words: list[Word],
    *,
    pad_before: float = 1.5,
    pad_after: float = 1.5,
    max_expand: float = 6.0,
    max_duration: float | None = None,
) -> Segment:
    """Return a copy of `segment` whose edges land on sentence boundaries.

    Guarantees (best-effort, bounded by `max_expand` per edge):
        * clip starts at the first word of a sentence — never mid-clause
        * clip ends on a word that carries `.`, `!`, or `?`
        * a small buffer (`pad_before` / `pad_after` seconds) is added on each
          side for breathing room, but is clamped by the next/previous
          sentence edge so the buffer never pulls in another thought.

    `max_duration` caps the total clip length after snapping (useful when the
    user has picked a fixed target length).
    """
    if not all_words:
        return segment

    start_floor = max(0.0, segment.start - max_expand)
    end_ceiling = segment.end + max_expand

    start_idx = _find_sentence_start_index(all_words, segment.start, start_floor)
    end_idx = _find_sentence_end_index(all_words, segment.end, end_ceiling)
    if end_idx < start_idx:
        end_idx = start_idx

    new_start = all_words[start_idx].start
    new_end = all_words[end_idx].end

    # Add breathing-room padding, bounded so we don't leak into adjacent
    # sentences. `pad_before` shrinks if there's a terminator-word right
    # before `start_idx` whose end sits within the pad window.
    if pad_before > 0 and start_idx > 0:
        prev = all_words[start_idx - 1]
        # Cap the pre-roll so it doesn't cross the previous sentence's end.
        safe_pre = max(0.0, new_start - prev.end)
        new_start -= min(pad_before, safe_pre)
    else:
        new_start = max(0.0, new_start - pad_before)

    if pad_after > 0 and end_idx < len(all_words) - 1:
        nxt = all_words[end_idx + 1]
        safe_post = max(0.0, nxt.start - new_end)
        new_end += min(pad_after, safe_post)
    else:
        new_end += pad_after

    # Enforce optional max duration by trimming the tail (prefer keeping the
    # sentence start intact — a truncated tail is a smaller sin than starting
    # mid-sentence).
    if max_duration is not None and (new_end - new_start) > max_duration:
        new_end = new_start + max_duration

    # Collect every word in the expanded window — not just the ones originally
    # in `segment.words` — so captions cover the new pre/post context.
    words_in_range = [w for w in all_words if w.start >= new_start and w.end <= new_end]
    if not words_in_range:
        words_in_range = segment.words

    text = " ".join(w.text.strip() for w in words_in_range).strip()

    return Segment(
        id=segment.id,
        start=new_start,
        end=new_end,
        text=text or segment.text,
        words=words_in_range,
    )


def snap_all(
    segments: list[Segment],
    transcript: list[TranscriptSegment],
    *,
    pad_before: float = 1.5,
    pad_after: float = 1.5,
    max_duration: float | None = None,
) -> list[Segment]:
    """Snap every segment to sentence boundaries using the full transcript."""
    words = flatten_words(transcript)
    return [
        snap_to_sentence_boundaries(
            s,
            words,
            pad_before=pad_before,
            pad_after=pad_after,
            max_duration=max_duration,
        )
        for s in segments
    ]
