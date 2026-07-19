import { useEffect, useRef, useState } from "react";
import { save } from "@tauri-apps/plugin-dialog";
import {
  DownloadSimple,
  FileText,
  ArrowsClockwise,
  Sparkle,
} from "@phosphor-icons/react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Segmented, type SegmentedOption } from "@/components/ui/segmented";
import { ClipRangeEditor } from "@/components/ClipRangeEditor";
import {
  clipFileUrl,
  clipSubtitlesUrl,
  regenerateClip,
  sourceFileUrl,
  updateClipRange,
  type AspectRatio,
  type CaptionAccent,
  type CaptionBackground,
  type CaptionCase,
  type CaptionMode,
  type CaptionPosition,
  type CaptionSize,
  type Clip,
  type FontFamily,
  type OutputConfig,
  type TranscriptSegment,
  type VerticalTemplate,
} from "@/lib/api";
import { cn, fmtTime } from "@/lib/utils";

interface Props {
  jobId: string;
  idx: number;
  clip: Clip;
  aspect: AspectRatio;
  fallbackConfig: OutputConfig;
  transcript: TranscriptSegment[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onClipUpdated: (clip: Clip) => void;
}

const CAPTION_MODE: readonly SegmentedOption<CaptionMode>[] = [
  { value: "normal", label: "Normal" },
  { value: "highlighted", label: "Highlighted" },
];

const ASPECT: readonly SegmentedOption<AspectRatio>[] = [
  { value: "9:16", label: "9:16" },
  { value: "1:1", label: "1:1" },
  { value: "16:9", label: "16:9" },
];

const FONT: readonly SegmentedOption<FontFamily>[] = [
  { value: "montserrat", label: "Montserrat" },
  { value: "inter", label: "Inter" },
  { value: "poppins", label: "Poppins" },
  { value: "system", label: "System" },
];

const BURN: readonly SegmentedOption<"burn" | "sidecar">[] = [
  { value: "burn", label: "Burn in" },
  { value: "sidecar", label: ".srt only" },
];

const TEMPLATE: readonly SegmentedOption<VerticalTemplate>[] = [
  { value: "full_frame", label: "Full" },
  { value: "teaching", label: "Teach" },
  { value: "focus", label: "Focus" },
  { value: "editorial", label: "Edit" },
  { value: "social_focus", label: "Social" },
];

const SIZE: readonly SegmentedOption<CaptionSize>[] = [
  { value: "responsive_small", label: "S" },
  { value: "responsive_medium", label: "M" },
  { value: "responsive_large", label: "L" },
];

const CASE: readonly SegmentedOption<CaptionCase>[] = [
  { value: "uppercase", label: "Upper" },
  { value: "sentence", label: "Sentence" },
];

const ACCENT: readonly SegmentedOption<CaptionAccent>[] = [
  { value: "gold", label: "Gold" },
  { value: "yellow", label: "Yellow" },
  { value: "cyan", label: "Cyan" },
  { value: "white", label: "White" },
];

const BACKGROUND: readonly SegmentedOption<CaptionBackground>[] = [
  { value: "none", label: "Outline" },
  { value: "translucent", label: "Plate" },
];

const POSITION: readonly SegmentedOption<CaptionPosition>[] = [
  { value: "bottom", label: "Bottom" },
  { value: "center", label: "Center" },
  { value: "top", label: "Top" },
];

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
  transcript,
  open,
  onOpenChange,
  onClipUpdated,
}: Props) {
  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [sourceUrl, setSourceUrl] = useState<string | null>(null);
  const [previewingSource, setPreviewingSource] = useState(false);
  const [playRangeWhenReady, setPlayRangeWhenReady] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);
  const [regenerating, setRegenerating] = useState(false);
  const [rangeSaving, setRangeSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const transcriptDuration = Math.max(
    clip.end,
    ...transcript.map((segment) => segment.end),
  );
  const [sourceDuration, setSourceDuration] = useState(transcriptDuration);
  const [rangeStart, setRangeStart] = useState(clip.start);
  const [rangeEnd, setRangeEnd] = useState(clip.end);

  // Effective config for this clip — prefer the one saved during render so
  // the UI reflects what's actually burned in, falling back to the job
  // config otherwise.
  const effective = clip.config ?? fallbackConfig;

  // Local form state for "quick restyle" — starts from the effective config
  // and diverges once the user flips a control. Committing calls regenerate.
  const [outputAspect, setOutputAspect] = useState<AspectRatio>(
    effective.aspect_ratio,
  );
  const [mode, setMode] = useState<CaptionMode>(effective.caption_mode);
  const [font, setFont] = useState<FontFamily>(effective.font_family);
  const [template, setTemplate] = useState<VerticalTemplate>(
    effective.vertical_template,
  );
  const [size, setSize] = useState<CaptionSize>(effective.caption_size);
  const [casing, setCasing] = useState<CaptionCase>(effective.caption_case);
  const [accent, setAccent] = useState<CaptionAccent>(effective.caption_accent);
  const [background, setBackground] = useState<CaptionBackground>(
    effective.caption_background,
  );
  const [position, setPosition] = useState<CaptionPosition>(
    effective.caption_position,
  );
  const [burn, setBurn] = useState<boolean>(effective.burn_captions);

  useEffect(() => {
    setOutputAspect(effective.aspect_ratio);
    setMode(effective.caption_mode);
    setFont(effective.font_family);
    setTemplate(effective.vertical_template);
    setSize(effective.caption_size);
    setCasing(effective.caption_case);
    setAccent(effective.caption_accent);
    setBackground(effective.caption_background);
    setPosition(effective.caption_position);
    setBurn(effective.burn_captions);
  }, [
    effective.aspect_ratio,
    effective.caption_mode,
    effective.font_family,
    effective.vertical_template,
    effective.caption_size,
    effective.caption_case,
    effective.caption_accent,
    effective.caption_background,
    effective.caption_position,
    effective.burn_captions,
  ]);

  useEffect(() => {
    setRangeStart(clip.start);
    setRangeEnd(clip.end);
  }, [clip.start, clip.end]);

  useEffect(() => {
    setSourceDuration((current) => Math.max(current, transcriptDuration));
  }, [transcriptDuration]);

  const renderSignature = JSON.stringify(clip.config ?? fallbackConfig);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    Promise.all([clipFileUrl(jobId, idx), sourceFileUrl(jobId)]).then(
      ([clipUrl, originalUrl]) => {
        if (cancelled) return;
        setVideoUrl(`${clipUrl}?r=${encodeURIComponent(renderSignature)}`);
        setSourceUrl(originalUrl);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [open, jobId, idx, renderSignature]);

  useEffect(() => {
    if (!playRangeWhenReady || !previewingSource) return;
    const video = videoRef.current;
    if (!video || video.readyState < 1) return;
    video.currentTime = rangeStart;
    void video.play();
    setPlayRangeWhenReady(false);
  }, [playRangeWhenReady, previewingSource, rangeStart, sourceUrl]);

  const dirty =
    outputAspect !== effective.aspect_ratio ||
    mode !== effective.caption_mode ||
    font !== effective.font_family ||
    template !== effective.vertical_template ||
    size !== effective.caption_size ||
    casing !== effective.caption_case ||
    accent !== effective.caption_accent ||
    background !== effective.caption_background ||
    position !== effective.caption_position ||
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
        aspect_ratio: outputAspect,
        caption_mode: mode,
        font_family: font,
        vertical_template: template,
        caption_size: size,
        caption_case: casing,
        caption_accent: accent,
        caption_background: background,
        caption_position: position,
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

  function handleRangeChange(start: number, end: number) {
    setRangeStart(start);
    setRangeEnd(end);
    setPreviewingSource(true);
  }

  function handlePreviewRange() {
    setPreviewingSource(true);
    setPlayRangeWhenReady(true);
  }

  function handleSourceMetadata() {
    const video = videoRef.current;
    if (!video || !previewingSource) return;
    if (Number.isFinite(video.duration) && video.duration > 0) {
      setSourceDuration(video.duration);
    }
    if (playRangeWhenReady) {
      video.currentTime = rangeStart;
      void video.play();
      setPlayRangeWhenReady(false);
    }
  }

  async function handleApplyRange() {
    setRangeSaving(true);
    setErr(null);
    try {
      const updated = await updateClipRange(
        jobId,
        idx,
        rangeStart,
        rangeEnd,
      );
      onClipUpdated(updated);
      setPreviewingSource(false);
    } catch (e) {
      setErr(String(e));
    } finally {
      setRangeSaving(false);
    }
  }

  const renderedAspect = clip.config?.aspect_ratio ?? aspect;
  const previewAspectClass =
    renderedAspect === "9:16"
      ? "aspect-[9/16]"
      : renderedAspect === "1:1"
        ? "aspect-square"
        : "aspect-video";
  const activeVideoUrl = previewingSource ? sourceUrl : videoUrl;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-5xl overflow-hidden rounded-xl border-border bg-panel p-0">
        <div className="grid grid-cols-1 md:grid-cols-[420px_1fr]">
          {/* --- Preview column ---------------------------------------- */}
          <div className="flex flex-col bg-bg">
            {/* Toolbar: download actions live here, out of the restyle area */}
            <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-2.5">
              <span className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-text-subtle">
                <span className="h-1.5 w-1.5 rounded-full bg-text-subtle" />
                {previewingSource ? "Source preview" : `Score ${Math.round(clip.score)}`}
              </span>
              <div className="flex gap-1">
                {previewingSource && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => setPreviewingSource(false)}
                  >
                    Rendered clip
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={handleDownloadVideo}
                  title="Download video"
                >
                  <DownloadSimple className="h-3.5 w-3.5" />
                  Video
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={handleDownloadSrt}
                  disabled={!clip.subtitle_path}
                  title="Download subtitles"
                >
                  <FileText className="h-3.5 w-3.5" />
                  .srt
                </Button>
              </div>
            </div>
            <div className={cn("relative bg-black", previewAspectClass)}>
              {activeVideoUrl && (
                <video
                  ref={videoRef}
                  key={`${previewingSource ? "source" : "clip"}-${activeVideoUrl}`}
                  src={activeVideoUrl}
                  controls
                  autoPlay={!previewingSource}
                  playsInline
                  className="h-full w-full object-contain"
                  onLoadedMetadata={handleSourceMetadata}
                  onTimeUpdate={(event) => {
                    if (
                      previewingSource &&
                      event.currentTarget.currentTime >= rangeEnd
                    ) {
                      event.currentTarget.pause();
                    }
                  }}
                />
              )}
            </div>
          </div>

          {/* --- Meta + restyle column -------------------------------- */}
          <div className="flex max-h-[90vh] flex-col gap-5 overflow-y-auto p-6">
            <div>
              <DialogTitle className="text-lg font-semibold tracking-tight text-text">
                {clip.hook_title || `Clip ${idx + 1}`}
              </DialogTitle>
              <DialogDescription className="mt-1 text-[13px] text-text-muted">
                {fmtTime(clip.start)} – {fmtTime(clip.end)} ·{" "}
                {Math.round(clip.end - clip.start)}s · {MODE_LABEL[mode]}
              </DialogDescription>
            </div>

            {clip.reasons.length > 0 && (
              <div className="space-y-2 rounded-md border border-border bg-bg p-3">
                <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-text-subtle">
                  <Sparkle className="h-3 w-3" weight="fill" />
                  Why this clip
                </div>
                <ul className="space-y-1 text-[13px] text-text">
                  {clip.reasons.map((r, i) => (
                    <li key={i} className="flex gap-2">
                      <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-text-subtle" />
                      {r}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <ClipRangeEditor
              start={rangeStart}
              end={rangeEnd}
              savedStart={clip.start}
              savedEnd={clip.end}
              sourceDuration={sourceDuration}
              transcript={transcript}
              saving={rangeSaving}
              onChange={handleRangeChange}
              onPreview={handlePreviewRange}
              onApply={handleApplyRange}
            />

            <div>
              <div className="mb-2 text-[11px] font-medium uppercase tracking-wider text-text-subtle">
                Transcript
              </div>
              <p className="max-h-40 overflow-y-auto text-[13px] leading-relaxed text-text">
                {clip.text}
              </p>
            </div>

            {/* Restyle card — its own card with its own Regenerate footer.
                Separating this prevents accidental clicks mixing with
                download and gives restyle a clear "staging" feel. */}
            <div className="rounded-md border border-border bg-panel-elev p-4">
              <div className="mb-3 flex items-center justify-between">
                <span className="text-[11px] font-medium uppercase tracking-wider text-text-subtle">
                  Restyle
                </span>
                {dirty && (
                  <span className="text-[11px] text-text-muted">
                    unsaved change
                  </span>
                )}
              </div>

              <div className="space-y-3.5">
                <FieldRow label="Aspect">
                  <Segmented
                    value={outputAspect}
                    options={ASPECT}
                    onChange={setOutputAspect}
                    size="sm"
                  />
                </FieldRow>
                {outputAspect === "9:16" && (
                  <FieldRow label="Template">
                    <Segmented
                      value={template}
                      options={TEMPLATE}
                      onChange={setTemplate}
                      size="sm"
                    />
                  </FieldRow>
                )}
                <FieldRow label="Mode">
                  <Segmented
                    value={mode}
                    options={CAPTION_MODE}
                    onChange={setMode}
                    size="sm"
                  />
                </FieldRow>
                <FieldRow label="Font">
                  <Segmented
                    value={font}
                    options={FONT}
                    onChange={setFont}
                    size="sm"
                  />
                </FieldRow>
                <div className="grid grid-cols-2 gap-3">
                  <FieldRow label="Size">
                    <Segmented
                      value={size}
                      options={SIZE}
                      onChange={setSize}
                      size="sm"
                    />
                  </FieldRow>
                  <FieldRow label="Case">
                    <Segmented
                      value={casing}
                      options={CASE}
                      onChange={setCasing}
                      size="sm"
                    />
                  </FieldRow>
                </div>
                <FieldRow label="Position">
                  <Segmented
                    value={position}
                    options={POSITION}
                    onChange={setPosition}
                    size="sm"
                  />
                </FieldRow>
                <FieldRow label="Accent">
                  <Segmented
                    value={accent}
                    options={ACCENT}
                    onChange={setAccent}
                    size="sm"
                  />
                </FieldRow>
                <FieldRow label="Background">
                  <Segmented
                    value={background}
                    options={BACKGROUND}
                    onChange={setBackground}
                    size="sm"
                  />
                </FieldRow>
                <FieldRow label="Output">
                  <Segmented
                    value={burn ? "burn" : "sidecar"}
                    options={BURN}
                    onChange={(v) => setBurn(v === "burn")}
                    size="sm"
                  />
                </FieldRow>
                <p className="text-[10px] leading-4 text-text-subtle">
                  Regeneration keeps this clip's start and end times.
                </p>
              </div>

              <Button
                size="sm"
                className="mt-4 w-full"
                onClick={handleRegenerate}
                disabled={!dirty || regenerating}
              >
                <ArrowsClockwise
                  className={cn("h-3.5 w-3.5", regenerating && "animate-spin")}
                />
                {regenerating ? "Rendering…" : "Regenerate"}
              </Button>
            </div>

            {err && (
              <div className="rounded-md border border-error/40 bg-error/10 p-2 text-xs text-error">
                {err}
              </div>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function FieldRow({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <span className="text-[11px] font-medium uppercase tracking-wider text-text-subtle">
        {label}
      </span>
      {children}
    </div>
  );
}
