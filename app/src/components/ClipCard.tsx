import { useEffect, useState } from "react";
import { Play } from "@phosphor-icons/react";
import { clipFileUrl, type AspectRatio, type Clip } from "@/lib/api";
import { cn, fmtTime } from "@/lib/utils";

interface Props {
  jobId: string;
  idx: number;
  clip: Clip;
  aspect?: AspectRatio;
  onOpen: () => void;
}

const ASPECT_CLASS: Record<AspectRatio, string> = {
  "9:16": "aspect-[9/16]",
  "1:1": "aspect-square",
  "16:9": "aspect-video",
};

export function ClipCard({ jobId, idx, clip, aspect = "9:16", onOpen }: Props) {
  const [url, setUrl] = useState<string | null>(null);
  const renderSignature = JSON.stringify(clip.config);
  const renderedAspect = clip.config?.aspect_ratio ?? aspect;

  useEffect(() => {
    let cancelled = false;
    clipFileUrl(jobId, idx).then((u) => {
      if (!cancelled) setUrl(`${u}?r=${encodeURIComponent(renderSignature)}`);
    });
    return () => {
      cancelled = true;
    };
    // re-fetch preview URL whenever the clip record is replaced by regenerate
  }, [jobId, idx, renderSignature]);

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={onOpen}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onOpen();
        }
      }}
      className={cn(
        "group cursor-pointer overflow-hidden rounded-lg border border-border bg-panel",
        "transition-all hover:-translate-y-0.5 hover:border-border-strong hover:shadow-md",
        "focus-visible:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg",
      )}
    >
      <div className={cn("relative bg-black", ASPECT_CLASS[renderedAspect])}>
        {url && (
          <video
            src={url}
            preload="metadata"
            muted
            playsInline
            className="h-full w-full object-contain"
          />
        )}
        {/*
          Play glyph appears on hover. We intentionally avoid darkening the
          thumbnail — the user is trying to evaluate the image, not the UI.
        */}
        <div className="pointer-events-none absolute right-2 top-2 flex h-7 w-7 items-center justify-center rounded-full bg-bg/70 text-text opacity-0 backdrop-blur-sm transition-opacity group-hover:opacity-100">
          <Play className="h-3 w-3 translate-x-[1px]" weight="fill" />
        </div>
      </div>
      <div className="space-y-1.5 p-3">
        <div className="flex items-center justify-between text-xs text-text-subtle">
          <span>
            {fmtTime(clip.start)} – {fmtTime(clip.end)}
          </span>
          <span className="flex items-center gap-1.5 text-text-muted">
            <span className="h-1.5 w-1.5 rounded-full bg-text-subtle" />
            {Math.round(clip.score)}
          </span>
        </div>
        <p className="line-clamp-1 text-sm font-medium text-text">
          {clip.hook_title || `Clip ${idx + 1}`}
        </p>
        <p className="line-clamp-2 text-xs leading-relaxed text-text-muted">
          {clip.text}
        </p>
      </div>
    </div>
  );
}
