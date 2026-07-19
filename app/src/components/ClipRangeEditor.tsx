import { useMemo } from "react";
import {
  ArrowCounterClockwise,
  Minus,
  Play,
  Plus,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import type { TranscriptSegment, Word } from "@/lib/api";

const CONTEXT_SECONDS = 30;
const MIN_DURATION = 1;
const SENTENCE_END = /[.!?][\"')\]]?$/;

interface Props {
  start: number;
  end: number;
  savedStart: number;
  savedEnd: number;
  sourceDuration: number;
  transcript: TranscriptSegment[];
  saving: boolean;
  onChange: (start: number, end: number) => void;
  onPreview: () => void;
  onApply: () => void;
}

function roundTime(value: number) {
  return Math.round(value * 10) / 10;
}

function clock(value: number) {
  const safe = Math.max(0, value);
  const minutes = Math.floor(safe / 60);
  const seconds = safe - minutes * 60;
  return `${minutes}:${seconds.toFixed(1).padStart(4, "0")}`;
}

function flatten(transcript: TranscriptSegment[]) {
  return transcript
    .flatMap((segment) => segment.words)
    .slice()
    .sort((a, b) => a.start - b.start);
}

function sentenceBounds(words: Word[], start: number, end: number) {
  if (!words.length) return { start, end };

  let startIndex = words.findIndex((word) => word.end >= start);
  if (startIndex < 0) startIndex = words.length - 1;
  while (
    startIndex > 0 &&
    !SENTENCE_END.test(words[startIndex - 1].text.trim()) &&
    start - words[startIndex - 1].start <= 12
  ) {
    startIndex -= 1;
  }

  let endIndex = words.findIndex((word) => word.end >= end);
  if (endIndex < 0) endIndex = words.length - 1;
  while (
    endIndex < words.length - 1 &&
    !SENTENCE_END.test(words[endIndex].text.trim()) &&
    words[endIndex + 1].end - end <= 12
  ) {
    endIndex += 1;
  }

  return {
    start: words[startIndex].start,
    end: words[endIndex].end,
  };
}

export function ClipRangeEditor({
  start,
  end,
  savedStart,
  savedEnd,
  sourceDuration,
  transcript,
  saving,
  onChange,
  onPreview,
  onApply,
}: Props) {
  const words = useMemo(() => flatten(transcript), [transcript]);
  const knownDuration = Math.max(sourceDuration, savedEnd, end);
  const windowStart = Math.max(0, Math.min(savedStart, start) - CONTEXT_SECONDS);
  const windowEnd = Math.max(
    windowStart + MIN_DURATION,
    Math.min(knownDuration, Math.max(savedEnd, end) + CONTEXT_SECONDS),
  );
  const windowDuration = windowEnd - windowStart;
  const dirty =
    Math.abs(start - savedStart) > 0.04 || Math.abs(end - savedEnd) > 0.04;

  const visibleWords = useMemo(
    () => words.filter((word) => word.end > windowStart && word.start < windowEnd),
    [words, windowStart, windowEnd],
  );

  const pct = (value: number) =>
    Math.max(0, Math.min(100, ((value - windowStart) / windowDuration) * 100));

  function setStart(next: number) {
    onChange(roundTime(Math.max(windowStart, Math.min(next, end - MIN_DURATION))), end);
  }

  function setEnd(next: number) {
    onChange(start, roundTime(Math.min(windowEnd, Math.max(next, start + MIN_DURATION))));
  }

  function snapToSentence() {
    const snapped = sentenceBounds(words, start, end);
    onChange(
      roundTime(Math.max(windowStart, snapped.start)),
      roundTime(Math.min(windowEnd, snapped.end)),
    );
  }

  return (
    <div className="rounded-md border border-border bg-panel-elev p-4">
      <div className="mb-3 flex items-start justify-between gap-4">
        <div>
          <div className="text-[11px] font-medium uppercase tracking-wider text-text-subtle">
            Clip range
          </div>
          <p className="mt-1 text-[11px] leading-4 text-text-muted">
            Drag the handles or nudge either edge. The bars show speech timing.
          </p>
        </div>
        <span className="shrink-0 font-mono text-[11px] tabular-nums text-text-muted">
          {(end - start).toFixed(1)}s
        </span>
      </div>

      <div className="relative h-14 overflow-hidden rounded-md border border-border bg-bg">
        <div
          className="absolute inset-y-0 bg-white/[0.055]"
          style={{ left: `${pct(start)}%`, width: `${pct(end) - pct(start)}%` }}
        />
        {visibleWords.map((word, index) => {
          const left = pct(word.start);
          const width = Math.max(0.35, pct(word.end) - left);
          return (
            <span
              key={`${word.start}-${index}`}
              className="absolute bottom-2 h-5 rounded-[1px] bg-white/20"
              style={{ left: `${left}%`, width: `${width}%` }}
              title={word.text}
            />
          );
        })}
        <span
          className="absolute inset-y-0 w-px bg-white/20"
          style={{ left: `${pct(savedStart)}%` }}
        />
        <span
          className="absolute inset-y-0 w-px bg-white/20"
          style={{ left: `${pct(savedEnd)}%` }}
        />
        <input
          aria-label="Clip start"
          className="clip-range-input absolute inset-x-0 top-1/2 z-20 w-full -translate-y-1/2"
          type="range"
          min={windowStart}
          max={windowEnd}
          step="0.1"
          value={start}
          onChange={(event) => setStart(Number(event.target.value))}
          disabled={saving}
        />
        <input
          aria-label="Clip end"
          className="clip-range-input absolute inset-x-0 top-1/2 z-30 w-full -translate-y-1/2"
          type="range"
          min={windowStart}
          max={windowEnd}
          step="0.1"
          value={end}
          onChange={(event) => setEnd(Number(event.target.value))}
          disabled={saving}
        />
        <span className="absolute left-2 top-1.5 font-mono text-[9px] tabular-nums text-text-subtle">
          {clock(windowStart)}
        </span>
        <span className="absolute right-2 top-1.5 font-mono text-[9px] tabular-nums text-text-subtle">
          {clock(windowEnd)}
        </span>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-3">
        <BoundaryControl
          label="In"
          value={start}
          onBack={() => setStart(start - 1)}
          onForward={() => setStart(start + 1)}
          disabled={saving || start <= windowStart}
          forwardDisabled={saving || start >= end - MIN_DURATION}
        />
        <BoundaryControl
          label="Out"
          value={end}
          onBack={() => setEnd(end - 1)}
          onForward={() => setEnd(end + 1)}
          disabled={saving || end <= start + MIN_DURATION}
          forwardDisabled={saving || end >= windowEnd}
        />
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button size="sm" variant="secondary" onClick={onPreview} disabled={saving}>
          <Play className="h-3.5 w-3.5" weight="fill" />
          Preview range
        </Button>
        <Button size="sm" variant="ghost" onClick={snapToSentence} disabled={saving}>
          Snap to sentence
        </Button>
        <Button
          size="sm"
          variant="ghost"
          onClick={() => onChange(savedStart, savedEnd)}
          disabled={!dirty || saving}
        >
          <ArrowCounterClockwise className="h-3.5 w-3.5" />
          Reset
        </Button>
        <Button
          size="sm"
          className="ml-auto"
          onClick={onApply}
          disabled={!dirty || saving}
        >
          {saving ? "Rendering…" : "Apply range"}
        </Button>
      </div>
    </div>
  );
}

function BoundaryControl({
  label,
  value,
  onBack,
  onForward,
  disabled,
  forwardDisabled,
}: {
  label: string;
  value: number;
  onBack: () => void;
  onForward: () => void;
  disabled: boolean;
  forwardDisabled: boolean;
}) {
  return (
    <div className="flex items-center rounded-md border border-border bg-bg p-0.5">
      <span className="w-8 pl-2 text-[10px] font-medium uppercase tracking-wider text-text-subtle">
        {label}
      </span>
      <button
        type="button"
        aria-label={`Move ${label.toLowerCase()} back one second`}
        onClick={onBack}
        disabled={disabled}
        className="flex h-7 w-7 items-center justify-center rounded text-text-muted hover:bg-hover hover:text-text disabled:opacity-30"
      >
        <Minus className="h-3 w-3" />
      </button>
      <span className="min-w-14 flex-1 text-center font-mono text-[11px] tabular-nums text-text">
        {clock(value)}
      </span>
      <button
        type="button"
        aria-label={`Move ${label.toLowerCase()} forward one second`}
        onClick={onForward}
        disabled={forwardDisabled}
        className="flex h-7 w-7 items-center justify-center rounded text-text-muted hover:bg-hover hover:text-text disabled:opacity-30"
      >
        <Plus className="h-3 w-3" />
      </button>
    </div>
  );
}
