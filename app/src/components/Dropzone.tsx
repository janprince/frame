import { useEffect, useState } from "react";
import { open as openDialog } from "@tauri-apps/plugin-dialog";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { UploadCloud } from "lucide-react";
import { cn } from "@/lib/utils";

interface Props {
  onFile: (path: string) => void;
  disabled?: boolean;
}

export function Dropzone({ onFile, disabled }: Props) {
  const [hover, setHover] = useState(false);

  useEffect(() => {
    let unlisten: (() => void) | undefined;
    getCurrentWebview()
      .onDragDropEvent((event) => {
        if (event.payload.type === "over") setHover(true);
        else if (event.payload.type === "leave") setHover(false);
        else if (event.payload.type === "drop") {
          setHover(false);
          const first = event.payload.paths?.[0];
          if (first && !disabled) onFile(first);
        }
      })
      .then((fn) => {
        unlisten = fn;
      })
      .catch(() => {
        // Running in a browser (vite-only) — ignore.
      });
    return () => unlisten?.();
  }, [onFile, disabled]);

  async function pick() {
    if (disabled) return;
    const picked = await openDialog({
      multiple: false,
      directory: false,
      filters: [
        {
          name: "Video",
          extensions: ["mp4", "mov", "m4v", "mkv", "webm", "avi"],
        },
      ],
    });
    if (typeof picked === "string") onFile(picked);
  }

  return (
    <button
      type="button"
      onClick={pick}
      disabled={disabled}
      className={cn(
        "group relative flex w-full flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed px-8 py-16 transition-all",
        hover
          ? "border-accent bg-accent/10"
          : "border-border bg-panel hover:border-white/30",
        disabled && "opacity-50 cursor-not-allowed",
      )}
    >
      <UploadCloud className="h-10 w-10 text-white/60 group-hover:text-accent" />
      <div className="text-base font-medium">Drop a video here</div>
      <div className="text-sm text-white/50">or click to browse</div>
      <div className="mt-3 text-xs text-white/30">
        MP4 · MOV · MKV · WEBM · AVI
      </div>
    </button>
  );
}
