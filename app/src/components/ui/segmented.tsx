import { cn } from "@/lib/utils";

export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
  hint?: string;
}

interface Props<T extends string> {
  value: T;
  options: readonly SegmentedOption<T>[];
  onChange: (next: T) => void;
  size?: "sm" | "md";
  className?: string;
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  size = "md",
  className,
}: Props<T>) {
  return (
    <div
      role="radiogroup"
      className={cn(
        "inline-flex w-full rounded-lg border border-border bg-black/20 p-0.5",
        className,
      )}
    >
      {options.map((opt) => {
        const selected = opt.value === value;
        return (
          <button
            key={opt.value}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onChange(opt.value)}
            title={opt.hint}
            className={cn(
              "flex-1 rounded-md font-medium transition-colors",
              size === "md" ? "px-3 py-1.5 text-sm" : "px-2 py-1 text-xs",
              selected
                ? "bg-white/10 text-white shadow-sm"
                : "text-white/55 hover:text-white/80",
            )}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
