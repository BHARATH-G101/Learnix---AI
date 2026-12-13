import clsx from "clsx";
import { AlertTriangle, BookPlus, BrainCircuit, FileCheck2, PencilLine, RefreshCw, Sparkles, TrendingUp, XCircle } from "lucide-react";
import { timeAgo } from "../lib/format";
import type { Activity, Health } from "../lib/types";
import { Badge } from "./ui";

export const ACTIVITY_META: Record<string, { icon: typeof BookPlus; label: string; color: string }> = {
  knowledge_acquired: { icon: BookPlus, label: "Knowledge acquired", color: "text-brand-600 dark:text-brand-400 bg-brand-500/10" },
  document_processed: { icon: FileCheck2, label: "Document processed", color: "text-cyan-500 bg-cyan-500/10" },
  nlp_analysis: { icon: Sparkles, label: "NLP analysis", color: "text-violet-500 bg-violet-500/10" },
  model_trained: { icon: BrainCircuit, label: "Model training", color: "text-emerald-500 bg-emerald-500/10" },
  knowledge_updated: { icon: PencilLine, label: "Knowledge update", color: "text-amber-500 bg-amber-500/10" },
  prediction: { icon: TrendingUp, label: "Prediction", color: "text-pink-500 bg-pink-500/10" },
  reindex: { icon: RefreshCw, label: "Re-index", color: "text-sky-500 bg-sky-500/10" },
  error: { icon: XCircle, label: "Error", color: "text-rose-500 bg-rose-500/10" },
};

export function ActivityItem({ a, compact }: { a: Activity; compact?: boolean }) {
  const meta = ACTIVITY_META[a.type] ?? ACTIVITY_META.knowledge_acquired;
  const Icon = a.level === "warning" ? AlertTriangle : meta.icon;
  return (
    <div className="flex gap-3 py-3">
      <span className={clsx("grid h-10 w-10 shrink-0 place-items-center rounded-[13px]",
        a.level === "error" || a.type === "error" ? "bg-rose-500/15 text-rose-500"
          : a.level === "warning" ? "bg-amber-500/15 text-amber-600 dark:text-amber-400" : "gold-tile")}>
        <Icon className="h-4 w-4" />
      </span>
      <div className="min-w-0 flex-1">
        <p className={clsx("text-sm", compact && "line-clamp-2")}>{a.message}</p>
        <div className="mt-1 flex items-center gap-2">
          <span className="muted text-xs">{timeAgo(a.created_at)}</span>
          {!compact && <Badge tone={a.level === "error" ? "red" : a.level === "warning" ? "amber" : "gray"}>{meta.label}</Badge>}
        </div>
      </div>
    </div>
  );
}

export function HealthPanel({ h }: { h: Health }) {
  const rows: { label: string; value: string; ok: boolean | null; note?: string }[] = [
    { label: "API & database", value: `${h.database.dialect}`, ok: h.database.ok },
    { label: "Vector search", value: h.database.vector_search, ok: true },
    { label: "Embeddings", value: `${h.embeddings.name} (${h.embeddings.dimension}d)`, ok: true,
      note: h.embeddings.semantic ? "Neural semantic embeddings" : "Lexical hashing embeddings - install sentence-transformers for semantic search" },
    { label: "Answer engine", value: h.llm.generative ? `${h.llm.active[0].toUpperCase()}${h.llm.active.slice(1)} · ${h.llm.model.split("/").pop()}` : "Built-in (no AI keys)", ok: h.llm.generative ? true : null,
      note: h.llm.generative ? undefined : "Add GROQ_API_KEYS or GEMINI_API_KEYS in .env for generative answers" },
    { label: "NER engine", value: h.ner_engine, ok: true },
    { label: "Processing queue", value: `${h.queue.processing} document(s)`, ok: true },
    { label: "Errors (24h)", value: String(h.errors_24h), ok: h.errors_24h === 0 ? true : null },
    { label: "Disk free", value: `${h.disk.free_gb} / ${h.disk.total_gb} GB`, ok: h.disk.free_gb > 1 },
  ];
  return (
    <div className="divide-y divide-slate-100 dark:divide-white/5">
      {rows.map((r) => (
        <div key={r.label} className="py-2.5">
          <div className="flex items-center gap-2.5">
            <span className={clsx("h-2 w-2 shrink-0 rounded-full", r.ok === true ? "bg-emerald-500" : r.ok === false ? "bg-rose-500" : "bg-amber-500")} />
            <p className="shrink-0 text-sm">{r.label}</p>
            <p className="muted ml-auto min-w-0 truncate text-right text-xs font-medium" title={r.value}>{r.value}</p>
          </div>
          {r.note && <p className="muted mt-0.5 pl-[18px] text-[11px] leading-snug">{r.note}</p>}
        </div>
      ))}
    </div>
  );
}
