import { useEffect, useState } from "react";
import { DEFAULT_CONFIG, getJob, type Clip, type Job, type JobState } from "@/lib/api";
import { Progress } from "@/components/ui/progress";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ClipCard } from "@/components/ClipCard";
import { ClipDetail } from "@/components/ClipDetail";

const STATE_LABEL: Record<JobState, string> = {
  queued: "Queued",
  extracting_audio: "Extracting audio",
  transcribing: "Transcribing",
  segmenting: "Finding candidate moments",
  scoring: "Ranking virality",
  rendering: "Rendering vertical clips",
  done: "Done",
  error: "Error",
};

const ORDER: JobState[] = [
  "extracting_audio",
  "transcribing",
  "segmenting",
  "scoring",
  "rendering",
  "done",
];

interface Props {
  jobId: string;
  onNew: () => void;
}

export function ProcessingPage({ jobId, onNew }: Props) {
  const [job, setJob] = useState<Job | null>(null);
  const [detailIdx, setDetailIdx] = useState<number | null>(null);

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

  function handleClipUpdated(idx: number, updated: Clip) {
    setJob((prev) => {
      if (!prev) return prev;
      const clips = prev.clips.slice();
      clips[idx] = updated;
      return { ...prev, clips };
    });
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-8">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">
            {job?.state === "done"
              ? "Your clips are ready"
              : job?.state === "error"
                ? "Something went wrong"
                : "Processing…"}
          </h1>
          <p className="text-sm text-white/60">Job {jobId}</p>
        </div>
        <Button variant="outline" onClick={onNew}>
          New clip
        </Button>
      </header>

      <Card className="p-5 space-y-4">
        <Progress value={job?.progress ?? 0} />
        <ol className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-3">
          {ORDER.slice(0, -1).map((s, i) => (
            <li
              key={s}
              className={
                i < currentIdx
                  ? "text-white/80"
                  : i === currentIdx
                    ? "text-accent font-medium"
                    : "text-white/30"
              }
            >
              {i < currentIdx ? "✓ " : i === currentIdx ? "• " : "  "}
              {STATE_LABEL[s]}
            </li>
          ))}
        </ol>

        {job && job.events.length > 0 && (
          <p className="text-xs text-white/50">
            {job.events[job.events.length - 1].message}
          </p>
        )}

        {job?.error && (
          <div className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-200 whitespace-pre-wrap font-mono">
            {job.error}
          </div>
        )}
      </Card>

      {job && job.clips.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Top clips</h2>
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
