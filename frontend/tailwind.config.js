/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#0D1117",
        panel: "#131922",
        surface: "#1B2432",
        rule: "#253041",
        ink: "#E6EDF3",
        muted: "#8B949E",
        cobalt: "#3B82F6",
        amber: "#E5A93C",
        emerald: "#10B981",
        crimson: "#F87171",
      },
      fontFamily: {
        sans: ['"IBM Plex Sans"', "system-ui", "sans-serif"],
        mono: ['"IBM Plex Mono"', "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};
