import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  // Base: tight layout, refined focus ring with bg-coloured offset so it
  // reads cleanly on the dark canvas. `active:translate` adds a subtle
  // press feel without being gimmicky.
  "inline-flex items-center justify-center gap-1.5 rounded-md text-[13px] font-medium transition-[color,background-color,border-color,box-shadow,transform,filter] " +
    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg " +
    "disabled:pointer-events-none disabled:opacity-50 " +
    "active:translate-y-[1px] active:brightness-95",
  {
    variants: {
      variant: {
        // Primary: violet fill. Text is near-bg (dark) for less harsh contrast than pure black.
        default: "bg-accent text-bg hover:bg-accent-hover",
        // Subtle filled — for "Change file" and similar secondary actions.
        secondary:
          "bg-panel-elev text-text border border-border-strong hover:bg-hover",
        // Text-only, no fill. Appears on hover.
        ghost: "text-text-muted hover:bg-hover hover:text-text",
        // Outline over the canvas, no fill.
        outline:
          "border border-border-strong bg-transparent text-text hover:bg-hover",
      },
      size: {
        default: "h-8 px-3.5",
        sm: "h-7 px-2.5 text-[12px]",
        lg: "h-9 px-4",
        icon: "h-8 w-8",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp
        ref={ref}
        className={cn(buttonVariants({ variant, size }), className)}
        {...props}
      />
    );
  },
);
Button.displayName = "Button";
