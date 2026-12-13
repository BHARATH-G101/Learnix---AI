import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { Bot, ChevronDown, FileText, MessageSquarePlus, PanelLeft, Pencil, Send, Sparkles, ThumbsDown, ThumbsUp, Trash2, User } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Markdown } from "../components/Markdown";
import { LogoMark } from "../components/Logo";
import { Badge, EmptyState, Modal, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { timeAgo } from "../lib/format";
import { useAsync } from "../lib/hooks";
import { errMsg, useToast } from "../lib/toast";
import type { ChatMessage, Conversation } from "../lib/types";
import { Select } from "../components/Select";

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
    <div className="mt-3">
      <button onClick={() => setOpen(!open)} className="muted flex items-center gap-1.5 text-xs font-semibold hover:text-brand-600 dark:hover:text-brand-400">
        <FileText className="h-3.5 w-3.5" /> {m.sources.length} source{m.sources.length > 1 ? "s" : ""} used
        <ChevronDown className={clsx("h-3.5 w-3.5 transition", open && "rotate-180")} />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
            <div className="mt-2 grid gap-2 md:grid-cols-2">
              {m.sources.map((s) => (
                <Link to={`/knowledge?entry=${s.entry_id}`} key={s.entry_id}
                      className={clsx("rounded-xl border p-3 text-left transition hover:border-brand-500/50",
                        highlight === s.rank ? "border-brand-500 bg-brand-500/5" : "border-slate-200 dark:border-white/10")}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex min-w-0 items-center gap-1.5 text-xs font-semibold">
                      <span className="grid h-4 w-4 shrink-0 place-items-center rounded bg-brand-500/15 text-[10px] text-brand-600 dark:text-brand-400">{s.rank}</span>
                      <span className="truncate">{s.title}</span>
                    </span>
                    <Badge tone="blue">{Math.round(s.score * 100)}% match</Badge>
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

function MessageBubble({ m, onFeedback }: { m: ChatMessage; onFeedback: (id: number, r: 1 | -1) => void }) {
  const [cite, setCite] = useState<number | null>(null);
  const isUser = m.role === "user";
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className={clsx("flex gap-3", isUser && "flex-row-reverse")}>
      <span className={clsx("grid h-8 w-8 shrink-0 place-items-center rounded-full", isUser ? "bg-slate-200 dark:bg-navy-700" : "")}>
        {isUser ? <User className="h-4 w-4" /> : <LogoMark size={32} />}
      </span>
      <div className={clsx("max-w-[85%] min-w-0", isUser && "text-right")}>
        <div className={clsx("inline-block rounded-2xl px-4 py-3 text-left text-sm leading-relaxed",
          isUser ? "rounded-tr-sm bg-brand-gradient text-ink shadow-glow" : "glass rounded-tl-sm")}>
          {m.pending ? (
            <span className="flex items-center gap-1.5 py-1" aria-label="Thinking">
              {[0, 1, 2].map((i) => <motion.span key={i} className="h-2 w-2 rounded-full bg-brand-500"
                                                  animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1.1, delay: i * 0.18 }} />)}
              <span className="muted ml-2 text-xs">Searching knowledge base...</span>
            </span>
          ) : isUser ? <p className="whitespace-pre-wrap">{m.content}</p> : <Markdown text={m.content} onCite={setCite} />}
        </div>
        {!isUser && !m.pending && (
          <>
            <SourceList m={m} highlight={cite} />
            <div className="mt-2 flex items-center gap-2">
              {m.mode && <Badge tone={m.mode.startsWith("extractive") ? "gray" : "purple"}><Sparkles className="h-3 w-3" />{m.mode}</Badge>}
              <span className="muted text-[11px]">{timeAgo(m.created_at)}</span>
              <div className="ml-auto flex gap-1">
                <button onClick={() => onFeedback(m.id, 1)} aria-label="Helpful"
                        className={clsx("rounded-lg p-1.5 transition hover:bg-emerald-500/10", m.feedback === 1 ? "text-emerald-500" : "muted")}><ThumbsUp className="h-3.5 w-3.5" /></button>
                <button onClick={() => onFeedback(m.id, -1)} aria-label="Not helpful"
                        className={clsx("rounded-lg p-1.5 transition hover:bg-rose-500/10", m.feedback === -1 ? "text-rose-500" : "muted")}><ThumbsDown className="h-3.5 w-3.5" /></button>
              </div>
            </div>
          </>
        )}
      </div>
    </motion.div>
  );
}

export default function Assistant() {
  const { conversationId } = useParams();
  const convId = conversationId ? Number(conversationId) : null;
  const navigate = useNavigate();
  const toast = useToast();
  const convs = useAsync(() => api.get<Conversation[]>("/chat/conversations"), []);
  const cats = useAsync(() => api.get<{ name: string; count: number }[]>("/knowledge/categories"), []);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loadingConv, setLoadingConv] = useState(false);
  const [input, setInput] = useState("");
  const [category, setCategory] = useState("");
  const [sending, setSending] = useState(false);
  const [showList, setShowList] = useState(true);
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
    const msg = text.trim();
    if (!msg || sending) return;
    setInput("");
    setSending(true);
    const now = new Date().toISOString();
    setMessages((m) => [...m, { id: -Date.now(), role: "user", content: msg, sources: [], mode: null, feedback: null, created_at: now },
                             { id: -Date.now() - 1, role: "assistant", content: "", sources: [], mode: null, feedback: null, created_at: now, pending: true }]);
    try {
      const r = await api.post<{ conversation: Conversation; message: ChatMessage }>("/chat/message",
        { message: msg, conversation_id: convId, category: category || null });
      setMessages((m) => [...m.slice(0, -2), { ...m[m.length - 2] }, r.message]);
      if (!convId) { skipLoad.current = true; navigate(`/assistant/${r.conversation.id}`, { replace: true }); }
      void convs.reload(true);
    } catch (e) {
      setMessages((m) => m.slice(0, -2));
      setInput(msg);
      toast.error("The assistant could not answer", errMsg(e));
    } finally {
      setSending(false);
    }
  };

  const onSubmit = (e: FormEvent) => { e.preventDefault(); void send(input); };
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

  return (
    <div className="flex h-[calc(100vh-7.5rem)] gap-4">
      {showList && (
        <aside className="card hidden w-72 shrink-0 flex-col overflow-hidden md:flex">
          <div className="border-b border-slate-200 p-3 dark:border-white/5">
            <button className="btn-primary w-full" onClick={() => navigate("/assistant")}><MessageSquarePlus className="h-4 w-4" /> New conversation</button>
          </div>
          <div className="flex-1 space-y-1 overflow-y-auto p-2">
            {convs.loading && !convs.data ? <Spinner /> : convs.data?.length ? convs.data.map((c) => (
              <div key={c.id} className={clsx("group flex items-center gap-1 rounded-xl px-3 py-2.5 transition",
                c.id === convId ? "bg-brand-500/10" : "hover:bg-slate-100 dark:hover:bg-white/5")}>
                <Link to={`/assistant/${c.id}`} className="min-w-0 flex-1">
                  <p className={clsx("truncate text-sm", c.id === convId && "font-semibold text-brand-600 dark:text-brand-400")}>{c.title}</p>
                  <p className="muted text-[11px]">{timeAgo(c.updated_at)} · {c.message_count} messages</p>
                </Link>
                <button className="muted hidden rounded p-1 hover:text-brand-600 dark:hover:text-brand-400 group-hover:block" aria-label="Rename"
                        onClick={() => { setRename(c); setRenameTitle(c.title); }}><Pencil className="h-3.5 w-3.5" /></button>
                <button className="muted hidden rounded p-1 hover:text-rose-500 group-hover:block" aria-label="Delete" onClick={() => void remove(c)}><Trash2 className="h-3.5 w-3.5" /></button>
              </div>
            )) : <p className="muted p-4 text-center text-sm">No conversations yet.</p>}
          </div>
        </aside>
      )}

      <section className="card flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex items-center gap-3 border-b border-slate-200 px-4 py-3 dark:border-white/5">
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
        </header>

        <div className="flex-1 space-y-6 overflow-y-auto px-4 py-6 sm:px-8">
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
          ) : messages.map((m) => <MessageBubble key={m.id} m={m} onFeedback={feedback} />)}
          <div ref={endRef} />
        </div>

        <form onSubmit={onSubmit} className="border-t border-slate-200 p-3 dark:border-white/5 sm:p-4">
          <div className="flex items-end gap-2 glass rounded-[22px] p-2 focus-within:ring-4 focus-within:ring-brand-500/20">
            <textarea value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={onKey} rows={1} maxLength={8000}
                      placeholder="Ask a question... (Enter to send, Shift+Enter for a new line)"
                      className="max-h-40 min-h-[40px] flex-1 resize-none bg-transparent px-2 py-2 text-sm outline-none" aria-label="Message" />
            <button type="submit" disabled={!input.trim() || sending} className="btn-primary !px-3" aria-label="Send">
              <Send className="h-4 w-4" />
            </button>
          </div>
        </form>
      </section>

      <Modal open={!!rename} onClose={() => setRename(null)} title="Rename conversation"
             footer={<><button className="btn-secondary" onClick={() => setRename(null)}>Cancel</button><button className="btn-primary" onClick={() => void saveRename()}>Save</button></>}>
        <input className="input" value={renameTitle} onChange={(e) => setRenameTitle(e.target.value)} maxLength={200} autoFocus />
      </Modal>
    </div>
  );
}
