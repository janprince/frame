import { useEffect, useMemo, useState } from "react";
import { Plus, Export, ListBullets } from "@phosphor-icons/react";
import { save } from "@tauri-apps/plugin-dialog";
import {
  DEFAULT_CONFIG,
  exportEdlUrl,
  exportFcpxmlUrl,
  exportMarkersCsvUrl,
  getJob,
  type Clip,
  type Job,
  type JobState,
} from "@/lib/api";
import { Button } from "@/components/ui/button";
import { ClipCard } from "@/components/ClipCard";
import { ClipDetail } from "@/components/ClipDetail";
import { cn } from "@/lib/utils";

const STATE_LABEL: Record<JobState, string> = {
  queued: "Queued",
  extracting_audio: "Audio",
  transcribing: "Transcribe",
  segmenting: "Find moments",
  scoring: "Rank",
  rendering: "Render",
  done: "Done",
  error: "Error",
};

const ORDER: JobState[] = [
  "extracting_audio",
  "transcribing",
  "segmenting",
  "scoring",
  "rendering",
];

interface Props {
  jobId: string;
  onNew: () => void;
}

export function ProcessingPage({ jobId, onNew }: Props) {
  const [job, setJob] = useState<Job | null>(null);
  const [detailIdx, setDetailIdx] = useState<number | null>(null);

  // Elapsed time counter — driven by the first event so it persists across
  // re-renders rather than restarting on remount.
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const i = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(i);
  }, []);
  const startedAt = job?.events[0]?.ts;
  const elapsed = useMemo(() => {
    if (!startedAt) return "0:00";
    const s = Math.max(0, Math.floor(now / 1000 - startedAt));
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `${m}:${rem.toString().padStart(2, "0")}`;
  }, [startedAt, now]);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    async function tick() {
      try {
        const j = await getJob(jobId);
        if (cancelled) return;
        setJob(j);
        if (j.state !== "done" && j.state !== "error") {
          timer = window.setTimeout(tick, 1000);
        }
      } catch {
        if (!cancelled) timer = window.setTimeout(tick, 2000);
      }
    }
    tick();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [jobId]);

  const currentIdx = job ? ORDER.indexOf(job.state) : -1;
  const isDone = job?.state === "done";
  const isError = job?.state === "error";
  const hasClips = !!job && job.clips.length > 0;

  const [exportErr, setExportErr] = useState<string | null>(null);

  // Stem of the source filename, used as the default export name.
  const sourceStem = useMemo(() => {
    const name = job?.source_path.split("/").pop() ?? "clipforge";
    return name.replace(/\.[^.]+$/, "") || "clipforge";
  }, [job?.source_path]);

  async function downloadExport(
    urlPromise: Promise<string>,
    defaultName: string,
    ext: string,
    filterName: string,
  ) {
    setExportErr(null);
    try {
      const target = await save({
        defaultPath: defaultName,
        filters: [{ name: filterName, extensions: [ext] }],
      });
      if (!target) return;
      const res = await fetch(await urlPromise);
      if (!res.ok) {
        setExportErr(`Export failed (${res.status}).`);
        return;
      }
      const buf = new Uint8Array(await res.arrayBuffer());
      const { writeFile } = await import("@tauri-apps/plugin-fs");
      await writeFile(target, buf);
    } catch (e) {
      setExportErr(String(e));
    }
  }

  function handleClipUpdated(idx: number, updated: Clip) {
    setJob((prev) => {
      if (!prev) return prev;
      const clips = prev.clips.slice();
      clips[idx] = updated;
      return { ...prev, clips };
    });
  }

  return (
    <div className="mx-auto max-w-5xl px-8 pb-16 pt-10">
      <header className="mb-8 flex items-start justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight text-text">
            {isDone
              ? "Your clips are ready"
              : isError
                ? "Something went wrong"
                : "Analysing your video"}
          </h1>
          <p className="text-[13px] text-text-subtle">Job {jobId}</p>
        </div>
        <div className="flex items-center gap-2">
          {hasClips && (
            <>
              <Button
                variant="ghost"
                size="sm"
                title="Export FCPXML — recommended: imports into DaVinci Resolve as a timeline and relinks your source automatically"
                onClick={() =>
                  downloadExport(
                    exportFcpxmlUrl(jobId),
                    `${sourceStem}.fcpxml`,
                    "fcpxml",
                    "FCPXML",
                  )
                }
              >
                <Export className="h-3.5 w-3.5" />
                FCPXML
              </Button>
              <Button
                variant="ghost"
                size="sm"
                title="Export a DaVinci Resolve EDL — relinks by timecode (use FCPXML if clips come in offline)"
                onClick={() =>
                  downloadExport(
                    exportEdlUrl(jobId),
                    `${sourceStem}.edl`,
                    "edl",
                    "EDL",
                  )
                }
              >
                <Export className="h-3.5 w-3.5" />
                EDL
              </Button>
              <Button
                variant="ghost"
                size="sm"
                title="Export clip markers (CSV) for your source timeline"
                onClick={() =>
                  downloadExport(
                    exportMarkersCsvUrl(jobId),
                    `${sourceStem}-markers.csv`,
                    "csv",
                    "CSV",
                  )
                }
              >
                <ListBullets className="h-3.5 w-3.5" />
                Markers
              </Button>
            </>
          )}
          <Button variant="secondary" onClick={onNew}>
            <Plus className="h-3.5 w-3.5" weight="bold" />
            New clip
          </Button>
        </div>
      </header>

      {exportErr && (
        <div className="mb-6 rounded-md border border-error/40 bg-error/10 p-3 text-xs text-error">
          {exportErr}
        </div>
      )}

      <section className="mb-10 rounded-lg border border-border bg-panel p-6">
        <Stepper currentIdx={isDone ? ORDER.length : currentIdx} hasError={isError} />

        <div className="mt-5 flex items-center justify-between text-[13px]">
          <span className="font-mono text-text-muted tabular-nums">
            {elapsed}
          </span>
          <span className="truncate text-text-subtle">
            {job?.events[job.events.length - 1]?.message}
          </span>
        </div>

        {isError && job?.error && (
          <div className="mt-5 rounded-md border border-error/40 bg-error/10 p-3 font-mono text-sm whitespace-pre-wrap text-error">
            {job.error}
          </div>
        )}
      </section>

      {job && job.clips.length > 0 && (
        <section className="space-y-4">
          <h2 className="text-base font-semibold tracking-tight text-text">
            Top clips
          </h2>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-4">
            {job.clips.map((clip, idx) => (
              <ClipCard
                key={clip.id}
                jobId={jobId}
                idx={idx}
                clip={clip}
                aspect={job.config?.aspect_ratio}
                onOpen={() => setDetailIdx(idx)}
              />
            ))}
          </div>
        </section>
      )}

      {!isDone && !isError && job && job.clips.length === 0 && (
        <ShimmerPlaceholder />
      )}

      {job && detailIdx !== null && job.clips[detailIdx] && (
        <ClipDetail
          jobId={jobId}
          idx={detailIdx}
          clip={job.clips[detailIdx]}
          aspect={job.config?.aspect_ratio ?? "9:16"}
          fallbackConfig={job.config ?? DEFAULT_CONFIG}
          open={detailIdx !== null}
          onOpenChange={(o) => !o && setDetailIdx(null)}
          onClipUpdated={(c) => handleClipUpdated(detailIdx, c)}
        />
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Horizontal dot stepper. Replaces the old numbered-list + percent bar.
// Each dot is a labeled step, connected by a thin 1px rail. The current step
// fills with accent and gets a soft halo. Past steps fill with plain text.
// ---------------------------------------------------------------------------

function Stepper({ currentIdx, hasError }: { currentIdx: number; hasError: boolean }) {
  return (
    <ol className="flex items-start">
      {ORDER.map((s, i) => {
        const past = i < currentIdx;
        const active = i === currentIdx && !hasError;
        const future = i > currentIdx;
        return (
          <li key={s} className={cn("flex flex-1 flex-col items-center gap-2", i === 0 && "items-start", i === ORDER.length - 1 && "items-end")}>
            <div className="relative flex w-full items-center">
              {/* Left connector */}
              {i > 0 && (
                <div
                  className={cn(
                    "h-px flex-1",
                    past || active ? "bg-accent/60" : "bg-border",
                  )}
                />
              )}
              {i === 0 && <div className="flex-1" />}

              <Dot active={active} past={past} future={future} error={hasError && i === currentIdx} />

              {/* Right connector */}
              {i < ORDER.length - 1 && (
                <div
                  className={cn(
                    "h-px flex-1",
                    past ? "bg-accent/60" : "bg-border",
                  )}
                />
              )}
              {i === ORDER.length - 1 && <div className="flex-1" />}
            </div>
            <span
              className={cn(
                "text-[11px] font-medium uppercase tracking-wider",
                active
                  ? "text-text"
                  : past
                    ? "text-text-muted"
                    : "text-text-subtle",
              )}
            >
              {STATE_LABEL[s]}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function Dot({
  active,
  past,
  future,
  error,
}: {
  active: boolean;
  past: boolean;
  future: boolean;
  error: boolean;
}) {
  return (
    <div
      className={cn(
        "relative z-[1] h-2.5 w-2.5 shrink-0 rounded-full transition-colors",
        error && "bg-error",
        active && !error && "bg-accent animate-pulse-halo",
        past && "bg-accent",
        future && "border border-border-strong bg-bg",
      )}
    />
  );
}

// A thin pulsing line used while the clip list is empty. Subtler than a
// spinner and reuses the `shimmer-gradient` helper from index.css.
function ShimmerPlaceholder() {
  return (
    <div className="mx-auto max-w-md space-y-3 py-12 text-center">
      <p className="text-sm text-text-muted">
        Finding the best moments in your video…
      </p>
      <div className="shimmer-gradient mx-auto h-1 w-32 animate-shimmer rounded-full" />
    </div>
  );
}
