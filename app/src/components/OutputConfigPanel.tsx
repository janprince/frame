import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { Segmented, type SegmentedOption } from "@/components/ui/segmented";
import {
  type AspectRatio,
  type CaptionMode,
  type CaptionPosition,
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

const CAPTION_MODE: readonly SegmentedOption<CaptionMode>[] = [
  { value: "normal", label: "Normal", hint: "Clean, static subtitles" },
  {
    value: "highlighted",
    label: "Highlighted",
    hint: "Word-by-word highlight",
  },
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

function Row({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="grid grid-cols-[110px_1fr] items-center gap-3">
      <span className="text-xs font-medium uppercase tracking-wide text-white/50">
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
      className="space-y-3 rounded-xl border border-border bg-panel/60 p-4"
    >
      <Row label="Aspect">
        <Segmented
          value={value.aspect_ratio}
          options={ASPECT}
          onChange={(v) => set("aspect_ratio", v)}
        />
      </Row>
      <Row label="Length">
        <Segmented
          value={value.clip_length}
          options={LENGTH}
          onChange={(v) => set("clip_length", v)}
        />
      </Row>
      <Row label="Captions">
        <Segmented
          value={value.caption_mode}
          options={CAPTION_MODE}
          onChange={(v) => set("caption_mode", v)}
        />
      </Row>

      <button
        type="button"
        onClick={() => setAdvanced((s) => !s)}
        className="flex items-center gap-1.5 pt-1 text-xs font-medium uppercase tracking-wide text-white/50 hover:text-white/80"
      >
        <ChevronDown
          className={cn(
            "h-3 w-3 transition-transform",
            advanced && "rotate-180",
          )}
        />
        Advanced
      </button>

      {advanced && (
        <div className="space-y-3 border-t border-border/60 pt-3">
          <Row label="Font">
            <Segmented
              value={value.font_family}
              options={FONT}
              onChange={(v) => set("font_family", v)}
            />
          </Row>
          <Row label="Position">
            <Segmented
              value={value.caption_position}
              options={POSITION}
              onChange={(v) => set("caption_position", v)}
            />
          </Row>
          <Row label="Burn in">
            <label className="flex cursor-pointer items-center gap-2 text-sm text-white/70">
              <input
                type="checkbox"
                checked={value.burn_captions}
                disabled={disabled}
                onChange={(e) => set("burn_captions", e.target.checked)}
                className="h-4 w-4 accent-accent"
              />
              {value.burn_captions
                ? "Captions baked into video"
                : "Export .srt alongside video"}
            </label>
          </Row>
        </div>
      )}
    </section>
  );
}
