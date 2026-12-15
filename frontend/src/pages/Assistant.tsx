import { createPortal } from "react-dom";
import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, Bot, Check, Download, FileDown, Gem, ImagePlus, Wand2, Zap, CheckCircle2, ChevronDown, FileText, History, Loader2, MessageSquarePlus, PanelLeft, Paperclip, Pencil, Send, Sparkles, ThumbsDown, ThumbsUp, Trash2, User, X } from "lucide-react";
import { useEffect, useRef, useState, type ClipboardEvent, type DragEvent, type FormEvent, type KeyboardEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Markdown } from "../components/Markdown";
import { LogoMark } from "../components/Logo";
import { Badge, EmptyState, Modal, Spinner } from "../components/ui";
import { api, download, tokenStore } from "../lib/api";
import { timeAgo } from "../lib/format";
import { useAsync } from "../lib/hooks";
import { errMsg, useToast } from "../lib/toast";
import type { ChatFile, ChatMessage, Conversation, Doc } from "../lib/types";
import { useAuth } from "../lib/auth";
import { Select } from "../components/Select";

// Anything readable can be attached (documents, spreadsheets, slides, images, SVG, code...); the server decides.
const KB_TYPES = ".pdf,.docx,.txt,.md,.csv,.json,.xlsx,.xlsm,.xls,.pptx,.svg,.html,.htm,.xml,.tsv,.log,.yaml,.yml,.rtf,.tex,.sql,.py,.js,.ts,.java,.c,.cpp,.cs,.go,.php,.rb".split(","); // types the knowledge base can also learn from
const isImageName = (n: string) => /\.(png|jpe?g|webp|gif|bmp|tiff?|heic|heif)$/i.test(n);
const fmtSize = (b: number) => (b < 1024 ? `${b} B` : b < 1048576 ? `${Math.round(b / 1024)} KB` : `${(b / 1048576).toFixed(1)} MB`);

const SUGGESTIONS = [
  "Summarise what the knowledge base says about machine learning evaluation",
  "What are the password and MFA requirements?",
  "What are the main challenges of renewable energy?",
  "Which factors increase customer churn?",
];

function SourceList({ m, highlight }: { m: ChatMessage; highlight: number | null }) {
  const [open, setOpen] = useState(false);
  useEffect(() => { if (highlight) setOpen(true); }, [highlight]);
  if (!m.sources.length) return null;
  return (
    <div className="mt-2">
      <button onClick={() => setOpen(!open)} className="muted flex items-center gap-1 text-[11px] font-semibold hover:text-brand-600 dark:hover:text-brand-400">
        <FileText className="h-3 w-3" /> {m.sources.length} source{m.sources.length > 1 ? "s" : ""}
        <ChevronDown className={clsx("h-3 w-3 transition", open && "rotate-180")} />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
            <div className="mt-2 grid gap-2 md:grid-cols-2">
              {m.sources.map((s) => (
                <Link to={s.attachment ? "#" : `/knowledge?entry=${s.entry_id}`} key={`${s.rank}-${s.entry_id ?? "f"}`}
                      onClick={(e) => { if (s.attachment) e.preventDefault(); }}
                      className={clsx("rounded-xl border p-3 text-left transition hover:border-brand-500/50", s.attachment && "cursor-default",
                        highlight === s.rank ? "border-brand-500 bg-brand-500/5" : "border-slate-200 dark:border-white/10")}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex min-w-0 items-center gap-1.5 text-xs font-semibold">
                      <span className="grid h-4 w-4 shrink-0 place-items-center rounded bg-brand-500/15 text-[10px] text-brand-600 dark:text-brand-400">{s.rank}</span>
                      <span className="truncate">{s.title}</span>
                    </span>
                    {s.attachment ? <Badge tone="purple">attached file</Badge> : <Badge tone="blue">{Math.round(s.score * 100)}% match</Badge>}
                  </div>
                  <p className="muted mt-1.5 line-clamp-3 text-xs">{s.excerpt}</p>
                </Link>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/** "groq:openai/gpt-oss-120b" -> "Groq · gpt-oss-120b"; extractive modes -> "Built-in". Full label stays in the tooltip. */
type ChatMode = "auto" | "fast" | "quality" | "image";
const MODES: { id: ChatMode; label: string; hint: string; icon: typeof Zap }[] = [
  { id: "auto", label: "Auto", hint: "Picks the best route for each message", icon: Wand2 },
  { id: "fast", label: "Fast", hint: "Quick answers - Groq first", icon: Zap },
  { id: "quality", label: "Best", hint: "Detailed, higher-quality answers - Gemini first", icon: Gem },
  { id: "image", label: "Image", hint: "Create a picture from your description - needs a paid Gemini key", icon: ImagePlus },
];

/** An attached or generated picture, fetched with the user's sign-in (img tags can't send it themselves). */
function AuthImage({ id, alt, className }: { id: number; alt: string; className?: string }) {
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let url: string | null = null;
    let off = false;
    const token = tokenStore.get();
    fetch(`/api/chat/attachments/${id}/image`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
      .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
      .then((b) => { if (!off) { url = URL.createObjectURL(b); setSrc(url); } })
      .catch(() => { if (!off) setFailed(true); });
    return () => { off = true; if (url) URL.revokeObjectURL(url); };
  }, [id]);
  if (failed) return <div className={clsx("grid place-items-center bg-slate-200/50 text-xs dark:bg-white/5", className)}>Image unavailable</div>;
  if (!src) return <div className={clsx("animate-pulse bg-brand-500/10", className)} />;
  return <img src={src} alt={alt} className={className} />;
}

function shortMode(mode: string) {
  if (mode.startsWith("extractive")) return "Built-in";
  if (mode.startsWith("gemini-image")) return "Gemini · image";
  if (mode.startsWith("image")) return "Image";
  const [provider, model = ""] = mode.split(/:(.*)/s);
  const name = { groq: "Groq", gemini: "Gemini", anthropic: "Claude", ollama: "Ollama" }[provider] ?? provider;
  const m = model.split("/").pop() ?? "";
  return m ? `${name} · ${m}` : name;
}

function MessageBubble({ m, onFeedback, askedFor, pendingLabel }:
  { m: ChatMessage; onFeedback: (id: number, r: 1 | -1) => void; askedFor?: string; pendingLabel?: string }) {
  const [pdfBusy, setPdfBusy] = useState(false);
  const toast = useToast();
  const getPdf = async () => {
    setPdfBusy(true);
    try { await download(`/chat/messages/${m.id}/pdf`); }
    catch (e) { toast.error("PDF download failed", errMsg(e)); }
    finally { setPdfBusy(false); }
  };
  const generated = (m.attachments ?? []).filter((f) => f.image);
  const wantsPdf = !!askedFor && /\bpdf\b/i.test(askedFor);
  const [cite, setCite] = useState<number | null>(null);
  const isUser = m.role === "user";
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className={clsx("flex gap-3", isUser && "flex-row-reverse")}>
      <span className={clsx("grid h-8 w-8 shrink-0 place-items-center rounded-full", isUser ? "bg-slate-200 dark:bg-navy-700" : "")}>
        {isUser ? <User className="h-4 w-4" /> : <LogoMark size={32} />}
      </span>
      <div className={clsx("max-w-[85%] min-w-0", isUser && "text-right")}>
        {isUser && !!m.attachments?.length && (
          <div className="mb-1.5 flex flex-wrap justify-end gap-1.5">
            {m.attachments.map((f) => (
              <span key={f.id} className="inline-flex max-w-full items-center gap-1.5 rounded-xl border border-white/80 bg-[#FBF8EE] py-1 pl-1 pr-2.5 text-left text-xs shadow-soft dark:border-white/10 dark:bg-[#141414]">
                {f.image ? <AuthImage id={f.id} alt={f.filename} className="h-7 w-7 shrink-0 rounded-lg object-cover" /> : (
                  <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-brand-500/15 text-[9px] font-bold uppercase text-brand-700 dark:text-brand-400">
                    {f.kind.slice(0, 4)}</span>
                )}
                <span className="flex min-w-0 flex-col leading-tight">
                  <span className="max-w-[170px] truncate font-medium">{f.filename}</span>
                  <span className="muted text-[10px]">{fmtSize(f.size_bytes)}</span>
                </span>
              </span>
            ))}
          </div>
        )}
        <div className={clsx("inline-block rounded-2xl px-4 py-3 text-left text-sm leading-relaxed",
          isUser ? "rounded-tr-sm bg-brand-gradient text-ink shadow-glow" : "glass rounded-tl-sm")}>
          {m.pending ? (
            <span className="flex items-center gap-1.5 py-1" aria-label="Thinking">
              {[0, 1, 2].map((i) => <motion.span key={i} className="h-2 w-2 rounded-full bg-brand-500"
                                                  animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1.1, delay: i * 0.18 }} />)}
              <span className="muted ml-2 text-xs">{pendingLabel ?? "Searching knowledge base..."}</span>
            </span>
          ) : isUser ? <p className="whitespace-pre-wrap">{m.content}</p> : (
            <>
              {generated.map((f) => (
                <div key={f.id} className="group relative mb-2 overflow-hidden rounded-xl">
                  <AuthImage id={f.id} alt={m.content} className="block max-h-[420px] w-full rounded-xl object-contain" />
                  <button type="button" onClick={() => void download(`/chat/attachments/${f.id}/image`).catch(() => undefined)}
                          className="absolute right-2 top-2 grid h-8 w-8 place-items-center rounded-full bg-black/55 text-white backdrop-blur transition hover:bg-black/75"
                          aria-label="Download image"><Download className="h-4 w-4" /></button>
                </div>
              ))}
              <Markdown text={m.content} onCite={setCite} />
            </>
          )}
        </div>
        {!isUser && !m.pending && (
          <>
            {wantsPdf && m.id > 0 && (
              <button type="button" onClick={() => void getPdf()} disabled={pdfBusy}
                      className="mt-2 flex w-full max-w-xs items-center gap-3 rounded-xl border border-brand-500/40 bg-brand-500/10 px-3 py-2.5 text-left transition hover:bg-brand-500/20 disabled:opacity-60">
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-brand-500/20 text-brand-700 dark:text-brand-400">
                  {pdfBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileDown className="h-4 w-4" />}</span>
                <span className="min-w-0"><span className="block text-sm font-semibold">Download PDF</span>
                  <span className="muted block truncate text-[11px]">This answer as a formatted document</span></span>
              </button>
            )}
            <SourceList m={m} highlight={cite} />
            <div className="mt-1 flex items-center gap-1.5 text-[10px] leading-none">
              {m.mode && (
                <span title={m.mode} className="muted inline-flex min-w-0 items-center gap-1 rounded-full bg-slate-200/60 px-1.5 py-0.5 dark:bg-white/[.06]">
                  <Sparkles className="h-2.5 w-2.5 shrink-0" /><span className="max-w-[130px] truncate">{shortMode(m.mode)}</span>
                </span>
              )}
              <span className="muted">{timeAgo(m.created_at)}</span>
              <div className="ml-auto flex">
                {m.id > 0 && (
                  <button onClick={() => void getPdf()} aria-label="Download as PDF" title="Download as PDF" disabled={pdfBusy}
                          className="muted rounded-md p-1 transition hover:bg-brand-500/10 hover:text-brand-600 dark:hover:text-brand-400">
                    {pdfBusy ? <Loader2 className="h-3 w-3 animate-spin" /> : <FileDown className="h-3 w-3" />}</button>
                )}
                <button onClick={() => onFeedback(m.id, 1)} aria-label="Helpful"
                        className={clsx("rounded-md p-1 transition hover:bg-emerald-500/10", m.feedback === 1 ? "text-emerald-500" : "muted")}><ThumbsUp className="h-3 w-3" /></button>
                <button onClick={() => onFeedback(m.id, -1)} aria-label="Not helpful"
                        className={clsx("rounded-md p-1 transition hover:bg-rose-500/10", m.feedback === -1 ? "text-rose-500" : "muted")}><ThumbsDown className="h-3 w-3" /></button>
              </div>
            </div>
          </>
        )}
      </div>
    </motion.div>
  );
}

function useIsPhone() {
  const q = "(max-width: 1023px)";
  const [m, setM] = useState(() => typeof window !== "undefined" && window.matchMedia(q).matches);
  useEffect(() => {
    const mq = window.matchMedia(q);
    const on = () => setM(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return m;
}

export default function Assistant() {
  const isPhone = useIsPhone();
  const { conversationId } = useParams();
  const convId = conversationId ? Number(conversationId) : null;
  const navigate = useNavigate();
  const toast = useToast();
  const convs = useAsync(() => api.get<Conversation[]>("/chat/conversations"), []);
  const cats = useAsync(() => api.get<{ name: string; count: number }[]>("/knowledge/categories"), []);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loadingConv, setLoadingConv] = useState(false);
  const [input, setInput] = useState("");
  // Files attached to the next message (like ChatGPT / Claude): read right away and used for the answer.
  // "Save to knowledge" optionally also adds one to the knowledge base (analysts and admins).
  const { user } = useAuth();
  const canSaveToKb = user?.role !== "viewer";
  const fileRef = useRef<HTMLInputElement>(null);
  type Att = { key: string; file: File; status: "reading" | "ready" | "failed"; meta?: ChatFile; error?: string; kb?: "saving" | "saved"; preview?: string };
  const [atts, setAtts] = useState<Att[]>([]);
  const [dragging, setDragging] = useState(false);
  const attach = async (list: FileList | File[] | null) => {
    const files = Array.from(list ?? []);
    const room = 5 - atts.length;
    if (files.length > room) toast.error("Up to 5 files per message");
    const add = files.slice(0, Math.max(0, room)).map((file) => ({
      key: `${file.name}-${file.size}-${Math.random()}`, file, status: "reading" as const,
      preview: isImageName(file.name) ? URL.createObjectURL(file) : undefined,
    }));
    if (!add.length) return;
    setAtts((prev) => [...prev, ...add]);
    await Promise.all(add.map(async (a) => {
      try {
        const fd = new FormData();
        fd.append("files", a.file);
        const r = await api.upload<{ accepted: ChatFile[]; rejected: { filename: string; error: string }[] }>("/chat/attachments", fd);
        const meta = r.accepted[0];
        setAtts((prev) => prev.map((x) => x.key !== a.key ? x : meta ? { ...x, status: "ready", meta }
          : { ...x, status: "failed", error: r.rejected[0]?.error ?? "Could not read this file" }));
      } catch (e) {
        setAtts((prev) => prev.map((x) => (x.key === a.key ? { ...x, status: "failed", error: errMsg(e) } : x)));
      }
    }));
  };
  const saveToKb = async (a: Att) => {
    setAtts((prev) => prev.map((x) => (x.key === a.key ? { ...x, kb: "saving" } : x)));
    try {
      const fd = new FormData();
      fd.append("files", a.file);
      const r = await api.upload<{ accepted: Doc[]; rejected: { filename: string; error: string }[] }>("/acquisition/upload", fd);
      if (r.rejected.length) throw new Error(r.rejected[0].error);
      setAtts((prev) => prev.map((x) => (x.key === a.key ? { ...x, kb: "saved" } : x)));
      toast.success("Added to the knowledge base", `${a.file.name} is being learned and will be searchable everywhere.`);
    } catch (e) {
      setAtts((prev) => prev.map((x) => (x.key === a.key ? { ...x, kb: undefined } : x)));
      toast.error("Could not add to the knowledge base", errMsg(e));
    }
  };
  const reading = atts.some((a) => a.status === "reading");
  const readyFiles = atts.filter((a) => a.status === "ready" && a.meta).map((a) => a.meta as ChatFile);
  const [category, setCategory] = useState("");
  // Which AI answers the next message; remembered on this device.
  const [mode, setModeState] = useState<ChatMode>(() => (localStorage.getItem("lx-chat-mode") as ChatMode) || "auto");
  const setMode = (m: ChatMode) => { setModeState(m); localStorage.setItem("lx-chat-mode", m); };
  const [modeOpen, setModeOpen] = useState(false);
  const [lastMode, setLastMode] = useState<ChatMode>("auto");
  const [sending, setSending] = useState(false);
  const [showList, setShowList] = useState(true);
  const [historyOpen, setHistoryOpen] = useState(false);
  useEffect(() => { setHistoryOpen(false); }, [convId]);
  const [rename, setRename] = useState<Conversation | null>(null);
  const [renameTitle, setRenameTitle] = useState("");
  const endRef = useRef<HTMLDivElement>(null);
  const skipLoad = useRef(false);

  useEffect(() => {
    if (skipLoad.current) { skipLoad.current = false; return; }
    if (!convId) { setMessages([]); return; }
    setLoadingConv(true);
    api.get<Conversation>(`/chat/conversations/${convId}`)
      .then((c) => setMessages(c.messages ?? []))
      .catch((e) => { toast.error("Could not open conversation", errMsg(e)); navigate("/assistant"); })
      .finally(() => setLoadingConv(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [convId]);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages]);

  const send = async (text: string) => {
    const files = readyFiles;
    const msg = text.trim() || (files.length ? "Please read the attached file" + (files.length > 1 ? "s" : "") + " and summarise the key points." : "");
    if (!msg || sending || reading) return;
    setInput("");
    const sentAtts = atts;
    setAtts([]);
    setSending(true);
    setLastMode(mode === "auto" && /^\s*(please\s+)?(generate|create|make|draw|design|paint|render|illustrate|sketch)\b.*\b(image|picture|photo|illustration|logo|drawing|poster|wallpaper|icon|art|banner)/i.test(msg) ? "image" : mode);
    const now = new Date().toISOString();
    setMessages((m) => [...m, { id: -Date.now(), role: "user", content: msg, sources: [], mode: null, feedback: null, attachments: files, created_at: now },
                             { id: -Date.now() - 1, role: "assistant", content: "", sources: [], mode: null, feedback: null, created_at: now, pending: true }]);
    try {
      const r = await api.post<{ conversation: Conversation; message: ChatMessage }>("/chat/message",
        { message: msg, conversation_id: convId, category: category || null, attachment_ids: files.map((f) => f.id),
          mode: mode === "image" && files.length ? "auto" : mode });
      setMessages((m) => [...m.slice(0, -2), { ...m[m.length - 2] }, r.message]);
      if (!convId) { skipLoad.current = true; navigate(`/assistant/${r.conversation.id}`, { replace: true }); }
      void convs.reload(true);
    } catch (e) {
      setMessages((m) => m.slice(0, -2));
      setInput(text);
      setAtts(sentAtts);
      toast.error("The assistant could not answer", errMsg(e));
    } finally {
      setSending(false);
    }
  };

  const onSubmit = (e: FormEvent) => { e.preventDefault(); void send(input); };
  const onPaste = (e: ClipboardEvent<HTMLTextAreaElement>) => {
    const pasted = Array.from(e.clipboardData.files);
    if (pasted.length) { e.preventDefault(); void attach(pasted); }
  };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void send(input); }
  };

  const feedback = async (id: number, rating: 1 | -1) => {
    try {
      const r = await api.post<ChatMessage>(`/chat/messages/${id}/feedback`, { rating });
      setMessages((ms) => ms.map((m) => (m.id === id ? { ...m, feedback: r.feedback } : m)));
      toast.success("Thanks for the feedback", "It is recorded to help evaluate answer quality.");
    } catch (e) { toast.error("Feedback failed", errMsg(e)); }
  };

  const remove = async (c: Conversation) => {
    if (!confirm(`Delete conversation "${c.title}"?`)) return;
    try {
      await api.del(`/chat/conversations/${c.id}`);
      if (c.id === convId) navigate("/assistant");
      void convs.reload(true);
    } catch (e) { toast.error("Delete failed", errMsg(e)); }
  };

  const saveRename = async () => {
    if (!rename || !renameTitle.trim()) return;
    try {
      await api.patch(`/chat/conversations/${rename.id}`, { title: renameTitle.trim() });
      setRename(null);
      void convs.reload(true);
    } catch (e) { toast.error("Rename failed", errMsg(e)); }
  };

  // Chat bar - phones: floats just above the bottom tabs (portal, so page animations can't move it); web: pinned to the panel bottom.
  const chatBar = (
        <form onSubmit={onSubmit}
              className="fixed inset-x-0 bottom-[calc(59px+env(safe-area-inset-bottom,0px))] z-20 px-3 lg:static lg:z-auto lg:border-t lg:border-slate-200 lg:p-4 lg:dark:border-white/5">
          {atts.length > 0 && (
            <div className="mx-auto mb-2 flex max-w-3xl flex-wrap gap-1.5 lg:max-w-none">
              {atts.map((a) => (
                <span key={a.key} title={a.error ?? a.file.name}
                      className={clsx("inline-flex max-w-full items-center gap-1.5 rounded-xl border py-1 pl-1.5 pr-2 text-xs shadow-soft",
                        a.status === "failed" ? "border-rose-500/40 bg-rose-500/10" : "border-white/80 bg-[#FBF8EE] dark:border-white/10 dark:bg-[#141414]")}>
                  <span className={clsx("grid h-7 w-7 shrink-0 place-items-center rounded-lg text-[9px] font-bold uppercase",
                    a.status === "failed" ? "bg-rose-500/15 text-rose-500" : "bg-brand-500/15 text-brand-700 dark:text-brand-400")}>
                    {a.status === "reading" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : a.status === "failed" ? <AlertCircle className="h-3.5 w-3.5" />
                      : a.preview ? <img src={a.preview} alt="" className="h-7 w-7 rounded-lg object-cover" /> : (a.file.name.split(".").pop() ?? "").slice(0, 4)}
                  </span>
                  <span className="flex min-w-0 flex-col leading-tight">
                    <span className="max-w-[150px] truncate font-medium sm:max-w-[220px]">{a.file.name}</span>
                    <span className="muted text-[10px]">
                      {a.status === "reading" ? "Reading..." : a.status === "failed" ? (a.error ?? "Could not read") : `${fmtSize(a.file.size)} · ready`}
                    </span>
                  </span>
                  {a.status === "ready" && canSaveToKb && KB_TYPES.some((x) => a.file.name.toLowerCase().endsWith(x)) && (
                    a.kb === "saved" ? <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-500" aria-label="Saved to knowledge base" />
                      : <button type="button" disabled={a.kb === "saving"} onClick={() => void saveToKb(a)}
                                className="shrink-0 rounded-md px-1.5 py-0.5 text-[10px] font-semibold text-brand-700 hover:bg-brand-500/15 disabled:opacity-60 dark:text-brand-400"
                                title="Also add this file to the knowledge base">{a.kb === "saving" ? "Saving..." : "+ Knowledge"}</button>
                  )}
                  <button type="button" className="muted rounded-full p-0.5 hover:text-rose-500" aria-label={`Remove ${a.file.name}`}
                          onClick={() => setAtts((prev) => prev.filter((x) => x.key !== a.key))}><X className="h-3 w-3" /></button>
                </span>
              ))}
            </div>
          )}
          <div className="mx-auto flex max-w-3xl items-end gap-1 rounded-[22px] sm:gap-2 border border-white/80 bg-[#FBF8EE] p-1.5 pl-1.5 shadow-[0_8px_28px_rgba(120,90,10,.18)] focus-within:ring-4 focus-within:ring-brand-500/20 dark:border-white/10 dark:bg-[#141414] dark:shadow-[0_8px_28px_rgba(0,0,0,.6)] lg:max-w-none lg:shadow-soft lg:dark:shadow-none">
            {isPhone && (
              <button type="button" onClick={() => setHistoryOpen(true)} aria-label="Chat history"
                      className="grid h-10 w-10 shrink-0 place-items-center rounded-full text-slate-600 transition hover:bg-brand-500/15 dark:text-navy-300">
                <History className="h-5 w-5" />
              </button>
            )}
            {(
              <>
                <button type="button" onClick={() => fileRef.current?.click()} disabled={atts.length >= 5}
                        className="grid h-10 w-10 shrink-0 place-items-center rounded-full text-slate-600 transition hover:bg-brand-500/15 hover:text-brand-700 disabled:opacity-60 dark:text-navy-300 dark:hover:text-brand-400"
                        aria-label="Attach files" title="Attach files: documents, spreadsheets, slides, images, SVG, code (up to 5)">
                  <Paperclip className="h-5 w-5" />
                </button>
                <input ref={fileRef} type="file" multiple className="hidden"
                       onChange={(e) => { void attach(e.target.files); e.target.value = ""; }} />
              </>
            )}
            <div className="relative shrink-0">
              <button type="button" onClick={() => setModeOpen(!modeOpen)} aria-haspopup="menu" aria-expanded={modeOpen}
                      title={`AI: ${MODES.find((x) => x.id === mode)?.label} - ${MODES.find((x) => x.id === mode)?.hint}`}
                      className={clsx("flex h-10 items-center gap-1 rounded-full px-2.5 text-xs font-semibold transition",
                        mode === "auto" ? "text-slate-600 hover:bg-brand-500/15 dark:text-navy-300" : "bg-brand-500/20 text-brand-700 dark:text-brand-400")}>
                {(() => { const I = MODES.find((x) => x.id === mode)!.icon; return <I className="h-4 w-4" />; })()}
                <span className="hidden sm:inline">{MODES.find((x) => x.id === mode)?.label}</span>
                <ChevronDown className="h-3 w-3 opacity-70" />
              </button>
              <AnimatePresence>
                {modeOpen && (
                  <>
                    <div className="fixed inset-0 z-30" onClick={() => setModeOpen(false)} />
                    <motion.div role="menu" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 6 }}
                                className="absolute bottom-12 left-0 z-40 w-64 rounded-2xl border border-white/80 bg-[#FBF8EE] p-1.5 shadow-card dark:border-white/10 dark:bg-[#141414]">
                      <p className="muted px-2.5 pb-1 pt-1.5 text-[10px] font-semibold uppercase tracking-wider">Answer with</p>
                      {MODES.map((o) => (
                        <button key={o.id} type="button" role="menuitemradio" aria-checked={mode === o.id}
                                onClick={() => { setMode(o.id); setModeOpen(false); }}
                                className={clsx("flex w-full items-start gap-2.5 rounded-xl px-2.5 py-2 text-left transition",
                                  mode === o.id ? "bg-brand-500/15" : "hover:bg-slate-200/50 dark:hover:bg-white/5")}>
                          <o.icon className="mt-0.5 h-4 w-4 shrink-0 text-brand-600 dark:text-brand-400" />
                          <span className="min-w-0 flex-1"><span className="block text-sm font-semibold">{o.label}</span>
                            <span className="muted block text-[11px] leading-snug">{o.hint}</span></span>
                          {mode === o.id && <Check className="mt-0.5 h-4 w-4 shrink-0 text-brand-600 dark:text-brand-400" />}
                        </button>
                      ))}
                    </motion.div>
                  </>
                )}
              </AnimatePresence>
            </div>
            <textarea value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={onKey} onPaste={onPaste} rows={1} maxLength={8000}
                      placeholder={mode === "image" && !atts.length ? "Describe the image..." : atts.length ? "Ask about the file..." : isPhone ? "Ask anything..." : "Ask Learnix AI anything..."}
                      className="max-h-40 min-h-[40px] min-w-0 flex-1 resize-none bg-transparent py-2.5 text-sm leading-5 outline-none placeholder:truncate" aria-label="Message" />
            <button type="submit" disabled={(!input.trim() && !readyFiles.length) || sending || reading} className="btn-primary h-10 w-10 shrink-0 !p-0" aria-label="Send">
              <Send className="h-4 w-4" />
            </button>
          </div>
          <p className="muted mt-1.5 hidden text-center text-[11px] lg:block">Enter to send · Shift+Enter for a new line · drop files here to attach</p>
        </form>
  );

  const convList = (
    <>
            {convs.loading && !convs.data ? <Spinner /> : convs.data?.length ? convs.data.map((c) => (
              <div key={c.id} className={clsx("group flex items-center gap-1 rounded-xl px-3 py-2.5 transition",
                c.id === convId ? "bg-brand-500/10" : "hover:bg-slate-100 dark:hover:bg-white/5")}>
                <Link to={`/assistant/${c.id}`} className="min-w-0 flex-1">
                  <p className={clsx("truncate text-sm", c.id === convId && "font-semibold text-brand-600 dark:text-brand-400")}>{c.title}</p>
                  <p className="muted text-[11px]">{timeAgo(c.updated_at)} · {c.message_count} messages</p>
                </Link>
                <button className={clsx("muted rounded p-1 hover:text-brand-600 dark:hover:text-brand-400", isPhone ? "block" : "hidden group-hover:block")} aria-label="Rename"
                        onClick={() => { setRename(c); setRenameTitle(c.title); }}><Pencil className="h-3.5 w-3.5" /></button>
                <button className={clsx("muted rounded p-1 hover:text-rose-500", isPhone ? "block" : "hidden group-hover:block")} aria-label="Delete" onClick={() => void remove(c)}><Trash2 className="h-3.5 w-3.5" /></button>
              </div>
            )) : <p className="muted p-4 text-center text-sm">No conversations yet.</p>}
    </>
  );

  return (
    <div className="flex gap-4 lg:-mb-4 lg:h-[calc(100dvh-94px)]">
      {!isPhone && showList && (
        <aside className="card flex w-72 shrink-0 flex-col overflow-hidden">
          <div className="border-b border-slate-200 p-3 dark:border-white/5">
            <button className="btn-primary w-full" onClick={() => navigate("/assistant")}><MessageSquarePlus className="h-4 w-4" /> New conversation</button>
          </div>
          <div className="flex-1 space-y-1 overflow-y-auto p-2">{convList}</div>
        </aside>
      )}

      {/* Phones: chat history slides in from the left */}
      {isPhone && createPortal(
        <AnimatePresence>
          {historyOpen && (
            <>
              <motion.div className="fixed inset-0 z-40 bg-slate-900/40 dark:bg-black/60" initial={{ opacity: 0 }} animate={{ opacity: 1 }}
                          exit={{ opacity: 0 }} onClick={() => setHistoryOpen(false)} />
              <motion.aside className="fixed bottom-2.5 left-2.5 top-2.5 z-50 flex w-[300px] max-w-[85vw] flex-col overflow-hidden rounded-glass border border-white/80 bg-[#FBF8EE] shadow-card dark:border-white/10 dark:bg-[#0A0A0A]"
                            style={{ paddingTop: "env(safe-area-inset-top, 0px)" }}
                            initial={{ x: -320 }} animate={{ x: 0 }} exit={{ x: -320 }} transition={{ type: "spring", damping: 30, stiffness: 300 }}>
                <div className="flex items-center justify-between px-4 pb-2 pt-4">
                  <p className="text-[15px] font-bold">Chat history</p>
                  <button className="icon-btn !h-9 !w-9" onClick={() => setHistoryOpen(false)} aria-label="Close history"><X className="h-4 w-4" /></button>
                </div>
                <div className="space-y-2 px-3 pb-3">
                  <button className="btn-primary w-full" onClick={() => { setHistoryOpen(false); navigate("/assistant"); }}>
                    <MessageSquarePlus className="h-4 w-4" /> New conversation</button>
                  <Select className="input w-full !py-2 text-xs" value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Limit to category">
                    <option value="">All knowledge</option>
                    {cats.data?.filter((c) => c.count > 0).map((c) => <option key={c.name} value={c.name}>{c.name} ({c.count})</option>)}
                  </Select>
                </div>
                <div className="flex-1 space-y-1 overflow-y-auto border-t border-slate-200 p-2 dark:border-white/5">{convList}</div>
              </motion.aside>
            </>
          )}
        </AnimatePresence>,
        document.body,
      )}

      <section className={clsx("relative flex min-w-0 flex-1 flex-col", isPhone ? "min-h-[calc(100dvh-9rem)]" : "card lg:min-h-0 lg:overflow-hidden")}
               onDragOver={(e: DragEvent) => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); setDragging(true); } }}
               onDragLeave={(e: DragEvent) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false); }}
               onDrop={(e: DragEvent) => { e.preventDefault(); setDragging(false); void attach(e.dataTransfer.files); }}>
        {dragging && (
          <div className="pointer-events-none absolute inset-2 z-30 grid place-items-center rounded-[20px] border-2 border-dashed border-brand-500 bg-brand-500/10 backdrop-blur-sm">
            <p className="flex items-center gap-2 text-sm font-semibold text-brand-700 dark:text-brand-400"><Paperclip className="h-4 w-4" /> Drop files to attach them</p>
          </div>
        )}
        {!isPhone && <header className="flex items-center gap-3 border-b border-slate-200 px-4 py-3 dark:border-white/5">
          <button className="btn-ghost hidden !p-2 md:inline-flex" onClick={() => setShowList(!showList)} aria-label="Toggle conversation list"><PanelLeft className="h-4 w-4" /></button>
          <Bot className="h-5 w-5 text-brand-600 dark:text-brand-400" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold">{convs.data?.find((c) => c.id === convId)?.title ?? "New conversation"}</p>
            <p className="muted text-[11px]">Answers are grounded in your knowledge base and cite their sources</p>
          </div>
          <Select className="input !w-auto !py-1.5 text-xs" value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Limit to category">
            <option value="">All knowledge</option>
            {cats.data?.filter((c) => c.count > 0).map((c) => <option key={c.name} value={c.name}>{c.name} ({c.count})</option>)}
          </Select>
        </header>}

        <div className="flex-1 space-y-5 px-0.5 pb-28 pt-2 sm:px-8 lg:space-y-6 lg:overflow-y-auto lg:px-8 lg:pb-6 lg:pt-6">
          {loadingConv ? <Spinner label="Loading conversation..." /> : messages.length === 0 ? (
            <EmptyState icon={Bot} title="Ask Learnix AI anything"
                        description="I search everything you've taught me, use the most relevant passages to answer, and show you exactly which sources I used."
                        action={
                          <div className="grid max-w-2xl gap-2 sm:grid-cols-2">
                            {SUGGESTIONS.map((s) => (
                              <button key={s} onClick={() => void send(s)}
                                      className="rounded-xl border border-slate-200 p-3 text-left text-sm transition hover:border-brand-500/50 hover:bg-brand-500/5 dark:border-white/10">
                                {s}
                              </button>
                            ))}
                          </div>
                        } />
          ) : messages.map((m, idx) => (
            <MessageBubble key={m.id} m={m} onFeedback={feedback}
                           askedFor={m.role === "assistant" ? messages[idx - 1]?.content : undefined}
                           pendingLabel={lastMode === "image" ? "Creating your image..." : lastMode === "fast" ? "Answering quickly..." : lastMode === "quality" ? "Writing a detailed answer..." : undefined} />
          ))}
          <div ref={endRef} />
        </div>

        {isPhone ? createPortal(chatBar, document.body) : chatBar}
      </section>

      <Modal open={!!rename} onClose={() => setRename(null)} title="Rename conversation"
             footer={<><button className="btn-secondary" onClick={() => setRename(null)}>Cancel</button><button className="btn-primary" onClick={() => void saveRename()}>Save</button></>}>
        <input className="input" value={renameTitle} onChange={(e) => setRenameTitle(e.target.value)} maxLength={200} autoFocus />
      </Modal>
    </div>
  );
}
