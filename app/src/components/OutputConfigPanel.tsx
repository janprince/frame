import { useState } from "react";
import { CaretDown } from "@phosphor-icons/react";
import { Segmented, type SegmentedOption } from "@/components/ui/segmented";
import {
  type AspectRatio,
  type CaptionMode,
  type CaptionPosition,
  type ClipCount,
  type ClipLength,
  type FontFamily,
  type OutputConfig,
} from "@/lib/api";
import { cn } from "@/lib/utils";

interface Props {
  value: OutputConfig;
  onChange: (next: OutputConfig) => void;
  disabled?: boolean;
}

const ASPECT: readonly SegmentedOption<AspectRatio>[] = [
  { value: "9:16", label: "9:16", hint: "TikTok / Reels / Shorts" },
  { value: "1:1", label: "1:1", hint: "Instagram feed" },
  { value: "16:9", label: "16:9", hint: "YouTube" },
];

const LENGTH: readonly SegmentedOption<ClipLength>[] = [
  { value: "auto", label: "Auto", hint: "AI picks the best length (15–60s)" },
  { value: "15-30", label: "15–30s", hint: "Short punch-ins" },
  { value: "30-60", label: "30–60s", hint: "Sweet spot for Reels / Shorts" },
  { value: "60-90", label: "60–90s", hint: "Longer storytelling" },
];

const COUNT: readonly SegmentedOption<ClipCount>[] = [
  { value: "auto", label: "Auto", hint: "AI returns every strong clip (up to 10)" },
  { value: "3", label: "3", hint: "Top 3 clips" },
  { value: "5", label: "5", hint: "Top 5 clips" },
  { value: "8", label: "8", hint: "Top 8 clips" },
  { value: "10", label: "10", hint: "Top 10 clips" },
];

const CAPTION_MODE: readonly SegmentedOption<CaptionMode>[] = [
  { value: "normal", label: "Normal", hint: "Clean, static subtitles" },
  { value: "highlighted", label: "Highlighted", hint: "Word-by-word highlight" },
];

const FONT: readonly SegmentedOption<FontFamily>[] = [
  { value: "montserrat", label: "Montserrat" },
  { value: "inter", label: "Inter" },
  { value: "poppins", label: "Poppins" },
  { value: "system", label: "System" },
];

const POSITION: readonly SegmentedOption<CaptionPosition>[] = [
  { value: "bottom", label: "Bottom" },
  { value: "center", label: "Center" },
  { value: "top", label: "Top" },
];

const BURN: readonly SegmentedOption<"burn" | "sidecar">[] = [
  { value: "burn", label: "Burn in", hint: "Captions baked into the video" },
  { value: "sidecar", label: "Export .srt", hint: "Subtitles alongside the video file" },
];

function Field({
  label,
  children,
  className,
}: {
  label: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("space-y-2", className)}>
      <span className="text-[11px] font-medium uppercase tracking-wider text-text-subtle">
        {label}
      </span>
      {children}
    </div>
  );
}

export function OutputConfigPanel({ value, onChange, disabled }: Props) {
  const [advanced, setAdvanced] = useState(false);

  function set<K extends keyof OutputConfig>(key: K, next: OutputConfig[K]) {
    if (disabled) return;
    onChange({ ...value, [key]: next });
  }

  return (
    <section
      aria-label="Output settings"
      className="space-y-5 rounded-lg border border-border bg-panel p-5"
    >
      <div className="grid gap-5 md:grid-cols-2">
        <Field label="Aspect">
          <Segmented
            value={value.aspect_ratio}
            options={ASPECT}
            onChange={(v) => set("aspect_ratio", v)}
          />
        </Field>
        <Field label="Length">
          <Segmented
            value={value.clip_length}
            options={LENGTH}
            onChange={(v) => set("clip_length", v)}
          />
        </Field>
      </div>

      <Field label="Clips">
        <Segmented
          value={value.clip_count}
          options={COUNT}
          onChange={(v) => set("clip_count", v)}
        />
      </Field>

      <Field label="Captions">
        <Segmented
          value={value.caption_mode}
          options={CAPTION_MODE}
          onChange={(v) => set("caption_mode", v)}
        />
      </Field>

      <div className="relative pt-1">
        <div className="flex items-center">
          <div className="h-px flex-1 bg-border" />
          <button
            type="button"
            onClick={() => setAdvanced((s) => !s)}
            className="mx-3 flex items-center gap-1 text-[11px] font-medium uppercase tracking-wider text-text-subtle hover:text-text-muted"
          >
            <CaretDown
              className={cn("h-3 w-3 transition-transform", advanced && "rotate-180")}
            />
            Advanced
          </button>
          <div className="h-px flex-1 bg-border" />
        </div>

        {advanced && (
          <div className="mt-5 space-y-5">
            <Field label="Font">
              <Segmented
                value={value.font_family}
                options={FONT}
                onChange={(v) => set("font_family", v)}
              />
            </Field>
            <div className="grid gap-5 md:grid-cols-2">
              <Field label="Position">
                <Segmented
                  value={value.caption_position}
                  options={POSITION}
                  onChange={(v) => set("caption_position", v)}
                />
              </Field>
              <Field label="Output">
                <Segmented
                  value={value.burn_captions ? "burn" : "sidecar"}
                  options={BURN}
                  onChange={(v) => set("burn_captions", v === "burn")}
                />
              </Field>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
