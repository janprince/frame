import { useEffect, useState } from "react";
import { open as openDialog } from "@tauri-apps/plugin-dialog";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { CloudArrowUp } from "@phosphor-icons/react";
import { cn } from "@/lib/utils";

interface Props {
  onFile: (path: string) => void;
  disabled?: boolean;
}

export function Dropzone({ onFile, disabled }: Props) {
  const [hover, setHover] = useState(false);

  useEffect(() => {
    if (typeof (window as any).__TAURI_INTERNALS__ === "undefined") return;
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
        "group relative flex w-full flex-col items-center justify-center gap-2 rounded-xl border border-dashed px-8 py-14 transition-all",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg",
        hover
          ? // drag-over: solid white-ish border, softly tinted bg, slight lift
            "border-solid border-text/60 bg-accent-soft scale-[1.005] shadow-md"
          : // idle + hover: dashed, brightens on mouse-hover
            "border-border-strong bg-panel hover:border-text/30 hover:bg-hover",
        disabled && "cursor-not-allowed opacity-50",
      )}
    >
      <CloudArrowUp
        className={cn(
          "h-7 w-7 transition-colors",
          hover ? "text-text" : "text-text-subtle group-hover:text-text",
        )}
      />
      <div className="text-base font-medium text-text">Drop a video</div>
      <div className="text-[13px] text-text-muted">or click to choose</div>
      <div className="mt-2 text-xs text-text-subtle">
        MP4 · MOV · MKV · WEBM · AVI
      </div>
    </button>
  );
}
