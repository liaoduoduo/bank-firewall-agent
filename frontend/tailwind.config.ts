import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        border: "hsl(214.3 31.8% 91%)",
        input: "hsl(214.3 31.8% 91%)",
        ring: "hsl(221 70% 48%)",
        background: "hsl(210 40% 98%)",
        foreground: "hsl(215 28% 17%)",
        primary: {
          DEFAULT: "hsl(221 70% 38%)",
          foreground: "hsl(210 40% 98%)",
        },
        secondary: {
          DEFAULT: "hsl(210 40% 94%)",
          foreground: "hsl(215 28% 17%)",
        },
        destructive: {
          DEFAULT: "hsl(0 72% 45%)",
          foreground: "hsl(210 40% 98%)",
        },
        muted: {
          DEFAULT: "hsl(210 40% 94%)",
          foreground: "hsl(215 16% 45%)",
        },
        accent: {
          DEFAULT: "hsl(211 65% 95%)",
          foreground: "hsl(221 70% 38%)",
        },
        card: {
          DEFAULT: "hsl(0 0% 100%)",
          foreground: "hsl(215 28% 17%)",
        },
      },
      borderRadius: {
        lg: "0.5rem",
        md: "calc(0.5rem - 2px)",
        sm: "calc(0.5rem - 4px)",
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};
export default config;
