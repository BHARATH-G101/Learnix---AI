import clsx from "clsx";
import { Check, Clock, Download, KeyRound, Monitor, Moon, RefreshCw, ScrollText, Server, Settings as SettingsIcon, Shield, Sun, Trash2, User as UserIcon, UserPlus, Users, X } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { HealthPanel } from "../components/ActivityItem";
import { Badge, Button, Card, ErrorBox, Field, Modal, PageHeader, PasswordInput, Spinner, Tabs } from "../components/ui";
import { api, qs } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDate, timeAgo } from "../lib/format";
import { useAsync } from "../lib/hooks";
import { useInstallApp } from "../components/InstallApp";
import { useTheme } from "../lib/theme";
import { errMsg, useToast } from "../lib/toast";
import type { Health, Role, User } from "../lib/types";
import { Select } from "../components/Select";

type Tab = "account" | "system" | "users" | "audit";

export default function Settings() {
  const { can } = useAuth();
  const [tab, setTab] = useState<Tab>("account");
  const tabs: { id: Tab; label: string; icon: typeof UserIcon }[] = [
    { id: "account", label: "Account", icon: UserIcon },
    { id: "system", label: "System", icon: Server },
    ...(can("admin") ? [{ id: "users" as Tab, label: "Users", icon: Users }, { id: "audit" as Tab, label: "Audit log", icon: ScrollText }] : []),
  ];
  return (
    <div>
      <PageHeader icon={SettingsIcon} title="Settings" description="Manage your account, appearance, AI configuration and administration." />
      <div className="mb-6"><Tabs tabs={tabs} value={tab} onChange={setTab} /></div>
      {tab === "account" && <AccountTab />}
      {tab === "system" && <SystemTab />}
      {tab === "users" && <UsersTab />}
      {tab === "audit" && <AuditTab />}
    </div>
  );
}

function AccountTab() {
  const { user, refresh, can } = useAuth();
  const toast = useToast();
  const { theme, setTheme } = useTheme();
  const pwa = useInstallApp();
  const [name, setName] = useState(user?.full_name ?? "");
  const [busy, setBusy] = useState("");

  const saveProfile = async (e: FormEvent) => {
    e.preventDefault();
    setBusy("profile");
    try { await api.patch("/auth/me", { full_name: name }); await refresh(); toast.success("Profile updated"); }
    catch (err) { toast.error("Update failed", errMsg(err)); } finally { setBusy(""); }
  };
  return (
    // Profile on the left; Appearance with Install directly below it on the right, together matching Profile's height.
    <div className="grid grid-cols-1 items-stretch gap-6 lg:grid-cols-2 [&>*]:min-w-0">
      <Card icon={UserIcon} title="Profile" className="flex h-full flex-col">
        <form onSubmit={saveProfile} className="flex flex-1 flex-col gap-4">
          <Field label="Email" hint={can("admin") ? "Change sign-in emails and passwords under Settings → Users." : "Only an administrator can change your email or password."}>
            <input className="input opacity-70" value={user?.email ?? ""} disabled /></Field>
          <Field label="Full name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} minLength={2} maxLength={120} required /></Field>
          <div className="flex flex-wrap items-center gap-2 text-sm"><span className="muted">Role:</span><Badge tone="purple">{user?.role}</Badge>
            <span className="muted text-xs">· member since {formatDate(user?.created_at)}</span></div>
          <div className="mt-auto"><Button type="submit" loading={busy === "profile"}>Save profile</Button></div>
        </form>
      </Card>

      <div className="flex flex-col gap-6">
        <Card icon={Monitor} title="Appearance" subtitle="Choose how Learnix looks on this device" className="flex flex-1 flex-col">
          <div className="grid flex-1 grid-cols-2 content-center gap-3">
            {(["light", "dark"] as const).map((t) => (
              <button key={t} onClick={() => setTheme(t)} aria-pressed={theme === t}
                      className={clsx("flex items-center gap-3 rounded-2xl border px-4 py-3 text-left transition",
                        theme === t ? "border-brand-500 bg-white/80 ring-4 ring-brand-500/15 dark:bg-white/[.08]" : "border-white/80 bg-white/40 hover:bg-white/70 dark:border-white/10 dark:bg-white/[.03] dark:hover:bg-white/[.07]")}>
                <span className="gold-tile h-9 w-9 rounded-xl">{t === "dark" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}</span>
                <span className="text-sm font-semibold capitalize">{t} mode</span>
              </button>
            ))}
          </div>
        </Card>

        <Card icon={Download} title="Install app" subtitle="Android app · iPhone · desktop" className="flex flex-1 flex-col">
          {pwa.modal}
          <div className="flex flex-1 flex-col justify-center gap-3">
            {pwa.installed ? (
              <p className="text-sm"><Badge tone="green">installed</Badge> Learnix AI is running as an installed app.</p>
            ) : pwa.kind !== "none" ? (
              <div className="space-y-2">
                <Button icon={Download} onClick={() => void pwa.start()}>
                  {pwa.kind === "apk" ? "Download Android app (APK)" : "Install Learnix AI"}
                </Button>
                {pwa.kind === "apk" && <p className="muted text-xs">About 2 MB · Android 7 or newer · opens full-screen like any app.</p>}
              </div>
            ) : (
              <p className="muted text-sm leading-relaxed">
                Use the install icon in Chrome or Edge's address bar, Android's menu → <b>Install app</b>, or Safari's Share → <b>Add to Home Screen</b>.
              </p>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}

function SystemTab() {
  const { can } = useAuth();
  const toast = useToast();
  const status = useAsync(() => api.get<Health>("/system/status"), []);
  const [busy, setBusy] = useState(false);
  const reindex = async () => {
    if (!confirm("Re-compute embeddings for every knowledge entry with the current embedding model?")) return;
    setBusy(true);
    try { const r = await api.post<{ reindexed: number }>("/knowledge/reindex"); toast.success("Re-index complete", `${r.reindexed} entries re-embedded`); void status.reload(true); }
    catch (e) { toast.error("Re-index failed", errMsg(e)); } finally { setBusy(false); }
  };
  const h = status.data;
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2 [&>*]:min-w-0">
      <Card icon={Server} title="System status" subtitle={h ? `v${h.version} · Python ${h.python} · up ${Math.round(h.uptime_seconds / 60)} min` : undefined}
            action={<button className="btn-ghost !p-2" onClick={() => void status.reload()} aria-label="Refresh"><RefreshCw className="h-4 w-4" /></button>}>
        {status.error ? <ErrorBox message={status.error} /> : h ? <HealthPanel h={h} /> : <Spinner />}
      </Card>
      <div className="space-y-6">
        <Card icon={Shield} title="AI configuration" subtitle="Configured on the server via environment variables - never in the browser">
          {h && (
            <div className="space-y-3 text-sm">
              <Row k="LLM provider setting" v={h.llm.configured} />
              <Row k="Active answer engine" v={h.llm.generative ? `${h.llm.active} (${h.llm.model})` : "Built-in extractive QA"} />
              <Row k="Fallback order" v={[...(h.llm.chain ?? []), "built-in"].map((p) => PROVIDER_NAMES[p] ?? p).join(" -> ")} />
              {(["groq", "gemini", "anthropic"] as const).map((p) => {
                const k = h.llm.keys?.[p];
                return <Row key={p} k={`${PROVIDER_NAMES[p]} keys`} v={k ? `${k.keys} key${k.keys > 1 ? "s" : ""}, ${k.ready} ready` : "not set"} />;
              })}
              {Object.entries(h.llm.keys ?? {}).flatMap(([p, k]) => k.resting.map((r) => (
                <p key={p + r.key} className="rounded-lg bg-amber-500/10 p-2 text-xs text-amber-600 dark:text-amber-400">
                  {PROVIDER_NAMES[p] ?? p} key {r.key} is resting ({r.reason}); retried in about {r.seconds_left}s.
                </p>
              )))}
              {Object.entries(h.llm.last_errors ?? {}).map(([p, e]) => (
                <p key={"err" + p} className="break-words rounded-lg bg-rose-500/10 p-2 text-xs text-rose-600 dark:text-rose-400">
                  <b>{PROVIDER_NAMES[p] ?? p} last failed:</b> {e.reason}. <span className="opacity-80">{e.detail}</span>
                </p>
              ))}
              <Row k="Embedding model" v={`${h.embeddings.name} · ${h.embeddings.dimension} dims`} />
              <Row k="File storage" v={h.storage ? (h.storage.backend === "r2" ? h.storage.description : "local disk (set R2_* to use Cloudflare R2)") : "-"} />
              <Row k="Google sign-in" v={h.google_signin ? "on (GOOGLE_CLIENT_ID set)" : "off - set GOOGLE_CLIENT_ID to enable"} />
              {h.embeddings.fallback_reason && <p className="rounded-lg bg-amber-500/10 p-2 text-xs text-amber-600 dark:text-amber-400">Embedding fallback: {h.embeddings.fallback_reason}</p>}
            </div>
          )}
          <p className="muted mt-4 text-xs">
            Set <code>GROQ_API_KEYS</code> / <code>GEMINI_API_KEYS</code> (several keys, comma-separated), <code>LLM_ORDER</code>, <code>LLM_PROVIDER</code>, <code>ANTHROPIC_API_KEY</code>, <code>GOOGLE_CLIENT_ID</code>, <code>OLLAMA_BASE_URL</code> / <code>OLLAMA_MODEL</code> and <code>EMBEDDING_BACKEND</code> in the server's <code>.env</code> file, then restart the API. See README for details.
          </p>
        </Card>
        {can("admin") && (
          <Card icon={RefreshCw} title="Re-index knowledge base" subtitle="Needed after changing the embedding model">
            <Button variant="secondary" loading={busy} icon={RefreshCw} onClick={() => void reindex()}>Re-embed all entries</Button>
          </Card>
        )}
      </div>
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return <div className="flex justify-between gap-3"><span className="muted">{k}</span><span className="text-right font-medium">{v}</span></div>;
}

function UsersTab() {
  const { user: me, refresh, logout } = useAuth();
  const toast = useToast();
  const users = useAsync(() => api.get<User[]>("/users"), []);
  const update = async (u: User, patch: Partial<Pick<User, "role" | "is_active">>) => {
    const self = u.id === me?.id;
    if (self && patch.role && patch.role !== "admin" &&
        !confirm(`Change your own role to ${patch.role}? You will lose access to admin settings (users, audit log) straight away.`)) return;
    if (patch.is_active === false && !confirm(`Disable ${u.full_name}? They will not be able to sign in until re-enabled.`)) return;
    try {
      const saved = await api.patch<User>(`/users/${u.id}`, patch);
      if ((patch.role && saved.role !== patch.role) || (patch.is_active !== undefined && saved.is_active !== patch.is_active)) {
        toast.error("The server did not apply the change", "Restart the backend (only one copy should be running) and try again.");
      } else toast.success("User updated");
      if (self) await refresh();
      void users.reload(true);
    } catch (e) { toast.error("Update failed", errMsg(e)); void users.reload(true); }
  };
  const remove = async (u: User) => {
    if (!confirm(`Delete the account ${u.email}?\n\nThis cannot be undone. Their private chats are deleted; knowledge, datasets and models they added are kept.`)) return;
    try { await api.del(`/users/${u.id}`); toast.success("Account deleted", u.email); void users.reload(true); }
    catch (e) { toast.error("Could not delete account", errMsg(e)); }
  };
  // Admin sets a user's sign-in email and/or password. No current password is needed.
  const [editing, setEditing] = useState<User | null>(null);
  const [form, setForm] = useState({ email: "", password: "", confirm: "" });
  const [saving, setSaving] = useState(false);
  const openEdit = (u: User) => { setEditing(u); setForm({ email: u.email, password: "", confirm: "" }); };
  const saveCredentials = async (e: FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    const patch: { email?: string; password?: string } = {};
    const email = form.email.trim().toLowerCase();
    if (email !== editing.email.toLowerCase()) patch.email = email;
    if (form.password) {
      if (form.password !== form.confirm) { toast.warning("Passwords do not match"); return; }
      patch.password = form.password;
    }
    if (!patch.email && !patch.password) { toast.info("Nothing to change", "Enter a new email or a new password."); return; }
    setSaving(true);
    try {
      const saved = await api.patch<User>(`/users/${editing.id}`, patch);
      if (patch.email && saved.email !== patch.email) {
        toast.error("The server did not apply the change", "Restart the backend (only one copy should be running) and try again.");
        return;
      }
      const what = [patch.email && "email", patch.password && "password"].filter(Boolean).join(" and ");
      if (editing.id === me?.id) {
        // Changing your own sign-in details ends all your sessions, including this one.
        toast.success(`Your sign-in ${what} changed`, "Please sign in again with your new details.");
        setEditing(null);
        await logout();
        return;
      }
      toast.success(`Sign-in ${what} updated`, `${editing.full_name}'s other sessions were signed out; the new details work from their next sign-in.`);
      setEditing(null);
      void users.reload(true);
    } catch (err) { toast.error("Could not update sign-in details", errMsg(err)); } finally { setSaving(false); }
  };
  // ---- Sign-up mode, approvals and admin-created accounts
  const settings = useAsync(() => api.get<{ registration_mode: SignupMode }>("/admin/settings"), []);
  const setSignup = async (mode: SignupMode) => {
    try { await api.put("/admin/settings", { registration_mode: mode }); toast.success("Sign-up setting saved", SIGNUP_HELP[mode]); void settings.reload(true); }
    catch (e) { toast.error("Could not save setting", errMsg(e)); }
  };
  const approve = async (u: User) => {
    try { await api.patch(`/users/${u.id}`, { is_active: true }); toast.success("Account approved", `${u.full_name} can sign in now.`); void users.reload(true); }
    catch (e) { toast.error("Could not approve", errMsg(e)); }
  };
  const reject = async (u: User) => {
    if (!confirm(`Reject and delete the sign-up from ${u.email}?`)) return;
    try { await api.del(`/users/${u.id}`); toast.success("Sign-up rejected", u.email); void users.reload(true); }
    catch (e) { toast.error("Could not reject", errMsg(e)); }
  };
  const [adding, setAdding] = useState(false);
  const [newUser, setNewUser] = useState({ full_name: "", email: "", password: "", role: "analyst" as Role });
  const addUser = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.post("/users", { ...newUser, email: newUser.email.trim() });
      toast.success("Account created", `${newUser.email} can sign in with the password you set.`);
      setAdding(false); setNewUser({ full_name: "", email: "", password: "", role: "analyst" });
      void users.reload(true);
    } catch (err) { toast.error("Could not create account", errMsg(err)); } finally { setSaving(false); }
  };

  const pending = (users.data ?? []).filter((u) => u.approval_pending);
  const roleSelect = (u: User) => (
    <Select className="input !w-auto !py-1 text-xs" value={u.role} aria-label={`Role for ${u.email}`} onChange={(e) => void update(u, { role: e.target.value as Role })}>
      <option value="admin">admin</option><option value="analyst">analyst</option><option value="viewer">viewer</option>
    </Select>
  );
  const status = (u: User) => u.approval_pending ? <Badge tone="amber">awaiting approval</Badge> : (
    <button onClick={() => void update(u, { is_active: !u.is_active })} title={u.is_active ? "Click to disable" : "Click to enable"}>
      <Badge tone={u.is_active ? "green" : "red"}>{u.is_active ? "active" : "disabled"}</Badge>
    </button>
  );
  const actions = (u: User) => u.approval_pending ? (
    <div className="flex items-center justify-end gap-1.5">
      <Button className="!px-3.5 !py-1.5 text-xs" icon={Check} onClick={() => void approve(u)}>Approve</Button>
      <Button variant="danger" className="!px-3.5 !py-1.5 text-xs" icon={X} onClick={() => void reject(u)}>Reject</Button>
    </div>
  ) : (
    <div className="flex items-center justify-end gap-1.5">
      <Button variant="secondary" className="!px-3.5 !py-1.5 text-xs" icon={KeyRound} onClick={() => openEdit(u)}>Email & password</Button>
      {u.id !== me?.id && (
        <button className="grid h-8 w-8 place-items-center rounded-full text-rose-500 transition hover:bg-rose-500/10" onClick={() => void remove(u)}
                aria-label={`Delete account ${u.email}`} title="Delete account"><Trash2 className="h-4 w-4" /></button>
      )}
    </div>
  );
  const who = (u: User) => (
    <>
      <p className="font-semibold">{u.full_name}{u.id === me?.id && <span className="muted text-xs font-normal"> (you)</span>}</p>
      <p className="muted flex flex-wrap items-center gap-1.5 break-all text-xs">{u.email}{u.google_linked && <Badge tone="blue">Google</Badge>}</p>
    </>
  );

  return (
    <div className="space-y-6">
      <Card icon={UserPlus} title="Who can sign up" subtitle={settings.data ? SIGNUP_HELP[settings.data.registration_mode] : "Loading..."}
            action={<Button className="!px-3.5 !py-2 text-xs" icon={UserPlus} onClick={() => setAdding(true)}>Add user</Button>}>
        <div className="grid gap-2 sm:grid-cols-3">
          {(["open", "approval", "closed"] as const).map((m) => (
            <button key={m} onClick={() => void setSignup(m)} aria-pressed={settings.data?.registration_mode === m}
                    className={clsx("rounded-2xl border p-3 text-left transition",
                      settings.data?.registration_mode === m ? "border-brand-500 bg-white/80 ring-4 ring-brand-500/15 dark:bg-white/[.08]" : "border-white/80 bg-white/40 hover:bg-white/70 dark:border-white/10 dark:bg-white/[.03] dark:hover:bg-white/[.07]")}>
              <p className="text-sm font-semibold">{SIGNUP_LABEL[m]}</p>
              <p className="muted mt-0.5 text-xs">{SIGNUP_SHORT[m]}</p>
            </button>
          ))}
        </div>
        {pending.length > 0 && (
          <p className="mt-4 flex items-center gap-2 rounded-2xl bg-amber-500/10 px-3.5 py-2.5 text-sm text-amber-700 dark:text-amber-300">
            <Clock className="h-4 w-4" /> {pending.length} sign-up{pending.length > 1 ? "s" : ""} waiting for your approval below.
          </p>
        )}
      </Card>

      <Card icon={Users} title="Users & roles" subtitle="Admin: full access · Analyst: add knowledge, train models · Viewer: read, chat and predict. At least one active admin is always kept.">
        {users.error && <ErrorBox message={users.error} />}
        {!users.data ? <Spinner /> : (
          <>
            {/* Phones: one card per user */}
            <div className="space-y-3 md:hidden">
              {[...pending, ...users.data.filter((u) => !u.approval_pending)].map((u) => (
                <div key={u.id} className="rounded-2xl border border-white/80 bg-white/50 p-3.5 dark:border-white/10 dark:bg-white/[.04]">
                  <div className="flex items-start justify-between gap-3"><div className="min-w-0">{who(u)}</div>{status(u)}</div>
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                    {u.approval_pending ? <span className="muted text-xs">Signed up {timeAgo(u.created_at)}</span> : roleSelect(u)}
                    {actions(u)}
                  </div>
                  {!u.approval_pending && <p className="muted mt-2 text-[11px]">Last login {u.last_login ? timeAgo(u.last_login) : "never"} · joined {formatDate(u.created_at)}</p>}
                </div>
              ))}
            </div>
            {/* Tablets and desktops: table */}
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full">
                <thead><tr className="border-b border-slate-200 dark:border-white/5">{["User", "Role", "Status", "Last login", "Joined", ""].map((h, i) => <th key={i} className="table-head">{h}</th>)}</tr></thead>
                <tbody>
                  {[...pending, ...users.data.filter((u) => !u.approval_pending)].map((u) => (
                    <tr key={u.id} className={clsx("border-b border-slate-100 last:border-0 dark:border-white/[.03]", u.approval_pending && "bg-amber-500/5")}>
                      <td className="table-cell">{who(u)}</td>
                      <td className="table-cell">{u.approval_pending ? <span className="muted text-xs">{u.role}</span> : roleSelect(u)}</td>
                      <td className="table-cell">{status(u)}</td>
                      <td className="table-cell muted text-xs">{u.last_login ? timeAgo(u.last_login) : "never"}</td>
                      <td className="table-cell muted text-xs">{formatDate(u.created_at)}</td>
                      <td className="table-cell">{actions(u)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Card>

      <Modal open={!!editing} onClose={() => setEditing(null)} title={editing ? `Sign-in details: ${editing.full_name}` : ""}>
        {editing && (
          <form onSubmit={saveCredentials} className="space-y-4">
            <p className="muted text-sm">As an administrator you can set this account's email and password directly; the current password is not needed.</p>
            <Field label="Email"><input type="email" className="input" autoComplete="off" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required /></Field>
            <Field label="New password" hint="Leave blank to keep the current password. 8+ characters with a letter and a number.">
              <PasswordInput autoComplete="new-password" minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
            {form.password && (
              <Field label="Confirm new password"><PasswordInput autoComplete="new-password" value={form.confirm} onChange={(e) => setForm({ ...form, confirm: e.target.value })} required /></Field>
            )}
            <div className="flex justify-end gap-2 pt-1">
              <Button type="button" variant="ghost" onClick={() => setEditing(null)}>Cancel</Button>
              <Button type="submit" loading={saving}>Save</Button>
            </div>
          </form>
        )}
      </Modal>

      <Modal open={adding} onClose={() => setAdding(false)} title="Add user">
        <form onSubmit={addUser} className="space-y-4">
          <p className="muted text-sm">Create an account directly. Works whatever the sign-up setting is; share the password with the person so they can sign in.</p>
          <Field label="Full name"><input className="input" value={newUser.full_name} minLength={2} maxLength={120} required onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })} /></Field>
          <Field label="Email"><input type="email" className="input" autoComplete="off" value={newUser.email} required onChange={(e) => setNewUser({ ...newUser, email: e.target.value })} /></Field>
          <Field label="Password" hint="8+ characters with a letter and a number.">
            <PasswordInput autoComplete="new-password" minLength={8} value={newUser.password} required onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} /></Field>
          <Field label="Role">
            <Select value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value as Role })} aria-label="Role">
              <option value="viewer">Viewer - read, chat and predict</option>
              <option value="analyst">Analyst - also add knowledge and train models</option>
              <option value="admin">Admin - full access</option>
            </Select>
          </Field>
          <div className="flex justify-end gap-2 pt-1">
            <Button type="button" variant="ghost" onClick={() => setAdding(false)}>Cancel</Button>
            <Button type="submit" loading={saving} icon={UserPlus}>Create account</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

const PROVIDER_NAMES: Record<string, string> = { groq: "Groq", gemini: "Gemini", anthropic: "Anthropic", ollama: "Ollama", "built-in": "built-in" };

type SignupMode = "open" | "approval" | "closed";
const SIGNUP_LABEL: Record<SignupMode, string> = { open: "Open", approval: "Needs approval", closed: "Closed" };
const SIGNUP_SHORT: Record<SignupMode, string> = {
  open: "Anyone can create an account",
  approval: "You approve each new sign-up",
  closed: "Only admins add accounts",
};
const SIGNUP_HELP: Record<SignupMode, string> = {
  open: "Anyone with the link can create an analyst account.",
  approval: "New sign-ups (including Google) wait here until you approve them.",
  closed: "Public sign-up is off. Use Add user to create accounts.",
};

interface AuditRow { id: number; user_email: string | null; action: string; resource: string | null; resource_id: number | null; ip: string | null; created_at: string }

function AuditTab() {
  const [page, setPage] = useState(0);
  const audit = useAsync(() => api.get<{ total: number; items: AuditRow[] }>(`/audit${qs({ limit: 50, offset: page * 50 })}`), [page]);
  useEffect(() => { window.scrollTo({ top: 0 }); }, [page]);
  const pages = Math.max(1, Math.ceil((audit.data?.total ?? 0) / 50));
  return (
    <Card icon={ScrollText} title="Audit log" subtitle={audit.data ? `${audit.data.total} security-relevant events` : undefined}>
      {audit.error && <ErrorBox message={audit.error} />}
      {!audit.data ? <Spinner /> : (
        <>
          <div className="space-y-2 md:hidden">
            {audit.data.items.map((r) => (
              <div key={r.id} className="rounded-2xl border border-white/80 bg-white/50 p-3.5 dark:border-white/10 dark:bg-white/[.04]">
                <div className="flex items-center justify-between gap-2">
                  <Badge tone={r.action.includes("fail") ? "red" : r.action.includes("delete") ? "amber" : "blue"}>{r.action}</Badge>
                  <span className="muted text-[11px]">{formatDate(r.created_at, true)}</span>
                </div>
                <p className="mt-1.5 break-all text-xs">{r.user_email ?? "-"}{r.resource && <span className="muted"> · {r.resource}{r.resource_id ? ` #${r.resource_id}` : ""}</span>}</p>
                {r.ip && <p className="muted text-[11px]">IP {r.ip}</p>}
              </div>
            ))}
          </div>
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full min-w-[640px] text-sm">
              <thead><tr className="border-b border-slate-200 dark:border-white/5">{["When", "User", "Action", "Resource", "IP"].map((h) => <th key={h} className="table-head">{h}</th>)}</tr></thead>
              <tbody>
                {audit.data.items.map((r) => (
                  <tr key={r.id} className="border-b border-slate-100 last:border-0 dark:border-white/[.03]">
                    <td className="table-cell muted whitespace-nowrap text-xs">{formatDate(r.created_at, true)}</td>
                    <td className="table-cell text-xs">{r.user_email ?? "-"}</td>
                    <td className="table-cell"><Badge tone={r.action.includes("fail") ? "red" : r.action.includes("delete") ? "amber" : "blue"}>{r.action}</Badge></td>
                    <td className="table-cell text-xs">{r.resource ? `${r.resource}${r.resource_id ? ` #${r.resource_id}` : ""}` : "-"}</td>
                    <td className="table-cell muted text-xs">{r.ip ?? "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {pages > 1 && (
            <div className="mt-4 flex items-center justify-between text-sm">
              <Button variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button>
              <span className="muted">Page {page + 1} of {pages}</span>
              <Button variant="ghost" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</Button>
            </div>
          )}
        </>
      )}
    </Card>
  );
}
