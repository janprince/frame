import { useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
import { Sparkle, FileVideo, CircleNotch } from "@phosphor-icons/react";
import { Dropzone } from "@/components/Dropzone";
import { OutputConfigPanel } from "@/components/OutputConfigPanel";
import { Button } from "@/components/ui/button";
import { createJob, DEFAULT_CONFIG, type OutputConfig } from "@/lib/api";

interface Props {
  onJobStarted: (jobId: string, path: string) => void;
}

export function UploadPage({ onJobStarted }: Props) {
  const [path, setPath] = useState<string | null>(null);
  const [config, setConfig] = useState<OutputConfig>(DEFAULT_CONFIG);
  const [starting, setStarting] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function start() {
    if (!path) return;
    setStarting(true);
    setErr(null);
    try {
      const job = await createJob(path, config);
      onJobStarted(job.id, path);
    } catch (e) {
      setErr(String(e));
    } finally {
      setStarting(false);
    }
  }

  const previewSrc = path ? convertFileSrc(path) : null;

  // Two layouts: hero + dropzone when empty, preview + config when picked.
  // Keeping them in one file lets the centred layout breathe up top and
  // tightens down once there's content to show.
  if (!path) {
    return (
      <div className="mx-auto flex max-w-2xl flex-col items-center gap-8 px-6 pb-16 pt-20">
        <div className="space-y-2 text-center">
          <h1 className="text-[32px] font-semibold tracking-tight text-text">
            What do you want to clip today?
          </h1>
          <p className="text-sm text-text-muted">
            Drop a long-form video and the best moments will be surfaced as
            short, captioned clips.
          </p>
        </div>
        <div className="w-full">
          <Dropzone onFile={setPath} />
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-6 pb-16 pt-10">
      <div className="aspect-video overflow-hidden rounded-lg border border-border bg-black">
        {previewSrc && (
          <video
            src={previewSrc}
            controls
            className="h-full w-full object-contain"
          />
        )}
      </div>

      <OutputConfigPanel value={config} onChange={setConfig} disabled={starting} />

      <div className="flex items-center justify-between text-sm">
        <span className="truncate text-text-subtle" title={path}>
          {path.split("/").pop()}
        </span>
        <div className="flex gap-2">
          <Button
            variant="secondary"
            onClick={() => setPath(null)}
            disabled={starting}
          >
            <FileVideo className="h-3.5 w-3.5" />
            Change file
          </Button>
          <Button onClick={start} disabled={starting}>
            {starting ? (
              <>
                <CircleNotch className="h-3.5 w-3.5 animate-spin" weight="bold" />
                Starting…
              </>
            ) : (
              <>
                <Sparkle className="h-3.5 w-3.5" weight="fill" />
                Generate clips
              </>
            )}
          </Button>
        </div>
      </div>

      {err && (
        <div className="rounded-md border border-error/40 bg-error/10 p-3 text-sm text-error">
          {err}
        </div>
      )}
    </div>
  );
}
