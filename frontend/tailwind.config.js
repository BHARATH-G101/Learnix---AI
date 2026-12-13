/** @type {import('tailwindcss').Config} */
// Learnix palette (from the V 6 design): cream + light gold in light mode, pure black + gold in dark mode.
// Token names are kept (brand/violet/cyan/navy/slate) so every component picks up the new colours.
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        // Dark-mode surfaces: neutral black/greys (was navy blue)
        navy: {
          50: "#F2F2F2", 100: "#E6E6E6", 200: "#D0D0D0", 300: "#B0B0B0", 400: "#9A9A9A",
          500: "#4A4A4A", 600: "#2E2E2E", 700: "#222222", 800: "#161616", 900: "#101010", 950: "#000000",
        },
        // Light-mode neutrals: warm cream and brown ink (was cool slate)
        slate: {
          50: "#FBF8EE", 100: "#F5EED9", 200: "#ECE2C2", 300: "#DCCFA4", 400: "#B3A57A",
          500: "#8B805F", 600: "#6B6145", 700: "#554C30", 800: "#41381B", 900: "#2B2512", 950: "#1F1606",
        },
        // Primary accent: the logo's light gold
        brand: { 300: "#F9E7AF", 400: "#F1D27A", 500: "#E2BD55", 600: "#B8860B", 700: "#8B6A0A" },
        // Secondary accents stay warm so the UI reads as one gold family
        violet: { 400: "#E0A961", 500: "#C98A2E", 600: "#A06A1C" },
        cyan: { 400: "#E8CF8A", 500: "#C9A548" },
        ink: "#1F1606",
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans Variable"', '"Plus Jakarta Sans"', '"Segoe UI"', "Roboto", "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "Consolas", "monospace"],
      },
      borderRadius: { glass: "26px" },
      boxShadow: {
        glow: "0 6px 16px rgba(236,203,98,.45)",
        card: "0 12px 32px rgba(195,166,75,.16), inset 0 1px 0 rgba(255,255,255,.55)",
        soft: "0 4px 14px rgba(195,166,75,.18)",
      },
      backgroundImage: {
        "brand-gradient": "linear-gradient(135deg, #FBEAB0 0%, #ECCB62 100%)",
        "mesh": "radial-gradient(900px 600px at 85% 105%, #F9E6AF, transparent 70%), radial-gradient(700px 500px at 0% 0%, #FCFAF3, transparent 70%), linear-gradient(135deg, #F9F5E8, #F5EED7 55%, #F8F3E3)",
      },
      keyframes: {
        shimmer: { "100%": { transform: "translateX(100%)" } },
        pulseDot: { "0%,100%": { opacity: 1 }, "50%": { opacity: 0.35 } },
      },
      animation: { shimmer: "shimmer 1.6s infinite", pulseDot: "pulseDot 1.4s ease-in-out infinite" },
    },
  },
  plugins: [],
};
