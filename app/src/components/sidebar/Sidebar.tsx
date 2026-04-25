/*
 * Premium sidebar — three-section nav (Primary / Tools / Recent) with a
 * persistent collapse toggle, scalable Tools array, and an in-session
 * Recent list. Designed so adding a new top-level tool is a one-line
 * change to the `TOOLS` array; nothing else moves.
 *
 * Layout responsibilities:
 *   - Owns its own width transition (w-60 / w-14).
 *   - Does NOT carry `data-tauri-drag-region` — the parent shell's
 *     top strip handles dragging. Buttons in here must remain clickable.
 *
 * Iconography is Lucide (outline, 16px, 1.5 stroke). Active state is a
 * subtle accent-soft fill — never a hard pill or coloured stripe.
 */
import {
  ChevronsLeft,
  ChevronsRight,
  Plus,
  Search,
  Scissors,
  Type,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";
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
  icon: LucideIcon;
  /** "soon" tools render disabled with a small badge. */
  status: "active" | "soon";
}

// One row per top-level tool. Adding a new tool here automatically gives it
// a sidebar item, hover/active states, and keyboard navigation.
const TOOLS: readonly ToolDef[] = [
  { id: "clips", label: "Clip Generator", icon: Scissors, status: "active" },
  { id: "captions", label: "Captions", icon: Type, status: "soon" },
];

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapsed: () => void;
  /** Currently active tool — drives the active-state highlight. */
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
  collapsed,
  onToggleCollapsed,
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
      style={{
        // Faint vertical gradient for depth — softer than a flat panel and
        // pairs naturally with the macOS overlay traffic-light region.
        backgroundImage:
          "linear-gradient(180deg, hsl(240 5% 9% / 0.55) 0%, hsl(240 5% 9% / 0.32) 100%)",
      }}
      className={cn(
        "relative flex shrink-0 flex-col gap-1 border-r border-border/60 px-2 pb-3 pt-2 transition-[width] duration-200 ease-out",
        collapsed ? "w-14" : "w-60",
      )}
    >
      {/* --- Primary actions ---------------------------------------- */}
      <SidebarItem
        icon={Plus}
        label="New project"
        collapsed={collapsed}
        onClick={onNewProject}
        emphasis
      />
      <SidebarItem
        icon={Search}
        label="Search"
        collapsed={collapsed}
        onClick={onSearch}
        keyHint="⌘K"
      />

      {/* --- Tools ------------------------------------------------- */}
      <SidebarSection title="Tools" collapsed={collapsed}>
        {TOOLS.map((tool) => (
          <SidebarItem
            key={tool.id}
            icon={tool.icon}
            label={tool.label}
            collapsed={collapsed}
            active={tool.status === "active" && activeTool === tool.id}
            disabled={tool.status === "soon"}
            badge={tool.status === "soon" ? "Soon" : undefined}
            onClick={
              tool.status === "active" ? () => onSelectTool(tool.id) : undefined
            }
          />
        ))}
      </SidebarSection>

      {/* --- Recent (in-session) ----------------------------------- */}
      {!collapsed && recents.length > 0 && (
        <SidebarSection title="Recent" collapsed={false}>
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

      {/* Spacer */}
      <div className="flex-1" />

      {/* --- Bottom: collapse toggle + settings -------------------- */}
      <div className="flex flex-col gap-1 border-t border-border/60 pt-2">
        <button
          type="button"
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand" : "Collapse"}
          onClick={onToggleCollapsed}
          className={cn(
            "flex h-8 items-center gap-2.5 rounded-md px-2 text-text-subtle hover:bg-hover hover:text-text-muted",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg",
            collapsed ? "justify-center" : "justify-start",
          )}
        >
          {collapsed ? (
            <ChevronsRight className="h-3.5 w-3.5" />
          ) : (
            <ChevronsLeft className="h-3.5 w-3.5" />
          )}
          {!collapsed && (
            <span className="text-[12px] font-medium">Collapse</span>
          )}
        </button>
        {settingsTrigger}
      </div>
    </aside>
  );
}

// ---------------------------------------------------------------------------
// SidebarItem — the workhorse. Active state is a soft white tint behind
// pure-white text; hover stays at `bg-hover`. Disabled gets a "Soon" badge.
// ---------------------------------------------------------------------------

interface SidebarItemProps {
  icon: LucideIcon;
  label: string;
  collapsed: boolean;
  active?: boolean;
  disabled?: boolean;
  emphasis?: boolean;
  badge?: string;
  keyHint?: string;
  onClick?: () => void;
}

function SidebarItem({
  icon: Icon,
  label,
  collapsed,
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
      // Native tooltip — useful when collapsed and harmless when expanded.
      title={collapsed ? label : undefined}
      onClick={onClick}
      disabled={disabled}
      className={cn(
        "group flex h-8 items-center gap-2.5 rounded-md px-2 transition-colors",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg",
        collapsed ? "w-full justify-center" : "w-full justify-start",
        active
          ? "bg-accent-soft text-text"
          : disabled
            ? "cursor-not-allowed text-text-subtle"
            : "text-text-muted hover:bg-hover hover:text-text",
        emphasis && !active && !disabled && "text-text",
      )}
    >
      <Icon
        className={cn("h-4 w-4 shrink-0 text-current")}
        strokeWidth={1.6}
      />
      {!collapsed && (
        <span className="flex-1 truncate text-left text-[13px] font-medium">
          {label}
        </span>
      )}
      {!collapsed && badge && (
        <span className="rounded-sm bg-border px-1.5 py-px text-[9px] font-semibold uppercase tracking-wider text-text-subtle">
          {badge}
        </span>
      )}
      {!collapsed && keyHint && !badge && (
        <span className="rounded-sm border border-border-strong bg-bg px-1.5 py-px font-mono text-[10px] text-text-subtle">
          {keyHint}
        </span>
      )}
    </button>
  );
}

// ---------------------------------------------------------------------------
// SidebarSection — a labelled group. Header hides when collapsed; the items
// underneath stay (so the icons still appear, just unlabelled).
// ---------------------------------------------------------------------------

function SidebarSection({
  title,
  collapsed,
  children,
}: {
  title: string;
  collapsed: boolean;
  children: ReactNode;
}) {
  return (
    <div className={cn("flex flex-col gap-1", collapsed ? "mt-3" : "mt-4")}>
      {!collapsed && (
        <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-text-subtle">
          {title}
        </div>
      )}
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
        "flex h-7 items-center justify-between gap-2 rounded-md px-2 transition-colors",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg",
        active
          ? "bg-hover text-text"
          : "text-text-muted hover:bg-hover hover:text-text",
      )}
    >
      <span className="flex-1 truncate text-left text-[12.5px]">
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
