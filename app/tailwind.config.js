/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      // Apple system stack — SF Pro Text on macOS, falls through to BlinkMac
      // and system-ui everywhere else. No bundled webfont; SF renders best
      // when the OS supplies it directly.
      fontFamily: {
        sans: [
          "-apple-system",
          "BlinkMacSystemFont",
          "SF Pro Text",
          "SF Pro",
          "system-ui",
          "Helvetica Neue",
          "sans-serif",
        ],
        mono: [
          "ui-monospace",
          "SF Mono",
          "Menlo",
          "monospace",
        ],
      },
      colors: {
        bg: "hsl(240 6% 6%)",
        panel: "hsl(240 5% 9%)",
        "panel-elev": "hsl(240 5% 12%)",
        border: "hsl(240 4% 16%)",
        "border-strong": "hsl(240 4% 24%)",
        hover: "rgb(255 255 255 / 0.04)",
        text: "hsl(0 0% 98%)",
        "text-muted": "hsl(240 5% 65%)",
        "text-subtle": "hsl(240 5% 45%)",
        // "accent" is a misnomer now — kept only so existing class names
        // resolve. The palette is monochrome: primary actions use a near-
        // white fill, "selected" surfaces use a light white tint.
        accent: "hsl(0 0% 92%)",
        "accent-hover": "hsl(0 0% 100%)",
        "accent-soft": "rgb(255 255 255 / 0.07)",
        success: "hsl(152 60% 50%)",
        error: "hsl(358 75% 60%)",
      },
      boxShadow: {
        sm: "0 1px 2px rgb(0 0 0 / 0.4)",
        md: "0 4px 16px -4px rgb(0 0 0 / 0.5)",
        lg: "0 16px 48px -12px rgb(0 0 0 / 0.6)",
      },
      borderRadius: {
        sm: "6px",
        md: "10px",
        lg: "14px",
        xl: "20px",
      },
      keyframes: {
        shimmer: {
          "0%": { backgroundPosition: "-200% 0" },
          "100%": { backgroundPosition: "200% 0" },
        },
        pulseHalo: {
          // Neutral halo — same effect, just monochrome.
          "0%, 100%": { boxShadow: "0 0 0 0 rgb(255 255 255 / 0.18)" },
          "50%": { boxShadow: "0 0 0 8px rgb(255 255 255 / 0)" },
        },
      },
      animation: {
        shimmer: "shimmer 1.8s linear infinite",
        "pulse-halo": "pulseHalo 1.8s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
