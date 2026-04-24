import * as React from "react";
import * as RadixProgress from "@radix-ui/react-progress";
import { cn } from "@/lib/utils";

export const Progress = React.forwardRef<
  React.ElementRef<typeof RadixProgress.Root>,
  React.ComponentPropsWithoutRef<typeof RadixProgress.Root>
>(({ className, value = 0, ...props }, ref) => (
  <RadixProgress.Root
    ref={ref}
    className={cn(
      "relative h-1.5 w-full overflow-hidden rounded-full bg-white/10",
      className,
    )}
    {...props}
  >
    <RadixProgress.Indicator
      className="h-full bg-accent transition-transform duration-300"
      style={{ transform: `translateX(-${100 - (value ?? 0) * 100}%)` }}
    />
  </RadixProgress.Root>
));
Progress.displayName = "Progress";
