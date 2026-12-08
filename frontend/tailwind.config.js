/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: { 950: "#0B1522", 900: "#0E1A2B", 800: "#172638", 700: "#24364B", 600: "#3A4D63", 500: "#5B6D82", 400: "#8395A8", 300: "#AEBBC9", 200: "#D5DDE5", 100: "#E9EDF1", 50: "#F4F6F8" },
        paper: { DEFAULT: "#F5F4F0", deep: "#ECEAE3" },
        signal: { 900: "#06403D", 800: "#085653", 700: "#0B7A75", 600: "#0E918B", 500: "#17A79F", 200: "#B7E3DF", 100: "#DDF2EF", 50: "#EFF8F7" },
        status: { good: "#0aac23", warning: "#fbb315", serious: "#f18a59", critical: "#dc3c3d", goodText: "#006c10" },
        series: { 1: "#257de0", 2: "#f47230", 3: "#00b894", 4: "#f2a600", 5: "#ee7fac", 6: "#008a17" },
      },
      fontFamily: {
        display: ['"Space Grotesk"', "ui-sans-serif", "system-ui", "sans-serif"],
        sans: ['"IBM Plex Sans"', "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ['"IBM Plex Mono"', "ui-monospace", "monospace"],
      },
      boxShadow: {
        base: "0 1px 0 rgba(14,26,43,0.04), 0 1px 2px rgba(14,26,43,0.06)",
        elevated: "0 1px 2px rgba(14,26,43,0.05), 0 4px 12px -2px rgba(14,26,43,0.08), 0 12px 24px -12px rgba(11,122,117,0.10)",
        floating: "0 2px 4px rgba(14,26,43,0.06), 0 12px 28px -6px rgba(14,26,43,0.18), 0 24px 48px -24px rgba(11,122,117,0.22)",
      },
      transitionTimingFunction: { spring: "cubic-bezier(0.34, 1.56, 0.64, 1)", out: "cubic-bezier(0.22, 1, 0.36, 1)" },
      keyframes: {
        pulseDot: { "0%,100%": { transform: "scale(1)", opacity: "1" }, "50%": { transform: "scale(1.6)", opacity: "0.35" } },
        rise: { from: { transform: "translateY(6px)", opacity: "0" }, to: { transform: "translateY(0)", opacity: "1" } },
      },
      animation: { pulseDot: "pulseDot 1.8s ease-in-out infinite", rise: "rise 360ms cubic-bezier(0.22,1,0.36,1) both" },
    },
  },
  plugins: [],
};
