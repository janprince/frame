/*
 * Lightweight Cmd+K-style palette. For now it surfaces:
 *   - "New project" (always)
 *   - "Open recent: <filename>" (one per in-session job)
 *
 * Designed to scale: when a future tool wants to register a command it can
 * be added to the `commands` array passed in. The palette intentionally
 * has no fuzzy-search dependency — a substring match is plenty for the
 * scale we're at and keeps the runtime tiny.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { CornerDownLeft, Plus, Search, type LucideIcon } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import type { RecentEntry } from "@/components/sidebar/Sidebar";

export interface PaletteCommand {
  id: string;
  label: string;
  hint?: string;
  /** Lucide icon component, rendered at 14px. */
  icon: LucideIcon;
  run: () => void;
}

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  recents: RecentEntry[];
  onSelectRecent: (id: string) => void;
  onNewProject: () => void;
}

export function CommandPalette({
  open,
  onOpenChange,
  recents,
  onSelectRecent,
  onNewProject,
}: Props) {
  const [query, setQuery] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  // Reset query each time the palette closes so reopening starts fresh.
  useEffect(() => {
    if (!open) setQuery("");
    else queueMicrotask(() => inputRef.current?.focus());
  }, [open]);

  const commands: PaletteCommand[] = useMemo(() => {
    const list: PaletteCommand[] = [
      {
        id: "new",
        label: "New project",
        hint: "Start from a new video",
        icon: Plus,
        run: () => {
          onOpenChange(false);
          onNewProject();
        },
      },
    ];
    for (const r of recents) {
      list.push({
        id: `recent:${r.id}`,
        label: r.label,
        hint: "Open recent",
        icon: Search,
        run: () => {
          onOpenChange(false);
          onSelectRecent(r.id);
        },
      });
    }
    return list;
  }, [recents, onSelectRecent, onNewProject, onOpenChange]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return commands;
    return commands.filter((c) => c.label.toLowerCase().includes(q));
  }, [commands, query]);

  // Keyboard navigation — up/down moves selection, enter runs it.
  const [selected, setSelected] = useState(0);
  useEffect(() => {
    setSelected(0);
  }, [query, open]);

  function handleKey(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelected((s) => Math.min(filtered.length - 1, s + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelected((s) => Math.max(0, s - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      filtered[selected]?.run();
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl rounded-xl border-border bg-panel p-0">
        <DialogTitle className="sr-only">Command palette</DialogTitle>
        <div className="flex items-center gap-2 border-b border-border px-4 py-3">
          <Search className="h-4 w-4 shrink-0 text-text-subtle" strokeWidth={1.6} />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKey}
            placeholder="Search projects, jump to a tool…"
            className="flex-1 bg-transparent text-sm text-text placeholder:text-text-subtle focus:outline-none"
          />
        </div>
        <div className="max-h-80 overflow-y-auto p-1.5">
          {filtered.length === 0 ? (
            <div className="px-4 py-6 text-center text-[13px] text-text-subtle">
              No matches for &ldquo;{query}&rdquo;
            </div>
          ) : (
            filtered.map((cmd, i) => (
              <button
                key={cmd.id}
                type="button"
                onClick={cmd.run}
                onMouseEnter={() => setSelected(i)}
                className={cn(
                  "group flex w-full items-center gap-3 rounded-md px-2.5 py-2 text-left transition-colors",
                  i === selected ? "bg-hover" : "hover:bg-hover/60",
                )}
              >
                <cmd.icon
                  className={cn(
                    "h-3.5 w-3.5 shrink-0",
                    i === selected ? "text-text" : "text-text-subtle",
                  )}
                  strokeWidth={1.6}
                />
                <div className="flex-1 truncate">
                  <div className="truncate text-[13px] text-text">
                    {cmd.label}
                  </div>
                  {cmd.hint && (
                    <div className="truncate text-[11px] text-text-subtle">
                      {cmd.hint}
                    </div>
                  )}
                </div>
                {i === selected && (
                  <CornerDownLeft
                    className="h-3 w-3 text-text-subtle"
                    strokeWidth={1.6}
                  />
                )}
              </button>
            ))
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
