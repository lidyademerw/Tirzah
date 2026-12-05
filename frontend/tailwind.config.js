/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        bg: "var(--bg)",
        surface: "var(--surface)",
        raised: "var(--surface-raised)",
        ink: "var(--text)",
        muted: "var(--text-muted)",
        line: "var(--border)",
        accent: "var(--accent)",
        "accent-ink": "var(--accent-contrast)",
        "accent-soft": "var(--accent-soft)",
        link: "var(--link)",
        paper: "var(--bg)",
        card: "var(--surface-raised)",
        teal: "var(--moss)",
        exit: "var(--text)",
      },
      fontFamily: {
        display: ["Instrument Serif", "Noto Serif Ethiopic", "Nyala", "serif"],
        sans: ["Instrument Sans", "Noto Sans Ethiopic", "Ebrima", "sans-serif"],
      },
      borderRadius: {
        ctl: "12px",
      },
      transitionDuration: {
        theme: "250ms",
      },
    },
  },
  plugins: [],
};
