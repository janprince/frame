/*
 * App shell.
 *
 * Three-zone layout:
 *   1. Top strip — full-width, draggable, holds the macOS traffic-light slot
 *      and (optionally in future) inline status pills. Carries
 *      `data-tauri-drag-region`; nothing else does.
 *   2. Sidebar — collapsible, sectioned navigation.
 *   3. Main — current page (Upload or Processing).
 *
 * The detail-panel "third column" called out in the brief is plumbed via
 * the layout grid (it just collapses to 0 when there's no detail). We use
 * `<ClipDetail>` as a modal today, so the detail rail stays unused; when
 * we move it inline this is the slot it occupies.
 */
import {
  forwardRef,
  useCallback,
  useEffect,
  useState,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { Settings as SettingsIcon } from "lucide-react";
import { UploadPage } from "@/pages/UploadPage";
import { ProcessingPage } from "@/pages/ProcessingPage";
import { SettingsDialog } from "@/components/SettingsDialog";
import { CommandPalette } from "@/components/CommandPalette";
import {
  Sidebar,
  type RecentEntry,
  type ToolId,
} from "@/components/sidebar/Sidebar";
import { cn } from "@/lib/utils";

const COLLAPSED_KEY = "clipforge.sidebar.collapsed";
const RECENTS_MAX = 12;

export default function App() {
  const [jobId, setJobId] = useState<string | null>(null);
  const [recents, setRecents] = useState<RecentEntry[]>([]);
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(COLLAPSED_KEY) === "1";
    } catch {
      return false;
    }
  });
  const [paletteOpen, setPaletteOpen] = useState(false);

  useEffect(() => {
    try {
      localStorage.setItem(COLLAPSED_KEY, collapsed ? "1" : "0");
    } catch {
      // Ignore — private mode / disabled storage is non-fatal.
    }
  }, [collapsed]);

  // Cmd/Ctrl+K opens the palette from anywhere.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((s) => !s);
      } else if (e.key === "Escape" && paletteOpen) {
        setPaletteOpen(false);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [paletteOpen]);

  // Push a job into the in-session recents list. Newest first, capped, and
  // dedupes by id (a re-tap of the same file shouldn't double up).
  const handleJobStarted = useCallback((id: string, sourcePath: string) => {
    const label = sourcePath.split("/").pop() || sourcePath;
    setRecents((prev) => {
      const filtered = prev.filter((r) => r.id !== id);
      return [{ id, label, startedAt: Date.now() }, ...filtered].slice(
        0,
        RECENTS_MAX,
      );
    });
    setJobId(id);
  }, []);

  const handleNewProject = useCallback(() => setJobId(null), []);
  const handleSelectRecent = useCallback((id: string) => setJobId(id), []);
  const handleSelectTool = useCallback((tool: ToolId) => {
    if (tool === "clips") setJobId(null);
  }, []);

  const activeTool: ToolId = "clips";

  return (
    <div className="flex h-full flex-col bg-bg">
      {/*
        Top strip — the only `data-tauri-drag-region` surface. Sits above
        BOTH the sidebar and the main column so traffic lights are
        positioned correctly and the lights' bg matches the canvas.
      */}
      <header
        data-tauri-drag-region
        className="flex h-12 shrink-0 items-center justify-end pr-3"
      />

      <div className="flex min-h-0 flex-1">
        <Sidebar
          collapsed={collapsed}
          onToggleCollapsed={() => setCollapsed((s) => !s)}
          activeTool={activeTool}
          onSelectTool={handleSelectTool}
          recents={recents}
          activeRecentId={jobId}
          onSelectRecent={handleSelectRecent}
          onNewProject={handleNewProject}
          onSearch={() => setPaletteOpen(true)}
          settingsTrigger={
            <SettingsDialog
              trigger={
                <SidebarBottomButton
                  label="Settings"
                  className={cn(collapsed ? "justify-center" : "justify-start")}
                >
                  <SettingsIcon className="h-4 w-4" strokeWidth={1.6} />
                  {!collapsed && (
                    <span className="text-[13px] font-medium">Settings</span>
                  )}
                </SidebarBottomButton>
              }
            />
          }
        />

        {/*
          Main content. Subtle inner shadow on the left edge separates it
          from the sidebar without a hard line; works on both expanded and
          collapsed states.
        */}
        <main className="flex min-w-0 flex-1 flex-col bg-bg">
          <div className="flex-1 overflow-y-auto">
            {jobId ? (
              <ProcessingPage jobId={jobId} onNew={() => setJobId(null)} />
            ) : (
              <UploadPage onJobStarted={handleJobStarted} />
            )}
          </div>
        </main>
      </div>

      <CommandPalette
        open={paletteOpen}
        onOpenChange={setPaletteOpen}
        recents={recents}
        onSelectRecent={handleSelectRecent}
        onNewProject={handleNewProject}
      />
    </div>
  );
}

// ---------------------------------------------------------------------------
// SidebarBottomButton — used by the Settings dialog trigger so it visually
// matches the Collapse button below it. forwardRef because Radix's
// `DialogTrigger asChild` mounts it as the trigger element directly.
// ---------------------------------------------------------------------------

interface SidebarBottomButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement> {
  label: string;
  children: ReactNode;
}

const SidebarBottomButton = forwardRef<
  HTMLButtonElement,
  SidebarBottomButtonProps
>(({ label, className, children, ...props }, ref) => (
  <button
    ref={ref}
    type="button"
    aria-label={label}
    title={label}
    className={cn(
      "flex h-8 items-center gap-2.5 rounded-md px-2 text-text-muted hover:bg-hover hover:text-text",
      "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg",
      className,
    )}
    {...props}
  >
    {children}
  </button>
));
SidebarBottomButton.displayName = "SidebarBottomButton";
