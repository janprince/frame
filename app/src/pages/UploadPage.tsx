import { useState } from "react";
import { convertFileSrc } from "@tauri-apps/api/core";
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

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-8">
      <header>
        <h1 className="text-2xl font-semibold">New Clip</h1>
        <p className="text-sm text-white/60">
          Drop a long-form video and ClipForge will surface the viral moments.
        </p>
      </header>

      {!path ? (
        <Dropzone onFile={setPath} />
      ) : (
        <div className="space-y-5">
          <div className="aspect-video overflow-hidden rounded-xl border border-border bg-black">
            {previewSrc && (
              <video
                src={previewSrc}
                controls
                className="h-full w-full object-contain"
              />
            )}
          </div>

          <OutputConfigPanel
            value={config}
            onChange={setConfig}
            disabled={starting}
          />

          <div className="flex items-center justify-between text-sm">
            <span className="truncate text-white/50" title={path}>
              {path.split("/").pop()}
            </span>
            <div className="flex gap-2">
              <Button
                variant="ghost"
                onClick={() => setPath(null)}
                disabled={starting}
              >
                Change file
              </Button>
              <Button onClick={start} disabled={starting}>
                {starting ? "Starting…" : "Generate clips"}
              </Button>
            </div>
          </div>

          {err && (
            <div className="rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-200">
              {err}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
