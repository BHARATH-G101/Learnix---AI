import { motion } from "framer-motion";
import { ArrowRight, BookOpen, Bot, BrainCircuit, Clock, Lock, Mail, ShieldCheck, TrendingUp, User } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { GoogleButton } from "../components/GoogleButton";
import { Logo } from "../components/Logo";
import { Button, Field, PasswordInput } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useAsync } from "../lib/hooks";
import { errMsg, useToast } from "../lib/toast";

const FEATURES = [
  { icon: BookOpen, title: "Continuous knowledge acquisition", text: "PDF, Word, Excel, slides, CSV and more become searchable knowledge." },
  { icon: Bot, title: "Grounded AI assistant", text: "Retrieval-augmented answers that cite their sources." },
  { icon: BrainCircuit, title: "Real machine learning", text: "Train, evaluate and compare models on your data." },
  { icon: TrendingUp, title: "Predictive analytics", text: "Forecasts and predictions with honest uncertainty." },
];

export default function Login() {
  const { user, login, register, loginWithGoogle } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const navigate = useNavigate();
  const location = useLocation();
  const toast = useToast();
  const [notice, setNotice] = useState("");
  const providers = useAsync(() => api.get<{ registration?: "open" | "approval" | "closed" }>("/auth/providers"), []);
  const signup = providers.data?.registration ?? "open";
  if (user) return <Navigate to="/" replace />;

  const showPending = (msg: string) => {
    setNotice(msg);
    setMode("login");
    setPassword("");
    setErrors({});
  };

  const validate = () => {
    const e: Record<string, string> = {};
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) e.email = "Enter a valid email address";
    if (mode === "register") {
      if (name.trim().length < 2) e.name = "Enter your full name";
      if (password.length < 8) e.password = "At least 8 characters";
      else if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) e.password = "Use letters and at least one number";
    } else if (!password) e.password = "Enter your password";
    setErrors(e);
    return Object.keys(e).length === 0;
  };

  const google = async (credential: string) => {
    setBusy(true);
    try {
      const r = await loginWithGoogle(credential);
      if (r.pending || !r.user) { showPending(r.pending ?? ""); return; }
      toast.success(`Welcome, ${r.user.full_name.split(" ")[0]}!`, "Signed in with Google.");
      navigate((location.state as { from?: string } | null)?.from ?? "/", { replace: true });
    } catch (e) {
      toast.error("Google sign-in failed", errMsg(e));
    } finally {
      setBusy(false);
    }
  };

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!validate()) return;
    setBusy(true);
    try {
      if (mode === "login") await login(email, password);
      else {
        const r = await register(email, name, password);
        if (r.pending) { showPending(r.pending); return; }
        toast.success("Welcome to Learnix AI!", "Your account is ready.");
      }
      navigate((location.state as { from?: string } | null)?.from ?? "/", { replace: true });
    } catch (e) {
      toast.error(mode === "login" ? "Sign in failed" : "Registration failed", errMsg(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="card relative m-3.5 hidden overflow-hidden p-12 lg:flex lg:flex-col">
        <div className="absolute -right-24 -top-24 h-96 w-96 rounded-full bg-brand-400/30 blur-3xl" />
        <div className="absolute -bottom-24 -left-24 h-96 w-96 rounded-full bg-brand-300/40 blur-3xl dark:bg-brand-500/15" />
        <div className="relative"><Logo /></div>
        <div className="relative my-auto max-w-lg">
          <motion.h1 initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}
                     className="text-4xl font-extrabold leading-tight tracking-tight">
            An AI platform that <span className="gradient-text">keeps learning</span> from your knowledge.
          </motion.h1>
          <p className="muted mt-4">Acquire knowledge continuously, analyse language, train models and predict what comes next - in one secure workspace.</p>
          <div className="mt-10 space-y-4">
            {FEATURES.map((f, i) => (
              <motion.div key={f.title} initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.1 + i * 0.08 }}
                          className="flex items-start gap-3 rounded-[20px] border border-white/80 bg-white/60 p-4 shadow-soft dark:border-white/10 dark:bg-white/[.05] dark:shadow-none">
                <span className="gold-tile h-10 w-10"><f.icon className="h-[18px] w-[18px]" /></span>
                <div><p className="text-sm font-semibold">{f.title}</p><p className="muted text-xs">{f.text}</p></div>
              </motion.div>
            ))}
          </div>
        </div>
        <p className="muted relative flex items-center gap-2 text-xs"><ShieldCheck className="h-4 w-4" /> Passwords hashed with bcrypt · JWT sessions · role-based access</p>
      </div>

      <div className="flex items-center justify-center p-6 sm:p-12">
        <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="card w-full max-w-md p-7 sm:p-9">
          <div className="mb-8 lg:hidden"><Logo /></div>
          <h2 className="text-[28px] font-extrabold tracking-tight">{mode === "login" ? "Welcome back" : "Create your account"}</h2>
          <p className="muted mt-1 text-sm">
            {mode === "login" ? "Sign in to continue to your workspace."
              : signup === "approval" ? "An administrator approves new accounts before they can sign in."
              : "The first account created becomes the administrator."}
          </p>
          {notice && (
            <div role="status" className="mt-5 flex gap-2.5 rounded-2xl border border-brand-500/40 bg-brand-500/10 p-3.5 text-sm">
              <Clock className="mt-0.5 h-4 w-4 shrink-0 text-brand-600 dark:text-brand-400" />
              <span>{notice}</span>
            </div>
          )}
          <form onSubmit={submit} className="mt-8 space-y-4" noValidate>
            {mode === "register" && (
              <Field label="Full name" error={errors.name}>
                <div className="relative"><User className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input className="input pl-9" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" placeholder="Jane Doe" /></div>
              </Field>
            )}
            <Field label="Email" error={errors.email}>
              <div className="relative"><Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input className="input pl-9" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" placeholder="you@company.com" /></div>
            </Field>
            <Field label="Password" error={errors.password} hint={mode === "register" ? "8+ characters with letters and a number" : undefined}>
              <PasswordInput className="pl-9" value={password} onChange={(e) => setPassword(e.target.value)}
                             autoComplete={mode === "login" ? "current-password" : "new-password"} placeholder="••••••••"
                             leading={<Lock className="pointer-events-none absolute left-3 top-1/2 z-10 h-4 w-4 -translate-y-1/2 text-slate-400" />} />
            </Field>
            <Button type="submit" loading={busy} className="w-full !py-3">
              {mode === "login" ? "Sign in" : "Create account"} <ArrowRight className="h-4 w-4" />
            </Button>
          </form>
          <GoogleButton mode={mode} onCredential={google} disabled={busy} />
          {mode === "login" && signup === "closed" ? (
            <p className="muted mt-6 text-center text-sm">New accounts are created by an administrator. Ask yours for access.</p>
          ) : (
            <p className="muted mt-6 text-center text-sm">
              {mode === "login" ? "New to Learnix AI?" : "Already have an account?"}{" "}
              <button className="font-semibold text-brand-600 hover:underline dark:text-brand-400" onClick={() => { setMode(mode === "login" ? "register" : "login"); setErrors({}); setNotice(""); }}>
                {mode === "login" ? (signup === "approval" ? "Request an account" : "Create an account") : "Sign in"}
              </button>
            </p>
          )}
          <p className="muted mt-5 text-center text-[11px]">
            By continuing you agree to the <Link to="/terms" className="font-semibold hover:underline">Terms of Service</Link> and{" "}
            <Link to="/privacy" className="font-semibold hover:underline">Privacy Policy</Link>.
          </p>
        </motion.div>
      </div>
    </div>
  );
}
