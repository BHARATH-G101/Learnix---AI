import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

type Theme = "dark" | "light";
const ThemeContext = createContext<{ theme: Theme; toggle: () => void; setTheme: (t: Theme) => void } | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => {
    const saved = localStorage.getItem("nl-theme") as Theme | null;
    if (saved === "dark" || saved === "light") return saved;
    // No saved choice: follow the device setting (as in the Learnix V 6 design).
    return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  });
  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    localStorage.setItem("nl-theme", theme);
    // While the launch splash is up it owns the status-bar colour; it restores it when it closes.
    if (!document.getElementById("lx-splash")) document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#000000" : "#F5EED9");
  }, [theme]);
  return (
    <ThemeContext.Provider value={{ theme, setTheme, toggle: () => setTheme(theme === "dark" ? "light" : "dark") }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside ThemeProvider");
  return ctx;
}

/** Chart colours that adapt to the theme. */
export function useChartColors() {
  const { theme } = useTheme();
  const dark = theme === "dark";
  return {
    grid: dark ? "rgba(255,255,255,.09)" : "rgba(139,128,95,.18)",
    axis: dark ? "#9A9A9A" : "#8B805F",
    tooltipBg: dark ? "#161616" : "#FFFDF6",
    tooltipBorder: dark ? "rgba(241,210,122,.3)" : "rgba(226,189,85,.45)",
    text: dark ? "#F2F2F2" : "#41381B",
    // Gold family first, then warm earth tones that stay distinguishable from each other.
    series: dark
      ? ["#F1D27A", "#D9973A", "#A9B85A", "#E07B4F", "#8FB39A", "#C98B7B", "#E8CF8A", "#B07A4A"]
      : ["#E2BD55", "#B7791F", "#7F8F33", "#C4693D", "#5F8A6C", "#B9776A", "#D3B064", "#7A5230"],
    primary: dark ? "#F1D27A" : "#D4A82E",
    secondary: dark ? "#D9973A" : "#B7791F",
    tertiary: dark ? "#A9B85A" : "#7F8F33",
    band: dark ? "rgba(241,210,122,.18)" : "rgba(226,189,85,.25)",
  };
}
