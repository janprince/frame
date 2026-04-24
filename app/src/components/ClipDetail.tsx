import { useEffect, useState } from "react";
import { save } from "@tauri-apps/plugin-dialog";
import { Download, FileText, RefreshCw, Sparkles } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Segmented, type SegmentedOption } from "@/components/ui/segmented";
import {
  clipFileUrl,
  clipSubtitlesUrl,
  regenerateClip,
  type AspectRatio,
  type CaptionMode,
  type Clip,
  type FontFamily,
  type OutputConfig,
} from "@/lib/api";
import { cn, fmtTime } from "@/lib/utils";

interface Props {
  jobId: string;
  idx: number;
  clip: Clip;
  aspect: AspectRatio;
  fallbackConfig: OutputConfig;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onClipUpdated: (clip: Clip) => void;
}

const CAPTION_MODE: readonly SegmentedOption<CaptionMode>[] = [
  { value: "normal", label: "Normal" },
  { value: "highlighted", label: "Highlighted" },
];

const FONT: readonly SegmentedOption<FontFamily>[] = [
  { value: "montserrat", label: "Montserrat" },
  { value: "inter", label: "Inter" },
  { value: "poppins", label: "Poppins" },
  { value: "system", label: "System" },
];

const ASPECT_CLASS: Record<AspectRatio, string> = {
  "9:16": "aspect-[9/16] max-h-[60vh]",
  "1:1": "aspect-square max-h-[60vh]",
  "16:9": "aspect-video max-h-[60vh]",
};

const MODE_LABEL: Record<CaptionMode, string> = {
  normal: "Normal captions",
  highlighted: "Highlighted captions",
};

export function ClipDetail({
  jobId,
  idx,
  clip,
  aspect,
  fallbackConfig,
  open,
  onOpenChange,
  onClipUpdated,
}: Props) {
  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [regenerating, setRegenerating] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  // Effective config for this clip — prefer the one saved during render so
  // the UI reflects what's actually burned in, falling back to the job
  // config otherwise.
  const effective = clip.config ?? fallbackConfig;

  // Local form state for "quick restyle" — starts from the effective config
  // and diverges once the user flips a control. Committing calls regenerate.
  const [mode, setMode] = useState<CaptionMode>(effective.caption_mode);
  const [font, setFont] = useState<FontFamily>(effective.font_family);
  const [burn, setBurn] = useState<boolean>(effective.burn_captions);

  useEffect(() => {
    setMode(effective.caption_mode);
    setFont(effective.font_family);
    setBurn(effective.burn_captions);
  }, [
    effective.caption_mode,
    effective.font_family,
    effective.burn_captions,
  ]);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    clipFileUrl(jobId, idx).then((u) => {
      if (!cancelled) setVideoUrl(`${u}?r=${clip.id}-${clip.subtitle_path ?? ""}`);
    });
    return () => {
      cancelled = true;
    };
  }, [open, jobId, idx, clip.id, clip.subtitle_path]);

  const dirty =
    mode !== effective.caption_mode ||
    font !== effective.font_family ||
    burn !== effective.burn_captions;

  async function handleDownloadVideo() {
    const target = await save({
      defaultPath: `clip_${idx + 1}.mp4`,
      filters: [{ name: "MP4", extensions: ["mp4"] }],
    });
    if (!target) return;
    const res = await fetch(await clipFileUrl(jobId, idx));
    const buf = new Uint8Array(await res.arrayBuffer());
    const { writeFile } = await import("@tauri-apps/plugin-fs");
    await writeFile(target, buf);
  }

  async function handleDownloadSrt() {
    const target = await save({
      defaultPath: `clip_${idx + 1}.srt`,
      filters: [{ name: "SubRip", extensions: ["srt"] }],
    });
    if (!target) return;
    const res = await fetch(await clipSubtitlesUrl(jobId, idx));
    if (!res.ok) {
      setErr("Subtitles not available for this clip.");
      return;
    }
    const buf = new Uint8Array(await res.arrayBuffer());
    const { writeFile } = await import("@tauri-apps/plugin-fs");
    await writeFile(target, buf);
  }

  async function handleRegenerate() {
    setRegenerating(true);
    setErr(null);
    try {
      const next: OutputConfig = {
        ...effective,
        caption_mode: mode,
        font_family: font,
        burn_captions: burn,
      };
      const updated = await regenerateClip(jobId, idx, next);
      onClipUpdated(updated);
    } catch (e) {
      setErr(String(e));
    } finally {
      setRegenerating(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-3xl p-0">
        <div className="grid grid-cols-1 md:grid-cols-[minmax(240px,360px)_1fr]">
          {/* --- Preview ------------------------------------------------- */}
          <div className={cn("relative bg-black", ASPECT_CLASS[aspect])}>
            {videoUrl && (
              <video
                key={videoUrl}
                src={videoUrl}
                controls
                autoPlay
                playsInline
                className="h-full w-full object-contain"
              />
            )}
            <div className="absolute left-3 top-3 rounded-md bg-accent px-2 py-0.5 text-xs font-semibold text-black">
              {Math.round(clip.score)}
            </div>
          </div>

          {/* --- Meta + actions ---------------------------------------- */}
          <div className="flex flex-col gap-4 p-5">
            <div>
              <DialogTitle className="text-base font-semibold">
                Clip {idx + 1}
              </DialogTitle>
              <DialogDescription className="mt-0.5 text-xs text-white/50">
                {fmtTime(clip.start)} – {fmtTime(clip.end)} ·{" "}
                {Math.round(clip.end - clip.start)}s · {MODE_LABEL[mode]}
              </DialogDescription>
            </div>

            {clip.reasons.length > 0 && (
              <div className="space-y-1.5 rounded-md border border-border bg-black/20 p-3">
                <div className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-white/50">
                  <Sparkles className="h-3 w-3 text-accent" />
                  Why this clip
                </div>
                <ul className="space-y-0.5 text-xs text-white/75">
                  {clip.reasons.map((r, i) => (
                    <li key={i}>• {r}</li>
                  ))}
                </ul>
              </div>
            )}

            <div>
              <div className="mb-1.5 text-xs font-medium uppercase tracking-wide text-white/50">
                Transcript
              </div>
              <p className="max-h-40 overflow-y-auto text-sm leading-relaxed text-white/80">
                {clip.text}
              </p>
            </div>

            {/* Quick restyle — progressive disclosure lives elsewhere; in
                this context the user *wants* the knobs visible. */}
            <div className="space-y-2.5 border-t border-border/60 pt-4">
              <div className="space-y-1.5">
                <span className="text-xs font-medium uppercase tracking-wide text-white/50">
                  Caption mode
                </span>
                <Segmented value={mode} options={CAPTION_MODE} onChange={setMode} />
              </div>
              <div className="space-y-1.5">
                <span className="text-xs font-medium uppercase tracking-wide text-white/50">
                  Font
                </span>
                <Segmented value={font} options={FONT} onChange={setFont} size="sm" />
              </div>
              <label className="flex cursor-pointer items-center gap-2 text-sm text-white/70">
                <input
                  type="checkbox"
                  checked={burn}
                  onChange={(e) => setBurn(e.target.checked)}
                  className="h-4 w-4 accent-accent"
                />
                Burn captions into video
              </label>
            </div>

            {err && (
              <div className="rounded-md border border-red-500/40 bg-red-500/10 p-2 text-xs text-red-200">
                {err}
              </div>
            )}

            <div className="mt-auto flex flex-wrap gap-2">
              <Button
                size="sm"
                onClick={handleRegenerate}
                disabled={!dirty || regenerating}
              >
                <RefreshCw
                  className={cn("h-3.5 w-3.5", regenerating && "animate-spin")}
                />
                {regenerating ? "Rendering…" : "Regenerate"}
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={handleDownloadVideo}
              >
                <Download className="h-3.5 w-3.5" />
                Download video
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={handleDownloadSrt}
                disabled={!clip.subtitle_path}
              >
                <FileText className="h-3.5 w-3.5" />
                .srt
              </Button>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
