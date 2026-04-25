import {
  forwardRef,
  useState,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { Plus, Settings as SettingsIcon } from "lucide-react";
import { UploadPage } from "@/pages/UploadPage";
import { ProcessingPage } from "@/pages/ProcessingPage";
import { SettingsDialog } from "@/components/SettingsDialog";
import { cn } from "@/lib/utils";

export default function App() {
  const [jobId, setJobId] = useState<string | null>(null);

  const onUpload = !jobId;

  return (
    <div className="flex h-full bg-bg">
      {/*
        Slim left rail — Codex silhouette. Traffic-light strip overlays the
        top 52px (macOS window-controls area), so the first rail item sits
        below it. Rail itself MUST NOT carry `data-tauri-drag-region` or
        clicks on its buttons would drag the window.
      */}
      <aside
        aria-label="Primary"
        className="flex w-11 shrink-0 flex-col items-center justify-between border-r border-border bg-bg pb-3 pt-[52px]"
      >
        <RailButton
          label="New clip"
          active={onUpload}
          onClick={() => setJobId(null)}
        >
          <Plus className="h-4 w-4" />
        </RailButton>

        <SettingsDialog
          trigger={
            <RailButton label="Settings">
              <SettingsIcon className="h-4 w-4" />
            </RailButton>
          }
        />
      </aside>

      {/*
        Right side: draggable title strip + page content. The strip is the
        only surface that carries `data-tauri-drag-region`. We intentionally
        draw nothing here — no logo, no wordmark — per the user's brief.
      */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header data-tauri-drag-region className="h-12 shrink-0 bg-bg" />
        <main className="flex-1 overflow-y-auto">
          {jobId ? (
            <ProcessingPage jobId={jobId} onNew={() => setJobId(null)} />
          ) : (
            <UploadPage onJobStarted={(id) => setJobId(id)} />
          )}
        </main>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Rail item — 32×32 icon button, accent-soft bg when active, ghost otherwise.
// `forwardRef` so Radix's `asChild` (used by SettingsDialog's DialogTrigger)
// can attach its listeners directly without wrapping.
// ---------------------------------------------------------------------------

interface RailButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  label: string;
  active?: boolean;
  children: ReactNode;
}

const RailButton = forwardRef<HTMLButtonElement, RailButtonProps>(
  ({ label, active, className, children, ...props }, ref) => (
    <button
      ref={ref}
      type="button"
      aria-label={label}
      title={label}
      className={cn(
        "flex h-8 w-8 items-center justify-center rounded-md transition-colors",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg",
        active
          ? "bg-accent-soft text-accent"
          : "text-text-muted hover:bg-hover hover:text-text",
        className,
      )}
      {...props}
    >
      {children}
    </button>
  ),
);
RailButton.displayName = "RailButton";
