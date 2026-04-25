/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "Inter",
          "InterVariable",
          "-apple-system",
          "BlinkMacSystemFont",
          "SF Pro Text",
          "system-ui",
          "sans-serif",
        ],
        mono: [
          "ui-monospace",
          "SFMono-Regular",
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
        accent: "hsl(262 83% 66%)",
        "accent-hover": "hsl(262 83% 72%)",
        "accent-soft": "hsl(262 83% 66% / 0.14)",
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
          "0%, 100%": { boxShadow: "0 0 0 0 hsl(262 83% 66% / 0.35)" },
          "50%": { boxShadow: "0 0 0 8px hsl(262 83% 66% / 0)" },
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
