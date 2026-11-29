import type { Config } from "tailwindcss";

const v = (name: string) => `var(--${name})`;
const hsl = (name: string) => `hsl(var(--${name}))`;

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    container: { center: true, padding: "1.5rem", screens: { "2xl": "1280px" } },
    extend: {
      colors: {
        bg: v("bg"),
        surface: v("surface"),
        "surface-2": v("surface-2"),
        line: v("line"),
        ink: { DEFAULT: v("ink"), 2: v("ink-2"), 3: v("ink-3") },
        brand: { DEFAULT: v("brand"), soft: v("brand-soft") },
        flag: { DEFAULT: v("flag"), ink: v("flag-ink"), soft: v("flag-soft") },
        ok: { DEFAULT: v("ok"), soft: v("ok-soft") },
        error: { DEFAULT: v("error"), soft: v("error-soft") },
        // shadcn semantic names
        border: hsl("border"),
        input: hsl("input"),
        ring: hsl("ring"),
        background: hsl("background"),
        foreground: hsl("foreground"),
        primary: { DEFAULT: hsl("primary"), foreground: hsl("primary-foreground") },
        secondary: { DEFAULT: hsl("secondary"), foreground: hsl("secondary-foreground") },
        muted: { DEFAULT: hsl("muted"), foreground: hsl("muted-foreground") },
        accent: { DEFAULT: hsl("accent"), foreground: hsl("accent-foreground") },
        destructive: { DEFAULT: hsl("destructive"), foreground: hsl("destructive-foreground") },
        popover: { DEFAULT: hsl("popover"), foreground: hsl("popover-foreground") },
        card: { DEFAULT: hsl("card"), foreground: hsl("card-foreground") },
      },
      fontFamily: {
        sans: ["var(--font-geist-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-geist-mono)", "ui-monospace", "monospace"],
      },
      fontSize: {
        display: ["48px", { lineHeight: "56px", fontWeight: "600" }],
        h1: ["30px", { lineHeight: "36px", fontWeight: "600" }],
        h2: ["22px", { lineHeight: "28px", fontWeight: "600" }],
        h3: ["17px", { lineHeight: "24px", fontWeight: "600" }],
        body: ["15px", { lineHeight: "24px" }],
        small: ["13px", { lineHeight: "20px" }],
      },
      borderRadius: {
        card: "14px",
        lg: "14px",
        md: "10px",
        sm: "8px",
      },
      boxShadow: {
        rest: "0 1px 2px rgba(16,24,40,.06)",
        raised: "0 8px 24px rgba(16,24,40,.08)",
      },
      maxWidth: { page: "1280px" },
    },
  },
  plugins: [require("tailwindcss-animate")],
};
export default config;
