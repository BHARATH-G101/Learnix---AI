import clsx from "clsx";
import { motion } from "framer-motion";
import { Braces, CheckCircle2, Database, Eye, FileText, FileUp, Layers, RefreshCw, ScanText, Sparkles, Trash2, Type, UploadCloud } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, PageHeader, Spinner, StatusBadge, Tabs } from "../components/ui";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { bytes, timeAgo } from "../lib/format";
import { useAsync, useInterval } from "../lib/hooks";
import { errMsg, useToast } from "../lib/toast";
import type { Doc } from "../lib/types";
import { Select } from "../components/Select";

const STEPS = [
  { icon: FileUp, label: "Accept", text: "Validate type, size & content" },
  { icon: ScanText, label: "Extract & clean", text: "Text from PDF/DOCX/TXT/CSV/JSON" },
  { icon: Sparkles, label: "NLP", text: "Summary, keywords, entities, topic" },
  { icon: Layers, label: "Chunk", text: "Sentence-aware chunks with overlap" },
  { icon: Braces, label: "Embed", text: "Vector embeddings per chunk" },
  { icon: Database, label: "Store & index", text: "De-duplicate, persist, index" },
];
const ACTIVE = ["pending", "extracting", "analyzing", "embedding"];
const ACCEPT = ".pdf,.docx,.txt,.md,.csv,.json,.xlsx,.xlsm,.xls,.pptx,.svg,.html,.htm,.xml,.tsv,.log,.yaml,.yml,.rtf,.tex,.sql,.py,.js,.ts,.java,.c,.cpp,.cs,.go,.php,.rb";

export default function Acquisition() {
  const { can } = useAuth();
  const toast = useToast();
  const [tab, setTab] = useState<"files" | "text">("files");
  const [files, setFiles] = useState<File[]>([]);
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState(false);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [detail, setDetail] = useState<Doc | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const docs = useAsync(() => api.get<{ total: number; items: Doc[] }>(`/documents${qs({ status: statusFilter, limit: 200 })}`), [statusFilter]);
  const processing = docs.data?.items.some((d) => ACTIVE.includes(d.status));
  useInterval(() => void docs.reload(true), processing ? 1500 : null);

  const addFiles = (list: FileList | null) => {
    if (!list) return;
    const ok = Array.from(list).filter((f) => ACCEPT.split(",").some((ext) => f.name.toLowerCase().endsWith(ext)));
    if (ok.length < list.length) toast.warning("Some files were skipped", "Supported: PDF, DOCX, TXT, MD, CSV, JSON");
    setFiles((prev) => [...prev, ...ok].slice(0, 20));
  };
  const onDrop = (e: DragEvent) => { e.preventDefault(); setDrag(false); addFiles(e.dataTransfer.files); };

  const upload = async () => {
    if (!files.length) return;
    setBusy(true);
    try {
      const fd = new FormData();
      files.forEach((f) => fd.append("files", f));
      const r = await api.upload<{ accepted: Doc[]; rejected: { filename: string; error: string }[] }>("/acquisition/upload", fd);
      toast.success(`${r.accepted.length} file(s) queued for learning`, "Processing runs in the background - watch the status below.");
      r.rejected.forEach((x) => toast.error(`Rejected ${x.filename}`, x.error));
      setFiles([]);
      void docs.reload(true);
    } catch (e) { toast.error("Upload failed", errMsg(e)); } finally { setBusy(false); }
  };

  const submitText = async () => {
    if (title.trim().length < 2 || content.trim().length < 10) {
      toast.warning("Add a title and at least 10 characters of content");
      return;
    }
    setBusy(true);
    try {
      await api.post("/acquisition/text", { title: title.trim(), content });
      toast.success("Knowledge submitted", "It will be searchable in a few seconds.");
      setTitle(""); setContent("");
      void docs.reload(true);
    } catch (e) { toast.error("Could not add knowledge", errMsg(e)); } finally { setBusy(false); }
  };

  const openDetail = async (d: Doc) => {
    try { setDetail(await api.get<Doc>(`/documents/${d.id}`)); } catch (e) { toast.error("Could not load document", errMsg(e)); }
  };
  const reprocess = async (d: Doc) => {
    try { await api.post(`/documents/${d.id}/reprocess`); toast.info(`Re-processing "${d.title}"`); void docs.reload(true); }
    catch (e) { toast.error("Re-process failed", errMsg(e)); }
  };
  const remove = async (d: Doc) => {
    if (!confirm(`Delete "${d.title}" and all knowledge learned from it?`)) return;
    try { await api.del(`/documents/${d.id}`); toast.success("Document deleted"); setDetail(null); void docs.reload(true); }
    catch (e) { toast.error("Delete failed", errMsg(e)); }
  };

  return (
    <div>
      <PageHeader icon={UploadCloud} title="Knowledge Acquisition"
                  description="Teach Learnix AI new information. Every source is extracted, analysed, embedded and indexed so the assistant can use it immediately." />

      <Card className="mb-6" title="Acquisition pipeline" subtitle="What happens to each new piece of knowledge">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          {STEPS.map((s, i) => (
            <motion.div key={s.label} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05 }}
                        className="relative rounded-xl border border-slate-200 p-3 dark:border-white/5">
              <span className="absolute right-3 top-3 text-[10px] font-bold text-slate-300 dark:text-navy-600">0{i + 1}</span>
              <s.icon className="h-5 w-5 text-brand-600 dark:text-brand-400" />
              <p className="mt-2 text-sm font-semibold">{s.label}</p>
              <p className="muted text-xs">{s.text}</p>
            </motion.div>
          ))}
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-5 [&>*]:min-w-0">
        <Card className="xl:col-span-2" title="Add knowledge"
              action={<Tabs value={tab} onChange={setTab} tabs={[{ id: "files", label: "Files", icon: FileUp }, { id: "text", label: "Text", icon: Type }]} />}>
          {!can("analyst") ? (
            <ErrorBox message="Your role (viewer) can browse knowledge but cannot add new knowledge. Ask an administrator for analyst access." />
          ) : tab === "files" ? (
            <div>
              <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={onDrop}
                   onClick={() => inputRef.current?.click()} role="button" tabIndex={0}
                   onKeyDown={(e) => e.key === "Enter" && inputRef.current?.click()}
                   className={clsx("flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition",
                     drag ? "border-brand-500 bg-brand-500/5" : "border-slate-300 hover:border-brand-500/60 dark:border-white/10")}>
                <span className="grid h-12 w-12 place-items-center rounded-2xl gold-tile"><UploadCloud className="h-6 w-6" /></span>
                <p className="mt-3 text-sm font-semibold">Drop files here or click to browse</p>
                <p className="muted mt-1 text-xs">PDF · Word · Excel · PowerPoint · CSV · TXT · JSON · SVG · HTML · code — up to 20 files, 25 MB each</p>
                <input ref={inputRef} type="file" multiple accept={ACCEPT} className="hidden" onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
              </div>
              {files.length > 0 && (
                <div className="mt-4 space-y-2">
                  {files.map((f, i) => (
                    <div key={i} className="flex items-center gap-3 rounded-xl border border-slate-200 px-3 py-2 dark:border-white/5">
                      <FileText className="h-4 w-4 text-brand-600 dark:text-brand-400" />
                      <span className="min-w-0 flex-1 truncate text-sm">{f.name}</span>
                      <span className="muted text-xs">{bytes(f.size)}</span>
                      <button className="muted hover:text-rose-500" onClick={() => setFiles(files.filter((_, j) => j !== i))} aria-label={`Remove ${f.name}`}><Trash2 className="h-4 w-4" /></button>
                    </div>
                  ))}
                  <Button className="w-full" loading={busy} icon={UploadCloud} onClick={() => void upload()}>Upload & learn {files.length} file(s)</Button>
                </div>
              )}
              <p className="muted mt-4 text-xs">CSV and JSON datasets are converted into factual statements (schema, statistics and records) so they can be searched and cited. To train ML models on a dataset, use <b>Machine Learning</b>.</p>
            </div>
          ) : (
            <div className="space-y-4">
              <Field label="Title"><input className="input" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} placeholder="e.g. Q3 product launch notes" /></Field>
              <Field label="Content" hint={`${content.trim().split(/\s+/).filter(Boolean).length} words`}>
                <textarea className="input min-h-[220px]" value={content} onChange={(e) => setContent(e.target.value)} placeholder="Paste or type the knowledge you want Learnix AI to learn..." />
              </Field>
              <Button className="w-full" loading={busy} icon={CheckCircle2} onClick={() => void submitText()}>Learn this text</Button>
            </div>
          )}
        </Card>

        <Card className="xl:col-span-3" title="Sources" subtitle={docs.data ? `${docs.data.total} documents` : undefined}
              action={
                <Select className="input !w-auto !py-1.5 text-xs" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Filter by status">
                  <option value="">All statuses</option>
                  {["completed", "failed", "duplicate", "pending"].map((s) => <option key={s} value={s}>{s}</option>)}
                </Select>
              }>
          {docs.error && <ErrorBox message={docs.error} onRetry={() => void docs.reload()} />}
          {docs.loading && !docs.data ? <Spinner /> : docs.data?.items.length ? (
            <div className="max-h-[560px] space-y-2 overflow-y-auto pr-1">
              {docs.data.items.map((d) => (
                <motion.div layout key={d.id} className="flex items-center gap-3 rounded-xl border border-slate-200 p-3 transition hover:border-brand-500/40 dark:border-white/5">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-slate-100 text-[10px] font-bold uppercase text-slate-500 dark:bg-white/5 dark:text-navy-200">{d.source_type}</span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold">{d.title}</p>
                    <p className="muted truncate text-xs">
                      {d.status === "completed" ? `${d.chunk_count} entries · ${d.word_count.toLocaleString()} words · ${d.category ?? "General"}` + (d.duplicate_chunks ? ` · ${d.duplicate_chunks} duplicate chunks skipped` : "")
                        : d.error ?? `${bytes(d.size_bytes)} · ${timeAgo(d.created_at)}`}
                    </p>
                  </div>
                  <StatusBadge status={d.status} />
                  <div className="flex gap-0.5">
                    <button className="btn-ghost !p-2" onClick={() => void openDetail(d)} aria-label="View details"><Eye className="h-4 w-4" /></button>
                    {can("analyst") && <button className="btn-ghost !p-2" onClick={() => void reprocess(d)} disabled={ACTIVE.includes(d.status)} aria-label="Re-process"><RefreshCw className="h-4 w-4" /></button>}
                    {can("analyst") && <button className="btn-ghost !p-2 hover:!text-rose-500" onClick={() => void remove(d)} aria-label="Delete"><Trash2 className="h-4 w-4" /></button>}
                  </div>
                </motion.div>
              ))}
            </div>
          ) : <EmptyState icon={FileText} title="No sources yet" description="Upload a document or add text to begin. Try the files in the samples/knowledge folder." />}
        </Card>
      </div>

      <Modal open={!!detail} onClose={() => setDetail(null)} title={detail?.title ?? ""} wide>
        {detail && (
          <div className="space-y-5">
            <div className="flex flex-wrap gap-2">
              <StatusBadge status={detail.status} /><Badge tone="blue">{detail.source_type.toUpperCase()}</Badge>
              {detail.category && <Badge tone="purple">{detail.category}</Badge>}
              <Badge>{detail.word_count.toLocaleString()} words</Badge><Badge>{detail.chunk_count} entries</Badge>
              {detail.duplicate_chunks > 0 && <Badge tone="amber">{detail.duplicate_chunks} duplicate chunks skipped</Badge>}
            </div>
            {detail.error && <ErrorBox message={detail.error} />}
            {detail.summary && <div><p className="label">Automatic summary</p><p className="text-sm leading-relaxed">{detail.summary}</p></div>}
            {detail.keywords.length > 0 && <div><p className="label">Keywords</p><div className="flex flex-wrap gap-1.5">{detail.keywords.map((k) => <Badge key={k.keyword} tone="blue">{k.keyword}</Badge>)}</div></div>}
            {detail.entities.length > 0 && <div><p className="label">Named entities</p><div className="flex flex-wrap gap-1.5">{detail.entities.slice(0, 30).map((e, i) => <Badge key={i} tone="cyan">{e.text} <span className="opacity-60">{e.label}</span></Badge>)}</div></div>}
            {detail.entries && detail.entries.length > 0 && (
              <div><p className="label">Knowledge entries</p>
                <div className="space-y-2">{detail.entries.map((e) => (
                  <div key={e.id} className="rounded-xl border border-slate-200 p-3 text-sm dark:border-white/5">
                    <div className="mb-1 flex items-center gap-2"><span className="font-semibold">#{e.chunk_index + 1}</span><Badge tone="purple">{e.category}</Badge></div>
                    <p className="muted line-clamp-3 text-xs">{e.content}</p>
                  </div>))}
                </div>
              </div>
            )}
            <p className="muted text-xs">Acquired {timeAgo(detail.created_at)}{detail.processed_at ? ` · processed ${timeAgo(detail.processed_at)}` : ""}</p>
          </div>
        )}
      </Modal>
    </div>
  );
}
