import { useEffect, useState } from "react";
import { clipFileUrl, type AspectRatio, type Clip } from "@/lib/api";
import { Card } from "@/components/ui/card";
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

  useEffect(() => {
    let cancelled = false;
    clipFileUrl(jobId, idx).then((u) => {
      if (!cancelled) setUrl(`${u}?r=${clip.id}`);
    });
    return () => {
      cancelled = true;
    };
    // re-fetch preview URL whenever the clip record is replaced by
    // regenerate (new subtitle_path / config signals a re-render).
  }, [jobId, idx, clip.subtitle_path, clip.config?.caption_mode]);

  return (
    <Card
      role="button"
      tabIndex={0}
      onClick={onOpen}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onOpen();
        }
      }}
      className="group cursor-pointer overflow-hidden transition hover:border-accent/60 focus-visible:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/60"
    >
      <div className={cn("bg-black relative", ASPECT_CLASS[aspect])}>
        {url && (
          // Muted autoplay on hover isn't supported here — we keep a static
          // preview frame and let the detail modal handle playback. Using
          // `preload=metadata` pulls just enough data for a poster frame.
          <video
            src={url}
            preload="metadata"
            muted
            playsInline
            className="h-full w-full object-contain"
          />
        )}
        <div className="absolute left-2 top-2 rounded-md bg-accent px-2 py-0.5 text-xs font-semibold text-black">
          {Math.round(clip.score)}
        </div>
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/0 transition group-hover:bg-black/30">
          <span className="rounded-full border border-white/40 bg-black/50 px-3 py-1 text-xs font-medium text-white opacity-0 transition group-hover:opacity-100">
            Open
          </span>
        </div>
      </div>
      <div className="space-y-1.5 p-3">
        <div className="flex items-center justify-between text-xs text-white/50">
          <span>
            {fmtTime(clip.start)} – {fmtTime(clip.end)}
          </span>
          <span>{Math.round(clip.end - clip.start)}s</span>
        </div>
        <p className="line-clamp-2 text-sm text-white/80">{clip.text}</p>
      </div>
    </Card>
  );
}
