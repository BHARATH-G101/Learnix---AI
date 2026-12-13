import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { Eye, EyeOff, Loader2, X, type LucideIcon } from "lucide-react";
import { useEffect, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode } from "react";
import { createPortal } from "react-dom";

export function Button({ variant = "primary", loading, icon: Icon, children, className, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger"; loading?: boolean; icon?: LucideIcon }) {
  return (
    <button {...rest} disabled={rest.disabled || loading} className={clsx(`btn-${variant}`, className)}>
      {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : Icon ? <Icon className="h-4 w-4" /> : null}
      {children}
    </button>
  );
}

export function Card({ children, className, title, subtitle, action, icon: Icon }:
  { children?: ReactNode; className?: string; title?: ReactNode; subtitle?: ReactNode; action?: ReactNode; icon?: LucideIcon }) {
  return (
    <motion.section initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25 }}
                    className={clsx("card card-pad", className)}>
      {(title || action) && (
        <header className="mb-4 flex flex-wrap items-center justify-between gap-x-3 gap-y-3">
          <div className="flex min-w-[min(100%,190px)] flex-1 items-center gap-2.5">
            {Icon && <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-brand-500/10 text-brand-600 dark:text-brand-400"><Icon className="h-4 w-4" /></span>}
            <div className="min-w-0">
              {title && <h3 className="truncate text-[15px] font-semibold">{title}</h3>}
              {subtitle && <p className="muted text-xs">{subtitle}</p>}
            </div>
          </div>
          {action}
        </header>
      )}
      {children}
    </motion.section>
  );
}

export function PageHeader({ title, description, actions, icon: Icon }:
  { title: string; description?: string; actions?: ReactNode; icon?: LucideIcon }) {
  return (
    <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex items-center gap-3">
        {Icon && <span className="gold-tile h-12 w-12 rounded-2xl"><Icon className="h-5 w-5" /></span>}
        <div>
          <h1 className="text-[28px] font-extrabold leading-tight tracking-tight sm:text-[30px]">{title}</h1>
          {description && <p className="muted mt-0.5 text-sm">{description}</p>}
        </div>
      </div>
      {/* phones: one row of equal-width buttons; wider screens: natural width */}
      {actions && <div className="grid auto-cols-fr grid-flow-col gap-2 sm:flex sm:flex-wrap [&>a]:justify-center [&>a]:whitespace-nowrap [&>button]:justify-center [&>button]:whitespace-nowrap max-sm:[&>a]:px-3 max-sm:[&>a]:text-[13px] max-sm:[&>button]:px-3 max-sm:[&>button]:text-[13px]">{actions}</div>}
    </div>
  );
}

const TONES = {
  blue: "bg-brand-500/10 text-brand-600 dark:text-brand-400",
  purple: "bg-violet-500/10 text-violet-600 dark:text-violet-400",
  green: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
  amber: "bg-amber-500/10 text-amber-600 dark:text-amber-400",
  red: "bg-rose-500/10 text-rose-600 dark:text-rose-400",
  cyan: "bg-cyan-500/10 text-cyan-600 dark:text-cyan-400",
  gray: "bg-slate-500/10 text-slate-600 dark:text-navy-200",
};
export type Tone = keyof typeof TONES;

export function Badge({ children, tone = "gray", className }: { children: ReactNode; tone?: Tone; className?: string }) {
  return <span className={clsx("chip", TONES[tone], className)}>{children}</span>;
}

export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, Tone> = {
    completed: "green", ready: "green", ok: "green", failed: "red", error: "red", duplicate: "amber",
    warning: "amber", pending: "gray", training: "blue", extracting: "blue", analyzing: "purple", embedding: "cyan",
    info: "blue",
  };
  const busy = ["pending", "extracting", "analyzing", "embedding", "training"].includes(status);
  return (
    <Badge tone={map[status] ?? "gray"}>
      {busy && <span className="h-1.5 w-1.5 animate-pulseDot rounded-full bg-current" />}
      {status}
    </Badge>
  );
}

export function Spinner({ label, className }: { label?: string; className?: string }) {
  return (
    <div className={clsx("flex items-center justify-center gap-3 py-10 text-sm", className)}>
      <Loader2 className="h-5 w-5 animate-spin text-brand-600 dark:text-brand-400" />
      {label && <span className="muted">{label}</span>}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div className={clsx("relative overflow-hidden rounded-xl bg-slate-200/70 dark:bg-white/5", className)}>
      <div className="absolute inset-0 -translate-x-full animate-shimmer bg-gradient-to-r from-transparent via-white/40 to-transparent dark:via-white/5" />
    </div>
  );
}

export function EmptyState({ icon: Icon, title, description, action }:
  { icon: LucideIcon; title: string; description?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="relative mb-4">
        <div className="absolute inset-0 rounded-full bg-brand-500/20 blur-xl" />
        <span className="relative grid h-14 w-14 place-items-center rounded-2xl border border-brand-500/20 bg-brand-500/10 text-brand-600 dark:text-brand-400">
          <Icon className="h-6 w-6" />
        </span>
      </div>
      <h3 className="font-semibold">{title}</h3>
      {description && <p className="muted mt-1 max-w-sm text-sm">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-600 dark:text-rose-300">
      <span>{message}</span>
      {onRetry && <button className="font-semibold underline" onClick={onRetry}>Retry</button>}
    </div>
  );
}

export function Modal({ open, onClose, title, children, footer, wide }:
  { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  // Rendered into <body> so a transformed (animated) ancestor can't trap the fixed overlay.
  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-[60] grid place-items-center bg-slate-900/40 p-4 backdrop-blur-sm dark:bg-black/60"
                    initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
          <motion.div role="dialog" aria-modal="true" aria-label={title}
                      initial={{ opacity: 0, scale: 0.96, y: 10 }} animate={{ opacity: 1, scale: 1, y: 0 }}
                      exit={{ opacity: 0, scale: 0.96 }} onMouseDown={(e) => e.stopPropagation()}
                      className={clsx("card flex max-h-[90vh] w-full flex-col", wide ? "max-w-4xl" : "max-w-lg")}>
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4 dark:border-white/5">
              <h2 className="font-semibold">{title}</h2>
              <button onClick={onClose} className="btn-ghost !p-1.5" aria-label="Close"><X className="h-4 w-4" /></button>
            </div>
            <div className="overflow-y-auto p-5">{children}</div>
            {footer && <div className="flex justify-end gap-2 border-t border-slate-200 px-5 py-3 dark:border-white/5">{footer}</div>}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

export function StatCard({ label, value, icon: Icon, hint, tone = "blue", delay = 0 }:
  { label: string; value: ReactNode; icon: LucideIcon; hint?: ReactNode; tone?: "blue" | "purple" | "cyan" | "green" | "amber"; delay?: number }) {
  // V 6 style: every stat uses the same gold tile; tone only nudges the soft background glow.
  const grad = {
    blue: "from-brand-300 to-brand-500", purple: "from-violet-400 to-brand-500", cyan: "from-cyan-400 to-brand-400",
    green: "from-brand-400 to-emerald-400", amber: "from-amber-300 to-brand-500",
  }[tone];
  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay, duration: 0.3 }}
                className="card group relative overflow-hidden p-5">
      <div className={clsx("absolute -right-8 -top-8 h-28 w-28 rounded-full bg-gradient-to-br opacity-20 blur-2xl transition group-hover:opacity-40", grad)} />
      <div className="flex items-start justify-between">
        <div>
          <p className="muted text-xs font-semibold uppercase tracking-wide">{label}</p>
          <p className="mt-2 text-3xl font-bold tracking-tight">{value}</p>
          {hint && <p className="muted mt-1 text-xs">{hint}</p>}
        </div>
        <span className="gold-tile h-11 w-11">
          <Icon className="h-5 w-5" />
        </span>
      </div>
    </motion.div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange, segmented }:
  { tabs: { id: T; label: string; icon?: LucideIcon }[]; value: T; onChange: (v: T) => void; segmented?: boolean }) {
  return (
    <div role="tablist"
         className={clsx("glass gap-1 rounded-full p-1",
           // segmented: one even row, full width on phones, compact pill on wider screens
           segmented ? "grid w-full auto-cols-fr grid-flow-col sm:inline-grid sm:w-auto"
             // one line; swipe sideways on narrow screens instead of wrapping into uneven rows
             : "flex w-max max-w-full overflow-x-auto overscroll-x-contain")}>
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
                className={clsx("relative flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-full py-1.5 text-sm font-medium tabular-nums transition",
                  segmented ? "px-4 sm:min-w-[52px] sm:px-3" : "px-3.5",
                  value === t.id ? "text-slate-900 dark:text-white" : "muted hover:text-slate-800 dark:hover:text-white")}>
          {value === t.id && <motion.span layoutId={`tab-${tabs.map((x) => x.id).join()}`}
                                          className="absolute inset-0 rounded-full bg-white shadow-soft dark:bg-white/[.16]" />}
          <span className="relative flex items-center gap-1.5">{t.icon && <t.icon className="h-3.5 w-3.5" />}{t.label}</span>
        </button>
      ))}
    </div>
  );
}

export function Field({ label, children, hint, error }: { label: string; children: ReactNode; hint?: string; error?: string }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {error ? <span className="mt-1 block text-xs text-rose-500">{error}</span> : hint && <span className="muted mt-1 block text-xs">{hint}</span>}
    </label>
  );
}

export function Progress({ value, tone = "brand" }: { value: number; tone?: "brand" | "green" | "amber" }) {
  const c = { brand: "bg-brand-gradient", green: "bg-emerald-500", amber: "bg-amber-500" }[tone];
  return (
    <div className="h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-white/5">
      <motion.div className={clsx("h-full rounded-full", c)} initial={{ width: 0 }}
                  animate={{ width: `${Math.max(0, Math.min(100, value * 100))}%` }} transition={{ duration: 0.6 }} />
    </div>
  );
}

export function MetricTile({ label, value, hint, good }: { label: string; value: ReactNode; hint?: string; good?: boolean }) {
  return (
    <div className="rounded-2xl border border-white/80 bg-white/60 p-3 dark:border-white/10 dark:bg-white/[.05]">
      <p className="muted text-[11px] font-semibold uppercase tracking-wide">{label}</p>
      <p className={clsx("mt-1 text-xl font-bold", good === true && "text-emerald-500", good === false && "text-amber-500")}>{value}</p>
      {hint && <p className="muted mt-0.5 text-[11px]">{hint}</p>}
    </div>
  );
}

/** Password field with an eye button to show or hide what was typed. */
export function PasswordInput({ className, leading, ...rest }: Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & { leading?: ReactNode }) {
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      {leading}
      <input {...rest} type={show ? "text" : "password"} className={clsx("input pr-11", className)} />
      <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide password" : "Show password"} title={show ? "Hide password" : "Show password"}
              className="absolute right-2 top-1/2 grid h-8 w-8 -translate-y-1/2 place-items-center rounded-full text-slate-500 transition hover:bg-white/70 hover:text-slate-800 dark:text-navy-400 dark:hover:bg-white/10 dark:hover:text-white">
        {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
      </button>
    </div>
  );
}

