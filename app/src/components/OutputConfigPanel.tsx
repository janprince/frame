import { useState } from "react";
import { CaretDown } from "@phosphor-icons/react";
import { Segmented, type SegmentedOption } from "@/components/ui/segmented";
import {
  type AspectRatio,
  type CaptionAccent,
  type CaptionBackground,
  type CaptionCase,
  type CaptionMode,
  type CaptionPosition,
  type CaptionSize,
  type ClipCount,
  type ClipLength,
  type FontFamily,
  type OutputConfig,
  type VerticalTemplate,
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

const SIZE: readonly SegmentedOption<CaptionSize>[] = [
  { value: "responsive_small", label: "Small" },
  { value: "responsive_medium", label: "Medium" },
  { value: "responsive_large", label: "Large" },
];

const CASE: readonly SegmentedOption<CaptionCase>[] = [
  { value: "uppercase", label: "Uppercase" },
  { value: "sentence", label: "Sentence" },
];

const ACCENT: readonly SegmentedOption<CaptionAccent>[] = [
  { value: "gold", label: "Gold" },
  { value: "yellow", label: "Yellow" },
  { value: "cyan", label: "Cyan" },
  { value: "white", label: "White" },
];

const BACKGROUND: readonly SegmentedOption<CaptionBackground>[] = [
  { value: "none", label: "Outline", hint: "Text with a clean outline" },
  { value: "translucent", label: "Backplate", hint: "Dark plate behind each phrase" },
];

const TEMPLATES: readonly {
  value: VerticalTemplate;
  label: string;
  description: string;
}[] = [
  {
    value: "full_frame",
    label: "Full frame",
    description: "Edge-to-edge portrait crop",
  },
  {
    value: "teaching",
    label: "Teaching",
    description: "Hook, landscape stage, captions",
  },
  {
    value: "focus",
    label: "Focus",
    description: "Inset portrait for one speaker",
  },
  {
    value: "editorial",
    label: "Editorial",
    description: "Picture above, quiet caption panel",
  },
  {
    value: "social_focus",
    label: "Social focus",
    description: "White hook, tall crop, captions on video",
  },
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

function TemplatePreview({ template }: { template: VerticalTemplate }) {
  return (
    <div className="relative h-16 w-9 shrink-0 overflow-hidden rounded-[4px] border border-white/10 bg-black">
      {template === "full_frame" && (
        <>
          <div className="absolute inset-0 bg-gradient-to-b from-zinc-600 via-zinc-800 to-zinc-950" />
          <div className="absolute bottom-3 left-1 right-1 h-1 rounded bg-white" />
          <div className="absolute bottom-1.5 left-2 right-2 h-0.5 rounded bg-white/70" />
        </>
      )}
      {template === "teaching" && (
        <>
          <div className="absolute left-1 right-1 top-2 h-0.5 rounded bg-[#f4c95d]" />
          <div className="absolute left-2 right-2 top-3.5 h-0.5 rounded bg-white/60" />
          <div className="absolute left-0 right-0 top-[22px] h-5 bg-zinc-700" />
          <div className="absolute bottom-3 left-1 right-1 h-1 rounded bg-white" />
          <div className="absolute bottom-1.5 left-2 right-2 h-0.5 rounded bg-white/60" />
        </>
      )}
      {template === "focus" && (
        <>
          <div className="absolute inset-1.5 rounded-[3px] bg-gradient-to-b from-zinc-600 to-zinc-900 ring-1 ring-white/10" />
          <div className="absolute bottom-3 left-2 right-2 h-1 rounded bg-white" />
          <div className="absolute bottom-1.5 left-2.5 right-2.5 h-0.5 rounded bg-[#f4c95d]" />
        </>
      )}
      {template === "editorial" && (
        <>
          <div className="absolute inset-x-0 top-0 h-[42px] bg-gradient-to-b from-zinc-600 to-zinc-800" />
          <div className="absolute inset-x-0 bottom-0 top-[42px] bg-zinc-950" />
          <div className="absolute bottom-3 left-1 right-1 h-1 rounded bg-white" />
          <div className="absolute bottom-1.5 left-2 right-2 h-0.5 rounded bg-white/60" />
        </>
      )}
      {template === "social_focus" && (
        <>
          <div className="absolute inset-x-0 top-0 h-[13px] bg-white" />
          <div className="absolute left-1 right-1 top-1.5 h-0.5 rounded bg-black/80" />
          <div className="absolute inset-x-0 bottom-1.5 top-[13px] bg-gradient-to-b from-zinc-600 to-zinc-900" />
          <div className="absolute bottom-5 left-1 right-1 h-1 rounded bg-white" />
          <div className="absolute bottom-3.5 left-2 right-2 h-0.5 rounded bg-[#f4c95d]" />
          <div className="absolute inset-x-0 bottom-0 h-1.5 bg-black" />
        </>
      )}
    </div>
  );
}

function TemplatePicker({
  value,
  onChange,
  disabled,
}: {
  value: VerticalTemplate;
  onChange: (value: VerticalTemplate) => void;
  disabled?: boolean;
}) {
  return (
    <div className="grid grid-cols-2 gap-2 md:grid-cols-3" role="radiogroup">
      {TEMPLATES.map((template) => {
        const selected = template.value === value;
        return (
          <button
            key={template.value}
            type="button"
            role="radio"
            aria-checked={selected}
            disabled={disabled}
            onClick={() => onChange(template.value)}
            className={cn(
              "flex min-h-[84px] items-center gap-3 rounded-md border p-2.5 text-left transition-colors",
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-50",
              selected
                ? "border-border-strong bg-panel-elev text-text"
                : "border-border bg-bg text-text-muted hover:border-border-strong hover:text-text",
            )}
          >
            <TemplatePreview template={template.value} />
            <span className="min-w-0">
              <span className="block text-xs font-medium">{template.label}</span>
              <span className="mt-1 block text-[10px] leading-tight text-text-subtle">
                {template.description}
              </span>
            </span>
          </button>
        );
      })}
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

      {value.aspect_ratio === "9:16" && (
        <Field label="Vertical template">
          <TemplatePicker
            value={value.vertical_template}
            onChange={(v) => set("vertical_template", v)}
            disabled={disabled}
          />
        </Field>
      )}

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
              <Field label="Size">
                <Segmented
                  value={value.caption_size}
                  options={SIZE}
                  onChange={(v) => set("caption_size", v)}
                />
              </Field>
              <Field label="Position">
                <Segmented
                  value={value.caption_position}
                  options={POSITION}
                  onChange={(v) => set("caption_position", v)}
                />
              </Field>
              <Field label="Case">
                <Segmented
                  value={value.caption_case}
                  options={CASE}
                  onChange={(v) => set("caption_case", v)}
                />
              </Field>
              <Field label="Accent">
                <Segmented
                  value={value.caption_accent}
                  options={ACCENT}
                  onChange={(v) => set("caption_accent", v)}
                />
              </Field>
              <Field label="Background">
                <Segmented
                  value={value.caption_background}
                  options={BACKGROUND}
                  onChange={(v) => set("caption_background", v)}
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
