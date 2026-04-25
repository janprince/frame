/*
 * Premium sidebar — three-section nav (Primary / Tools / Recent) with a
 * scalable Tools array and an in-session Recent list. Designed so adding a
 * new top-level tool is a one-line change to the `TOOLS` array; nothing
 * else moves.
 *
 * Visual treatment:
 *   - Lighter than the main canvas, with a subtle top→bottom darken and a
 *     soft top-left ambient highlight to fake macOS NSVisualEffectView
 *     vibrancy without enabling Tauri window transparency.
 *   - Right edge: 1px hairline.
 *
 * Show / hide:
 *   - Owns its width transition only — `open` toggles between 240px and
 *     0px. The toggle button itself lives in `App.tsx` so it can stay put
 *     when the sidebar collapses (Codex / Notion pattern).
 *
 * Layout responsibilities:
 *   - The top inset is `data-tauri-drag-region` so the user can drag the
 *     window from the area surrounding the macOS traffic lights.
 *   - The sidebar itself MUST NOT be a drag region — clicks on its rows
 *     have to register.
 *
 * Iconography is Lucide (outline, ~1.6 stroke, 14–16px). Active state is a
 * soft white tint — never a coloured pill or stripe.
 */
import {
  Plus,
  MagnifyingGlass,
  Scissors,
  TextT,
  type Icon,
} from "@phosphor-icons/react";
import { cn } from "@/lib/utils";
import { TITLEBAR_HEIGHT } from "@/lib/windowChrome";
import type { ReactNode } from "react";

export interface RecentEntry {
  id: string;
  label: string;
  /** ms epoch — used to display "2m ago". */
  startedAt: number;
}

export type ToolId = "clips" | "captions";

interface ToolDef {
  id: ToolId;
  label: string;
  icon: Icon;
  /** "soon" tools render disabled with a small badge. */
  status: "active" | "soon";
}

// One row per top-level tool. Adding a new tool here automatically gives it
// a sidebar item, hover/active states, and keyboard navigation.
const TOOLS: readonly ToolDef[] = [
  { id: "clips", label: "Clip Generator", icon: Scissors, status: "active" },
  { id: "captions", label: "Captions", icon: TextT, status: "soon" },
];

interface SidebarProps {
  open: boolean;
  activeTool: ToolId;
  onSelectTool: (tool: ToolId) => void;
  recents: RecentEntry[];
  /** id of the recent currently being viewed, or null when on the new-clip view. */
  activeRecentId: string | null;
  onSelectRecent: (id: string) => void;
  onNewProject: () => void;
  onSearch: () => void;
  /** Settings trigger — Settings dialog is wired in App.tsx. */
  settingsTrigger: ReactNode;
}

export function Sidebar({
  open,
  activeTool,
  onSelectTool,
  recents,
  activeRecentId,
  onSelectRecent,
  onNewProject,
  onSearch,
  settingsTrigger,
}: SidebarProps) {
  return (
    <aside
      aria-label="Primary navigation"
      aria-hidden={!open}
      style={{
        // Two-layer fake-vibrancy. The radial in the top-left mimics the
        // ambient backlight that NSVisualEffectView produces in real macOS
        // sidebars; the linear underneath provides the lighter base value.
        backgroundImage: [
          "radial-gradient(at 0% 0%, rgb(255 255 255 / 0.05) 0%, transparent 55%)",
          "linear-gradient(180deg, hsl(240 5% 14%) 0%, hsl(240 5% 11%) 100%)",
        ].join(", "),
      }}
      className={cn(
        "relative flex shrink-0 flex-col overflow-hidden border-r border-border/80 transition-[width] duration-200 ease-out",
        open ? "w-60" : "w-0 border-r-0",
      )}
    >
      {/*
        The top inset reserves space for the macOS traffic lights and
        the App-level toggle button that overlays this region. We make it
        a `data-tauri-drag-region` so the user can drag the window from
        empty space here.
      */}
      <div
        data-tauri-drag-region
        className="shrink-0"
        style={{ height: TITLEBAR_HEIGHT }}
      />

      <div className="flex flex-1 flex-col gap-1 overflow-hidden px-2 pb-3 pt-1">
        {/* --- Primary actions ------------------------------------- */}
        <SidebarItem
          icon={Plus}
          label="New project"
          onClick={onNewProject}
          emphasis
        />
        <SidebarItem
          icon={MagnifyingGlass}
          label="Search"
          onClick={onSearch}
          keyHint="⌘K"
        />

        {/* --- Tools --------------------------------------------- */}
        <SidebarSection title="Tools">
          {TOOLS.map((tool) => (
            <SidebarItem
              key={tool.id}
              icon={tool.icon}
              label={tool.label}
              active={tool.status === "active" && activeTool === tool.id}
              disabled={tool.status === "soon"}
              badge={tool.status === "soon" ? "Soon" : undefined}
              onClick={
                tool.status === "active"
                  ? () => onSelectTool(tool.id)
                  : undefined
              }
            />
          ))}
        </SidebarSection>

        {/* --- Recent (in-session) ------------------------------- */}
        {recents.length > 0 && (
          <SidebarSection title="Recent">
            <div className="flex flex-col gap-0.5 overflow-y-auto pr-0.5">
              {recents.map((r) => (
                <RecentItem
                  key={r.id}
                  entry={r}
                  active={activeRecentId === r.id}
                  onClick={() => onSelectRecent(r.id)}
                />
              ))}
            </div>
          </SidebarSection>
        )}

        {/* Spacer pushes Settings to the bottom. */}
        <div className="flex-1" />

        {/* --- Bottom: settings ---------------------------------- */}
        <div className="pt-2">{settingsTrigger}</div>
      </div>
    </aside>
  );
}

// ---------------------------------------------------------------------------
// SidebarItem — the workhorse. Active state is a soft white tint behind
// pure-white text; hover stays at `bg-hover`. Disabled gets a "Soon" badge.
// ---------------------------------------------------------------------------

interface SidebarItemProps {
  icon: Icon;
  label: string;
  active?: boolean;
  disabled?: boolean;
  emphasis?: boolean;
  badge?: string;
  keyHint?: string;
  onClick?: () => void;
}

function SidebarItem({
  icon: ItemIcon,
  label,
  active,
  disabled,
  emphasis,
  badge,
  keyHint,
  onClick,
}: SidebarItemProps) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
      className={cn(
        "group flex h-7 w-full items-center justify-start gap-2 rounded-md px-2 transition-colors",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg",
        active
          ? "bg-accent-soft text-text"
          : disabled
            ? "cursor-not-allowed text-text-subtle"
            : "text-text-muted hover:bg-hover hover:text-text",
        emphasis && !active && !disabled && "text-text",
      )}
    >
      <ItemIcon className="h-3.5 w-3.5 shrink-0 text-current" />
      <span className="flex-1 truncate text-left text-[13px] font-medium">
        {label}
      </span>
      {badge && (
        <span className="rounded-sm bg-border px-1.5 py-px text-[9px] font-semibold uppercase tracking-wider text-text-subtle">
          {badge}
        </span>
      )}
      {keyHint && !badge && (
        <span className="rounded-sm border border-border-strong bg-bg px-1.5 py-px font-mono text-[10px] text-text-subtle">
          {keyHint}
        </span>
      )}
    </button>
  );
}

// ---------------------------------------------------------------------------
// SidebarSection — a labelled group.
// ---------------------------------------------------------------------------

function SidebarSection({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="mt-4 flex flex-col gap-1">
      <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-text-subtle">
        {title}
      </div>
      {children}
    </div>
  );
}

// ---------------------------------------------------------------------------
// RecentItem — denser than SidebarItem (no leading icon), shows filename and
// a relative timestamp. Truncates aggressively because the sidebar is narrow.
// ---------------------------------------------------------------------------

function RecentItem({
  entry,
  active,
  onClick,
}: {
  entry: RecentEntry;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={entry.label}
      className={cn(
        "flex h-6 items-center justify-between gap-2 rounded-md px-2 transition-colors",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg",
        active
          ? "bg-hover text-text"
          : "text-text-muted hover:bg-hover hover:text-text",
      )}
    >
      <span className="flex-1 truncate text-left text-[12px]">
        {entry.label}
      </span>
      <span className="shrink-0 text-[10px] text-text-subtle">
        {relativeTime(entry.startedAt)}
      </span>
    </button>
  );
}

function relativeTime(ts: number): string {
  const s = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h`;
  return `${Math.floor(h / 24)}d`;
}
