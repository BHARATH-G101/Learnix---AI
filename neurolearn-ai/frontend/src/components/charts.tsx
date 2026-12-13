import type { ReactNode } from "react";
import { useChartColors } from "../lib/theme";

/** Shared recharts tooltip styling. */
export function useTooltipProps() {
  const c = useChartColors();
  return {
    contentStyle: { background: c.tooltipBg, border: `1px solid ${c.tooltipBorder}`, borderRadius: 14, boxShadow: "0 8px 24px rgba(120,90,10,.18)", fontSize: 12, color: c.text },
    labelStyle: { color: c.text, fontWeight: 600 },
    itemStyle: { color: c.text },
    cursor: { fill: "rgba(226,189,85,.10)" },
  };
}

export function useAxisProps() {
  const c = useChartColors();
  return { stroke: c.axis, tick: { fill: c.axis, fontSize: 11 }, tickLine: false, axisLine: false };
}

export function ChartLegend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <div className="flex flex-wrap gap-3 text-xs">
      {items.map((i) => (
        <span key={i.label} className="muted flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full" style={{ background: i.color }} />{i.label}
        </span>
      ))}
    </div>
  );
}

export function ChartBox({ children, height = 260 }: { children: ReactNode; height?: number }) {
  return <div style={{ height }} className="w-full">{children}</div>;
}
