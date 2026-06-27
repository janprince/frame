/*
 * App shell.
 *
 * Layout:
 *   - The sidebar's glassy background extends to the very top of the
 *     window — the macOS traffic lights overlay it. The sidebar's own top
 *     inset reserves space for them.
 *   - The sidebar toggle is *not* inside the sidebar. It's an
 *     absolute-positioned button anchored to the window's top-left, just
 *     to the right of the traffic-light cluster. It stays put whether the
 *     sidebar is open (240px) or fully hidden (0px), matching Codex /
 *     Notion / Mail.app conventions.
 *   - "Collapsed" means *fully hidden* — no narrow rail. To start a new
 *     project or open Settings while the sidebar is hidden, the user opens
 *     the sidebar with the toggle (or Cmd+B).
 *
 * State:
 *   - `jobId`         null on the upload view, set on the processing view
 *   - `recents`       in-session list of started jobs (capped)
 *   - `sidebarOpen`   sidebar visibility, persisted in localStorage
 *   - `paletteOpen`   ⌘K command-palette toggle
 */
import {
  forwardRef,
  useCallback,
  useEffect,
  useState,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { SidebarSimple, Gear } from "@phosphor-icons/react";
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
import { bootstrapSidecarSettings } from "@/lib/secrets";
import {
  SIDEBAR_TOGGLE_LEFT,
  SIDEBAR_TOGGLE_SIZE,
  SIDEBAR_TOGGLE_TOP,
  TITLEBAR_HEIGHT,
} from "@/lib/windowChrome";

const SIDEBAR_OPEN_KEY = "clipforge.sidebar.open";
const RECENTS_MAX = 12;

export default function App() {
  const [jobId, setJobId] = useState<string | null>(null);
  const [recents, setRecents] = useState<RecentEntry[]>([]);
  const [sidebarOpen, setSidebarOpen] = useState<boolean>(() => {
    try {
      const v = localStorage.getItem(SIDEBAR_OPEN_KEY);
      return v === null ? true : v === "1";
    } catch {
      return true;
    }
  });
  const [paletteOpen, setPaletteOpen] = useState(false);

  // Re-push the persisted API key (Keychain) + provider into the freshly
  // started sidecar so the user doesn't re-enter it each launch.
  useEffect(() => {
    void bootstrapSidecarSettings();
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(SIDEBAR_OPEN_KEY, sidebarOpen ? "1" : "0");
    } catch {
      // Private mode / disabled storage — non-fatal.
    }
  }, [sidebarOpen]);

  // Global shortcuts: ⌘K palette, ⌘B sidebar toggle.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const mod = e.metaKey || e.ctrlKey;
      if (mod && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((s) => !s);
      } else if (mod && e.key.toLowerCase() === "b") {
        e.preventDefault();
        setSidebarOpen((s) => !s);
      } else if (e.key === "Escape" && paletteOpen) {
        setPaletteOpen(false);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [paletteOpen]);

  // Push a job into the in-session recents list.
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
    <div className="relative flex h-full bg-bg">
      <Sidebar
        open={sidebarOpen}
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
              <SidebarBottomButton label="Settings">
                <Gear className="h-3.5 w-3.5" />
                <span className="text-[13px] font-medium">Settings</span>
              </SidebarBottomButton>
            }
          />
        }
      />

      <main className="flex min-w-0 flex-1 flex-col bg-bg">
        {/*
          Main-column drag strip — same height as the sidebar's top inset so
          everything aligns. This is where the toggle button sits visually,
          but the button itself is absolute-positioned at the App-level so
          it stays put when the sidebar opens/closes.
        */}
        <div
          data-tauri-drag-region
          className="shrink-0"
          style={{ height: TITLEBAR_HEIGHT }}
        />
        <div className="flex-1 overflow-y-auto">
          {jobId ? (
            <ProcessingPage jobId={jobId} onNew={() => setJobId(null)} />
          ) : (
            <UploadPage onJobStarted={handleJobStarted} />
          )}
        </div>
      </main>

      {/*
        Floating sidebar toggle — anchored to the window's top-left, just
        right of the traffic-light cluster. The button's center sits on the
        same y-axis as the macOS traffic lights, so it
        reads as "part of the title bar" without being one.
      */}
      <button
        type="button"
        aria-label={sidebarOpen ? "Hide sidebar" : "Show sidebar"}
        title={sidebarOpen ? "Hide sidebar  ⌘B" : "Show sidebar  ⌘B"}
        onClick={() => setSidebarOpen((s) => !s)}
        className={cn(
          "absolute z-30 flex items-center justify-center rounded-md text-text-muted",
          "hover:bg-hover hover:text-text",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg",
          sidebarOpen && "text-text-muted",
        )}
        style={{
          left: SIDEBAR_TOGGLE_LEFT,
          top: SIDEBAR_TOGGLE_TOP,
          width: SIDEBAR_TOGGLE_SIZE,
          height: SIDEBAR_TOGGLE_SIZE,
        }}
      >
        <SidebarSimple className="h-3.5 w-3.5" />
      </button>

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
// SidebarBottomButton — Settings trigger at the bottom of the sidebar.
// forwardRef because Radix's `DialogTrigger asChild` mounts it as the
// trigger element directly.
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
      "flex h-7 w-full items-center gap-2 rounded-md px-2 text-text-muted hover:bg-hover hover:text-text",
      "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg",
      className,
    )}
    {...props}
  >
    {children}
  </button>
));
SidebarBottomButton.displayName = "SidebarBottomButton";
