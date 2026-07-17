import { CheckCircle, Export, FileText, ListBullets } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  exportEdlUrl,
  exportFcpxmlUrl,
  exportMarkersCsvUrl,
} from "@/lib/api";

interface DownloadArgs {
  urlPromise: Promise<string>;
  defaultName: string;
  ext: string;
  filterName: string;
}

interface Props {
  jobId: string;
  sourceStem: string;
  onDownload: (args: DownloadArgs) => void;
}

export function ExportGuideDialog({ jobId, sourceStem, onDownload }: Props) {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="ghost" size="sm">
          <Export className="h-3.5 w-3.5" />
          Export timeline
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[88vh] max-w-2xl overflow-y-auto border-border bg-panel p-0">
        <div className="border-b border-border px-6 py-5">
          <DialogTitle className="text-lg font-semibold tracking-tight text-text">
            Continue in an editor
          </DialogTitle>
          <DialogDescription className="mt-1 text-[13px] leading-relaxed text-text-muted">
            These files point to the original long recording and rebuild the selected
            moments. They do not import the rendered short videos.
          </DialogDescription>
        </div>

        <div className="space-y-4 p-6">
          <section className="rounded-lg border border-border-strong bg-panel-elev p-4">
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <CheckCircle className="h-4 w-4 text-success" weight="fill" />
                  <h3 className="text-sm font-semibold text-text">FCPXML timeline</h3>
                  <span className="rounded-full bg-white/10 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-text-muted">
                    Recommended
                  </span>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-text-muted">
                  Best for DaVinci Resolve and Final Cut Pro. It carries the exact
                  source file path, frame rate, clip order, and edit points.
                </p>
              </div>
              <Button
                size="sm"
                onClick={() =>
                  onDownload({
                    urlPromise: exportFcpxmlUrl(jobId),
                    defaultName: `${sourceStem}.fcpxml`,
                    ext: "fcpxml",
                    filterName: "FCPXML",
                  })
                }
              >
                <Export className="h-3.5 w-3.5" />
                Download
              </Button>
            </div>

            <div className="mt-4 grid gap-4 border-t border-border pt-4 sm:grid-cols-2">
              <GuideSteps
                title="DaVinci Resolve"
                steps={[
                  "Choose File › Import › Timeline.",
                  "Select the .fcpxml file and accept the timeline settings.",
                  "If media is offline, relink it to the original recording.",
                ]}
              />
              <GuideSteps
                title="Final Cut Pro"
                steps={[
                  "Choose File › Import › XML.",
                  "Select the .fcpxml file.",
                  "Open the ClipForge project created in the imported event.",
                ]}
              />
            </div>
          </section>

          <section className="rounded-lg border border-border bg-bg p-4">
            <div className="flex items-start justify-between gap-4">
              <div className="flex gap-3">
                <FileText className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" />
                <div>
                  <h3 className="text-sm font-medium text-text">EDL timeline</h3>
                  <p className="mt-1 text-xs leading-relaxed text-text-muted">
                    Broad NLE fallback for Resolve or Premiere Pro. It relinks by
                    clip name and source timecode, so phone and screen recordings
                    can arrive offline; use FCPXML in Resolve when possible.
                  </p>
                </div>
              </div>
              <Button
                variant="secondary"
                size="sm"
                onClick={() =>
                  onDownload({
                    urlPromise: exportEdlUrl(jobId),
                    defaultName: `${sourceStem}.edl`,
                    ext: "edl",
                    filterName: "EDL",
                  })
                }
              >
                Download EDL
              </Button>
            </div>
            <p className="mt-3 border-t border-border pt-3 text-[11px] leading-relaxed text-text-subtle">
              Import it as a timeline, confirm the detected frame rate, then relink
              the original recording if your editor asks for media.
            </p>
          </section>

          <section className="rounded-lg border border-border bg-bg p-4">
            <div className="flex items-start justify-between gap-4">
              <div className="flex gap-3">
                <ListBullets className="mt-0.5 h-4 w-4 shrink-0 text-text-muted" />
                <div>
                  <h3 className="text-sm font-medium text-text">Marker reference sheet</h3>
                  <p className="mt-1 text-xs leading-relaxed text-text-muted">
                    A CSV hand-off with source in/out, duration, score, transcript,
                    and suggested marker colours. It is a reference sheet, not a
                    one-click native marker import.
                  </p>
                </div>
              </div>
              <Button
                variant="secondary"
                size="sm"
                onClick={() =>
                  onDownload({
                    urlPromise: exportMarkersCsvUrl(jobId),
                    defaultName: `${sourceStem}-markers.csv`,
                    ext: "csv",
                    filterName: "CSV",
                  })
                }
              >
                Download CSV
              </Button>
            </div>
            <p className="mt-3 border-t border-border pt-3 text-[11px] leading-relaxed text-text-subtle">
              Put the full source at 00:00:00:00 and use each Record In value to
              place a marker or jump directly to the selected moment.
            </p>
          </section>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function GuideSteps({ title, steps }: { title: string; steps: string[] }) {
  return (
    <div>
      <div className="text-[11px] font-medium uppercase tracking-wider text-text-subtle">
        {title}
      </div>
      <ol className="mt-2 space-y-2">
        {steps.map((step, index) => (
          <li key={step} className="flex gap-2 text-xs leading-relaxed text-text-muted">
            <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-white/[0.08] font-mono text-[9px] text-text-subtle">
              {index + 1}
            </span>
            {step}
          </li>
        ))}
      </ol>
    </div>
  );
}
