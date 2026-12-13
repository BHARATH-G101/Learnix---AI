import { Activity, BookOpen, BrainCircuit, FileDown, FileText, LineChart, Sparkles, Table } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button, Card, PageHeader } from "../components/ui";
import { api, download } from "../lib/api";
import { timeAgo } from "../lib/format";
import { useAsync } from "../lib/hooks";
import { errMsg, useToast } from "../lib/toast";
import type { MLModel, PredictionRun } from "../lib/types";
import { Select } from "../components/Select";

export default function Reports() {
  const toast = useToast();
  const models = useAsync(() => api.get<MLModel[]>("/ml/models"), []);
  const runs = useAsync(() => api.get<PredictionRun[]>("/ml/predictions?limit=100"), []);
  const [modelId, setModelId] = useState("");
  const [runId, setRunId] = useState("");
  const [busy, setBusy] = useState("");

  const get = async (key: string, path: string, format: "pdf" | "csv") => {
    setBusy(`${key}-${format}`);
    try { await download(`${path}${path.includes("?") ? "&" : "?"}format=${format}`); toast.success("Report downloaded"); }
    catch (e) { toast.error("Report failed", errMsg(e)); } finally { setBusy(""); }
  };
  const actions = (key: string, path: string | null) => (
    <div className="mt-4 flex gap-2">
      <Button loading={busy === `${key}-pdf`} disabled={!path || !!busy} icon={FileText} onClick={() => path && void get(key, path, "pdf")}>PDF</Button>
      <Button variant="secondary" loading={busy === `${key}-csv`} disabled={!path || !!busy} icon={Table} onClick={() => path && void get(key, path, "csv")}>CSV</Button>
    </div>
  );
  const ready = (models.data ?? []).filter((m) => m.status === "ready");

  return (
    <div>
      <PageHeader icon={FileDown} title="Reports" description="Generate PDF and CSV reports from live data. Every figure is computed from what is stored in the system at download time." />
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-3 [&>*]:min-w-0">
        <ReportCard icon={BookOpen} title="Knowledge base" text="All documents with status, category, word and chunk counts, plus category distribution.">
          {actions("kb", "/reports/knowledge")}
        </ReportCard>
        <ReportCard icon={Sparkles} title="NLP analysis history" text="Saved analyses with detected topic, sentiment, keywords and entity counts.">
          {actions("nlp", "/reports/nlp")}
        </ReportCard>
        <ReportCard icon={Activity} title="Learning activity" text="Chronological log of acquisition, analysis, training and prediction events.">
          {actions("act", "/reports/activity")}
        </ReportCard>
        <ReportCard icon={BrainCircuit} title="Model performance" text="Held-out evaluation metrics for one model, or a comparison of all trained models.">
          <Select className="input mt-4" value={modelId} onChange={(e) => setModelId(e.target.value)}>
            <option value="">All models (comparison)</option>
            {ready.map((m) => <option key={m.id} value={m.id}>#{m.id} · {m.name}</option>)}
          </Select>
          {actions("models", modelId ? `/reports/models?model_id=${modelId}` : "/reports/models")}
        </ReportCard>
        <ReportCard icon={LineChart} title="Prediction results" text="Inputs, predictions and confidence or interval for a stored prediction or forecast run.">
          <Select className="input mt-4" value={runId} onChange={(e) => setRunId(e.target.value)}>
            <option value="">{runs.data?.length ? "Select a run" : "No prediction runs yet"}</option>
            {runs.data?.map((r) => <option key={r.id} value={r.id}>Run #{r.id} · model #{r.model_id} · {r.input_rows} rows · {timeAgo(r.created_at)}</option>)}
          </Select>
          {actions("pred", runId ? `/reports/predictions/${runId}` : null)}
        </ReportCard>
      </div>
    </div>
  );
}

function ReportCard({ icon, title, text, children }: { icon: typeof FileText; title: string; text: string; children: ReactNode }) {
  return (
    <Card icon={icon} title={title}>
      <p className="muted text-sm">{text}</p>
      {children}
    </Card>
  );
}
