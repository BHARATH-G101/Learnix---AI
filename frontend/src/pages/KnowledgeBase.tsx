import clsx from "clsx";
import { BookOpen, Filter, History, Pencil, Search, Sparkles, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { Badge, Button, Card, EmptyState, ErrorBox, Field, Modal, PageHeader, Skeleton, Tabs } from "../components/ui";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDate, timeAgo } from "../lib/format";
import { useAsync, useDebounced } from "../lib/hooks";
import { errMsg, useToast } from "../lib/toast";
import type { Entry, Source } from "../lib/types";
import { Select } from "../components/Select";

const PAGE = 20;

export default function KnowledgeBase() {
  const [params, setParams] = useSearchParams();
  const { can } = useAuth();
  const toast = useToast();
  const [mode, setMode] = useState<"browse" | "semantic">(params.get("semantic") ? "semantic" : "browse");
  const [q, setQ] = useState("");
  const dq = useDebounced(q, 300);
  const [category, setCategory] = useState("");
  const [sort, setSort] = useState("newest");
  const [page, setPage] = useState(0);
  const [semQ, setSemQ] = useState(params.get("semantic") ?? "");
  const [semResults, setSemResults] = useState<Source[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [view, setView] = useState<Entry | null>(null);
  const [edit, setEdit] = useState<Entry | null>(null);
  const [form, setForm] = useState({ title: "", content: "", category: "" });
  const [saving, setSaving] = useState(false);

  const cats = useAsync(() => api.get<{ name: string; count: number }[]>("/knowledge/categories"), []);
  const list = useAsync(() => api.get<{ total: number; items: Entry[] }>(
    `/knowledge${qs({ q: dq, category, sort, limit: PAGE, offset: page * PAGE })}`), [dq, category, sort, page]);

  useEffect(() => setPage(0), [dq, category, sort]);

  const runSemantic = async (query: string) => {
    if (query.trim().length < 2) return;
    setSearching(true);
    try {
      const r = await api.post<{ results: Source[] }>("/knowledge/search", { query: query.trim(), top_k: 12, category: category || null });
      setSemResults(r.results);
    } catch (e) { toast.error("Search failed", errMsg(e)); } finally { setSearching(false); }
  };

  useEffect(() => {
    const s = params.get("semantic");
    if (s) { setMode("semantic"); setSemQ(s); void runSemantic(s); }
    const entry = params.get("entry");
    if (entry) void openEntry(Number(entry));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params]);

  const openEntry = async (id: number) => {
    try { setView(await api.get<Entry>(`/knowledge/${id}`)); } catch (e) { toast.error("Entry not found", errMsg(e)); }
  };
  const startEdit = (e: Entry) => { setView(null); setEdit(e); setForm({ title: e.title, content: e.content, category: e.category ?? "General" }); };
  const save = async () => {
    if (!edit) return;
    if (form.title.trim().length < 2 || form.content.trim().length < 3) { toast.warning("Title and content are required"); return; }
    setSaving(true);
    try {
      const body: Record<string, string> = {};
      if (form.title !== edit.title) body.title = form.title;
      if (form.content !== edit.content) body.content = form.content;
      if (form.category !== (edit.category ?? "General")) body.category = form.category;
      if (!Object.keys(body).length) { setEdit(null); return; }
      const r = await api.patch<Entry>(`/knowledge/${edit.id}`, body);
      toast.success("Knowledge updated", `Now at version ${r.version}${body.content ? " - re-embedded and re-indexed" : ""}.`);
      setEdit(null);
      void list.reload(true); void cats.reload(true);
    } catch (e) { toast.error("Update failed", errMsg(e)); } finally { setSaving(false); }
  };
  const remove = async (e: Entry) => {
    if (!confirm(`Delete knowledge entry "${e.title}"?`)) return;
    try { await api.del(`/knowledge/${e.id}`); toast.success("Entry deleted"); setView(null); void list.reload(true); void cats.reload(true); }
    catch (err) { toast.error("Delete failed", errMsg(err)); }
  };

  const onSemantic = (e: FormEvent) => { e.preventDefault(); setParams(semQ ? { semantic: semQ } : {}); void runSemantic(semQ); };
  const pages = list.data ? Math.ceil(list.data.total / PAGE) : 0;

  return (
    <div>
      <PageHeader icon={BookOpen} title="Knowledge Base" description="Everything Learnix AI has learned - browse, search by keyword or meaning, categorise and edit."
                  actions={<Tabs value={mode} onChange={setMode} tabs={[{ id: "browse", label: "Browse & keyword", icon: Filter }, { id: "semantic", label: "Semantic search", icon: Sparkles }]} />} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[240px_minmax(0,1fr)] [&>*]:min-w-0">
        <Card title="Categories" className="h-fit">
          <div className="space-y-1">
            <button onClick={() => setCategory("")} className={clsx("flex w-full items-center justify-between rounded-lg px-3 py-2 text-sm transition", !category ? "bg-brand-500/10 font-semibold text-brand-600 dark:text-brand-400" : "hover:bg-slate-100 dark:hover:bg-white/5")}>
              All knowledge <span className="muted text-xs">{cats.data?.reduce((a, c) => a + c.count, 0)}</span>
            </button>
            {cats.data?.filter((c) => c.count > 0).map((c) => (
              <button key={c.name} onClick={() => setCategory(c.name)}
                      className={clsx("flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm transition", category === c.name ? "bg-brand-500/10 font-semibold text-brand-600 dark:text-brand-400" : "hover:bg-slate-100 dark:hover:bg-white/5")}>
                <span className="truncate">{c.name}</span><span className="muted text-xs">{c.count}</span>
              </button>
            ))}
          </div>
        </Card>

        <div className="min-w-0">
          {mode === "browse" ? (
            <Card>
              <div className="mb-4 flex flex-col gap-2 sm:flex-row">
                <div className="relative flex-1">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input className="input pl-9" placeholder="Keyword search in titles and content..." value={q} onChange={(e) => setQ(e.target.value)} aria-label="Keyword search" />
                </div>
                <Select className="input sm:!w-44" value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort">
                  <option value="newest">Newest first</option><option value="oldest">Oldest first</option>
                  <option value="updated">Recently updated</option><option value="title">Title A-Z</option>
                </Select>
              </div>
              {list.error && <ErrorBox message={list.error} onRetry={() => void list.reload()} />}
              {list.loading && !list.data ? <div className="space-y-2">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-20" />)}</div>
                : list.data?.items.length ? (
                  <>
                    <p className="muted mb-2 text-xs">{list.data.total} entries</p>
                    <div className="divide-y divide-slate-100 dark:divide-white/5">
                      {list.data.items.map((e) => (
                        <button key={e.id} onClick={() => void openEntry(e.id)} className="group block w-full py-3 text-left">
                          <div className="flex items-start justify-between gap-3">
                            <p className="font-semibold group-hover:text-brand-500">{e.title}</p>
                            <span className="muted shrink-0 text-xs">{timeAgo(e.created_at)}</span>
                          </div>
                          <p className="muted mt-1 line-clamp-2 text-sm">{e.content}</p>
                          <div className="mt-2 flex flex-wrap items-center gap-1.5">
                            <Badge tone="purple">{e.category ?? "General"}</Badge>
                            <Badge>{e.source_type?.toUpperCase()}</Badge>
                            {e.version > 1 && <Badge tone="amber"><History className="h-3 w-3" />v{e.version}</Badge>}
                            {e.keywords.slice(0, 4).map((k) => <span key={k} className="muted text-xs">#{k}</span>)}
                          </div>
                        </button>
                      ))}
                    </div>
                    {pages > 1 && (
                      <div className="mt-4 flex items-center justify-between">
                        <button className="btn-secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
                        <span className="muted text-sm">Page {page + 1} of {pages}</span>
                        <button className="btn-secondary" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</button>
                      </div>
                    )}
                  </>
                ) : <EmptyState icon={BookOpen} title={q || category ? "No matching entries" : "No knowledge yet"} description={q ? "Try other keywords or use semantic search." : "Add documents in Knowledge Acquisition."} />}
            </Card>
          ) : (
            <Card>
              <form onSubmit={onSemantic} className="mb-4 flex gap-2">
                <div className="relative flex-1">
                  <Sparkles className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-brand-600 dark:text-brand-400" />
                  <input className="input pl-9" placeholder="Describe what you're looking for in plain language..." value={semQ} onChange={(e) => setSemQ(e.target.value)} aria-label="Semantic search" />
                </div>
                <Button type="submit" loading={searching} icon={Search}>Search</Button>
              </form>
              {semResults === null ? <EmptyState icon={Sparkles} title="Search by meaning" description="Results are ranked by vector similarity combined with keyword overlap." />
                : semResults.length ? (
                  <div className="space-y-3">
                    {semResults.map((r) => (
                      <button key={r.entry_id ?? r.rank} onClick={() => { if (r.entry_id != null) void openEntry(r.entry_id); }} className="block w-full rounded-xl border border-slate-200 p-4 text-left transition hover:border-brand-500/50 dark:border-white/5">
                        <div className="flex items-center justify-between gap-3">
                          <p className="font-semibold">{r.title}</p>
                          <div className="flex items-center gap-2">
                            <div className="hidden h-1.5 w-24 overflow-hidden rounded-full bg-slate-200 dark:bg-white/10 sm:block"><div className="h-full bg-brand-gradient" style={{ width: `${Math.max(4, Math.min(100, r.score * 100))}%` }} /></div>
                            <Badge tone="blue">{(r.score * 100).toFixed(0)}%</Badge>
                          </div>
                        </div>
                        <p className="muted mt-1 line-clamp-3 text-sm">{r.excerpt}</p>
                        <p className="muted mt-2 text-[11px]">{r.category} · vector {r.vector_score.toFixed(2)} · keyword {r.keyword_score.toFixed(2)}</p>
                      </button>
                    ))}
                  </div>
                ) : <EmptyState icon={Search} title="No results" description="Nothing in the knowledge base matches that query yet." />}
            </Card>
          )}
        </div>
      </div>

      <Modal open={!!view} onClose={() => { setView(null); if (params.get("entry")) setParams({}); }} title={view?.title ?? ""} wide
             footer={view && can("analyst") ? <>
               <Button variant="danger" icon={Trash2} onClick={() => void remove(view)}>Delete</Button>
               <Button icon={Pencil} onClick={() => startEdit(view)}>Edit</Button></> : undefined}>
        {view && (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Badge tone="purple">{view.category}</Badge><Badge>{view.source_type?.toUpperCase()}</Badge>
              <Badge tone="amber"><History className="h-3 w-3" />version {view.version}</Badge><Badge tone="cyan">{view.embedding_model}</Badge>
            </div>
            <p className="whitespace-pre-wrap text-sm leading-relaxed">{view.content}</p>
            <div className="grid gap-3 rounded-xl bg-slate-50 p-3 text-xs dark:bg-white/[.03] sm:grid-cols-3">
              <div><p className="muted">Source document</p><p className="font-medium">{view.document_title}</p></div>
              <div><p className="muted">Acquired</p><p className="font-medium">{formatDate(view.created_at, true)}</p></div>
              <div><p className="muted">Last updated</p><p className="font-medium">{formatDate(view.updated_at, true)}</p></div>
            </div>
            {view.keywords.length > 0 && <div className="flex flex-wrap gap-1.5">{view.keywords.map((k) => <Badge key={k} tone="blue">#{k}</Badge>)}</div>}
          </div>
        )}
      </Modal>

      <Modal open={!!edit} onClose={() => setEdit(null)} title="Edit knowledge entry" wide
             footer={<><button className="btn-secondary" onClick={() => setEdit(null)}>Cancel</button><Button loading={saving} onClick={() => void save()}>Save changes</Button></>}>
        <div className="space-y-4">
          <Field label="Title"><input className="input" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} maxLength={300} /></Field>
          <Field label="Category">
            <Select className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
              {cats.data?.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
            </Select>
          </Field>
          <Field label="Content" hint="Changing content re-computes the embedding and keywords so search stays accurate.">
            <textarea className="input min-h-[240px]" value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} />
          </Field>
        </div>
      </Modal>
    </div>
  );
}
