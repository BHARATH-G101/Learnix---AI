import { Download, Maximize2, Minimize2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { useChartColors, useTheme } from "../lib/theme";
import { ChartLegend, useAxisProps, useTooltipProps } from "./charts";

/* Visuals the assistant can include in an answer:
 *   ```mermaid  -> a diagram (flowchart, mind map, timeline, sequence...) drawn as SVG in the Learnix theme
 *   ```chart    -> JSON data drawn as a bar / line / area / pie chart
 * Both fall back to showing the code if it cannot be drawn. */

type MermaidApi = typeof import("mermaid").default;
let mermaidLoader: Promise<MermaidApi> | null = null;
const loadMermaid = () => (mermaidLoader ??= import("mermaid").then((m) => m.default));
let seq = 0;

function mermaidTheme(dark: boolean) {
  return dark
    ? {
        background: "transparent", fontSize: "14px", fontFamily: "Inter Variable, Segoe UI, Roboto, sans-serif",
        primaryColor: "#2A2110", primaryTextColor: "#F6ECD0", primaryBorderColor: "#E3B930",
        secondaryColor: "#1E1A12", secondaryTextColor: "#F6ECD0", secondaryBorderColor: "#C9A548",
        tertiaryColor: "#161616", tertiaryTextColor: "#F6ECD0", tertiaryBorderColor: "#8B805F",
        lineColor: "#C9A548", textColor: "#F2F2F2", mainBkg: "#2A2110", nodeBorder: "#E3B930",
        clusterBkg: "#14110A", clusterBorder: "#8B805F", edgeLabelBackground: "#161616", titleColor: "#F1D27A",
        noteBkgColor: "#2B2512", noteTextColor: "#F6ECD0", noteBorderColor: "#C9A548",
        actorBkg: "#2A2110", actorBorder: "#E3B930", actorTextColor: "#F6ECD0", signalColor: "#C9A548", signalTextColor: "#F2F2F2",
        cScale0: "#3A2D0C", cScale1: "#4A3810", cScale2: "#2F3A18", cScale3: "#4A2A18", cScale4: "#24352A", cScale5: "#3B2A26",
        cScaleLabel0: "#F6ECD0", cScaleLabel1: "#F6ECD0", cScaleLabel2: "#F6ECD0", cScaleLabel3: "#F6ECD0", cScaleLabel4: "#F6ECD0", cScaleLabel5: "#F6ECD0",
        pie1: "#F1D27A", pie2: "#D9973A", pie3: "#A9B85A", pie4: "#E07B4F", pie5: "#8FB39A", pie6: "#C98B7B",
        pieTitleTextColor: "#F1D27A", pieSectionTextColor: "#1F1606", pieLegendTextColor: "#F2F2F2", pieStrokeColor: "#0A0A0A",
      }
    : {
        background: "transparent", fontSize: "14px", fontFamily: "Inter Variable, Segoe UI, Roboto, sans-serif",
        primaryColor: "#FFF6DA", primaryTextColor: "#41381B", primaryBorderColor: "#C99A16",
        secondaryColor: "#F5EED7", secondaryTextColor: "#41381B", secondaryBorderColor: "#D8AB22",
        tertiaryColor: "#FBF8EE", tertiaryTextColor: "#41381B", tertiaryBorderColor: "#B3A57A",
        lineColor: "#A87808", textColor: "#41381B", mainBkg: "#FFF6DA", nodeBorder: "#C99A16",
        clusterBkg: "#FBF8EE", clusterBorder: "#DCCFA4", edgeLabelBackground: "#FFFDF6", titleColor: "#8B6A0A",
        noteBkgColor: "#FFF1C4", noteTextColor: "#41381B", noteBorderColor: "#D8AB22",
        actorBkg: "#FFF6DA", actorBorder: "#C99A16", actorTextColor: "#41381B", signalColor: "#A87808", signalTextColor: "#41381B",
        cScale0: "#F9E7AF", cScale1: "#F1D27A", cScale2: "#E3EBC4", cScale3: "#F3D2BF", cScale4: "#D3E4D8", cScale5: "#EBD6CF",
        cScaleLabel0: "#41381B", cScaleLabel1: "#41381B", cScaleLabel2: "#41381B", cScaleLabel3: "#41381B", cScaleLabel4: "#41381B", cScaleLabel5: "#41381B",
        pie1: "#E2BD55", pie2: "#B7791F", pie3: "#7F8F33", pie4: "#C4693D", pie5: "#5F8A6C", pie6: "#B9776A",
        pieTitleTextColor: "#41381B", pieSectionTextColor: "#1F1606", pieLegendTextColor: "#41381B", pieStrokeColor: "#FFFDF6",
      };
}

function Fallback({ code, note }: { code: string; note: string }) {
  return (
    <div className="my-2">
      <p className="muted mb-1 text-[11px]">{note}</p>
      <pre><code>{code}</code></pre>
    </div>
  );
}

function Frame({ title, children, onDownload, wide, setWide }:
  { title: string; children: React.ReactNode; onDownload?: () => void; wide?: boolean; setWide?: (v: boolean) => void }) {
  return (
    <figure className="my-3 overflow-hidden rounded-2xl border border-[rgba(195,166,75,.3)] bg-white/40 dark:bg-white/[.03]">
      <figcaption className="flex items-center justify-between gap-2 border-b border-[rgba(195,166,75,.2)] px-3 py-1.5">
        <span className="muted truncate text-[11px] font-semibold uppercase tracking-wider">{title}</span>
        <span className="flex shrink-0 gap-0.5">
          {setWide && (
            <button type="button" onClick={() => setWide(!wide)} className="muted rounded-md p-1 hover:text-brand-600 dark:hover:text-brand-400"
                    aria-label={wide ? "Fit to width" : "Show full size"}>
              {wide ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
            </button>
          )}
          {onDownload && (
            <button type="button" onClick={onDownload} className="muted rounded-md p-1 hover:text-brand-600 dark:hover:text-brand-400" aria-label="Download SVG">
              <Download className="h-3.5 w-3.5" />
            </button>
          )}
        </span>
      </figcaption>
      {children}
    </figure>
  );
}

/** Light clean-up of common model mistakes before drawing. */
function tidyMermaid(src: string) {
  return src
    .replace(/^\s*mermaid\s*\n/i, "")
    .replace(/<br\s*\/?>/gi, " ")
    .replace(/^\s*(classDef|class|style|linkStyle|click)\b.*$/gim, "") // styling/interaction lines: our theme handles looks
    .replace(/^(\s*(?:flowchart|graph))\s+(LR|RL)\b/im, "$1 TD")       // top-down stays readable in a chat bubble / on phones
    .trim();
}

export function MermaidDiagram({ code }: { code: string }) {
  const { theme } = useTheme();
  const [svg, setSvg] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [wide, setWide] = useState(false);
  const src = useMemo(() => tidyMermaid(code), [code]);

  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    loadMermaid()
      .then(async (mermaid) => {
        mermaid.initialize({
          startOnLoad: false, securityLevel: "strict", theme: "base", themeVariables: mermaidTheme(theme === "dark"),
          flowchart: { curve: "basis", htmlLabels: false, padding: 12 }, mindmap: { padding: 12 },
        });
        const ok = await mermaid.parse(src, { suppressErrors: true });
        if (!ok) throw new Error("invalid diagram");
        const id = `lx-mmd-${++seq}`;
        try {
          const out = await mermaid.render(id, src);
          if (!cancelled) setSvg(out.svg);
        } finally {
          document.getElementById(`d${id}`)?.remove(); // mermaid's temporary render node
        }
      })
      .catch(() => { if (!cancelled) setFailed(true); });
    return () => { cancelled = true; };
  }, [src, theme]);

  if (failed) return <Fallback code={src} note="This diagram couldn't be drawn, so here is its source:" />;
  const download = () => {
    if (!svg) return;
    const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: "learnix-diagram.svg" });
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  return (
    <Frame title="Diagram" onDownload={svg ? download : undefined} wide={wide} setWide={svg ? setWide : undefined}>
      {svg ? (
        <div className={wide ? "overflow-x-auto p-3 [&_svg]:h-auto [&_svg]:max-w-none" : "p-3 [&_svg]:mx-auto [&_svg]:h-auto [&_svg]:max-w-full"}
             // mermaid's strict security level sanitises labels and strips scripts before returning this SVG
             dangerouslySetInnerHTML={{ __html: svg }} />
      ) : (
        <div className="h-40 animate-pulse bg-brand-500/5" aria-label="Drawing diagram" />
      )}
    </Frame>
  );
}

type ChartSpec = { type: "bar" | "line" | "area" | "pie"; title?: string; data: Record<string, unknown>[]; unit?: string };

/** Accepts the JSON the model writes, forgiving comments and trailing commas. */
function parseChart(src: string): { spec: ChartSpec; x: string; series: string[] } | null {
  try {
    const json = src.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "").replace(/,\s*([}\]])/g, "$1");
    const raw = JSON.parse(json);
    const type = String(raw.type ?? "bar").toLowerCase();
    if (!["bar", "line", "area", "pie"].includes(type) || !Array.isArray(raw.data) || !raw.data.length) return null;
    const data = (raw.data as Record<string, unknown>[]).slice(0, 60).filter((d) => d && typeof d === "object");
    const keys = Object.keys(data[0] ?? {});
    const x = (["label", "name", "x", "category", "date", "month", "year"].find((k) => keys.includes(k))
      ?? keys.find((k) => typeof data[0][k] === "string")) ?? keys[0];
    const series = keys.filter((k) => k !== x && data.some((d) => typeof d[k] === "number" || (typeof d[k] === "string" && d[k] !== "" && !isNaN(Number(d[k])))));
    if (!x || !series.length) return null;
    const clean = data.map((d) => ({ ...d, [x]: String(d[x] ?? ""), ...Object.fromEntries(series.map((s) => [s, Number(d[s])])) }));
    return { spec: { type: type as ChartSpec["type"], title: raw.title ? String(raw.title) : undefined, data: clean, unit: raw.unit ? String(raw.unit) : undefined },
             x, series: series.slice(0, 6) };
  } catch {
    return null;
  }
}

export function ChatChart({ code }: { code: string }) {
  const parsed = useMemo(() => parseChart(code), [code]);
  const c = useChartColors();
  const axis = useAxisProps();
  const tooltip = useTooltipProps();
  if (!parsed) return <Fallback code={code} note="This chart couldn't be drawn, so here is its data:" />;
  const { spec, x, series } = parsed;
  const fmt = (v: number) => `${spec.unit && spec.unit.length <= 2 ? spec.unit : ""}${v.toLocaleString()}${spec.unit && spec.unit.length > 2 ? " " + spec.unit : ""}`;
  const common = { data: spec.data, margin: { top: 8, right: 8, left: -12, bottom: 0 } };
  const xAxis = <XAxis dataKey={x} {...axis} interval="preserveStartEnd" minTickGap={8} />;
  const yAxis = <YAxis {...axis} width={48} tickFormatter={(v: number) => v.toLocaleString()} />;
  const grid = <CartesianGrid stroke={c.grid} vertical={false} />;
  const tip = <Tooltip {...tooltip} formatter={(v: number) => fmt(v)} />;

  let chart: React.ReactElement;
  if (spec.type === "pie") {
    const s = series[0];
    chart = (
      <PieChart>
        <Pie data={spec.data} dataKey={s} nameKey={x} innerRadius="48%" outerRadius="80%" paddingAngle={2} stroke="none">
          {spec.data.map((_, i) => <Cell key={i} fill={c.series[i % c.series.length]} />)}
        </Pie>
        {tip}
      </PieChart>
    );
  } else if (spec.type === "line") {
    chart = <LineChart {...common}>{grid}{xAxis}{yAxis}{tip}{series.map((s, i) => <Line key={s} type="monotone" dataKey={s} stroke={c.series[i]} strokeWidth={2.5} dot={spec.data.length <= 24} />)}</LineChart>;
  } else if (spec.type === "area") {
    chart = <AreaChart {...common}>{grid}{xAxis}{yAxis}{tip}{series.map((s, i) => <Area key={s} type="monotone" dataKey={s} stroke={c.series[i]} fill={c.series[i]} fillOpacity={0.22} strokeWidth={2} />)}</AreaChart>;
  } else {
    chart = <BarChart {...common}>{grid}{xAxis}{yAxis}{tip}{series.map((s, i) => <Bar key={s} dataKey={s} fill={c.series[i]} radius={[6, 6, 0, 0]} maxBarSize={42} />)}</BarChart>;
  }
  const legend = spec.type === "pie"
    ? spec.data.map((d, i) => ({ label: String(d[x]), color: c.series[i % c.series.length] }))
    : series.length > 1 ? series.map((s, i) => ({ label: s, color: c.series[i] })) : [];
  return (
    <Frame title={spec.title || "Chart"}>
      <div className="px-2 pb-2 pt-3">
        <div className="h-[220px] w-full sm:h-[250px]"><ResponsiveContainer>{chart}</ResponsiveContainer></div>
        {legend.length > 0 && <div className="px-2 pt-2"><ChartLegend items={legend} /></div>}
      </div>
    </Frame>
  );
}
