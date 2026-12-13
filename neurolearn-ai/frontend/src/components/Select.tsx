import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { Check, ChevronDown } from "lucide-react";
import {
  Children, isValidElement, useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState,
  type KeyboardEvent, type ReactElement, type ReactNode,
} from "react";
import { createPortal } from "react-dom";

/**
 * Drop-in replacement for <select> in the Learnix glass/gold style.
 * Same usage: <Select value onChange={(e) => e.target.value}> with <option> children (arrays/fragments ok).
 */
interface Opt { value: string; label: ReactNode; text: string; disabled: boolean }
type ChangeEvent = { target: { value: string }; currentTarget: { value: string } };

function textOf(n: ReactNode): string {
  if (n == null || typeof n === "boolean") return "";
  if (typeof n === "string" || typeof n === "number") return String(n);
  if (Array.isArray(n)) return n.map(textOf).join("");
  if (isValidElement(n)) return textOf((n.props as { children?: ReactNode }).children);
  return "";
}

function collect(children: ReactNode, out: Opt[] = []): Opt[] {
  Children.forEach(children, (ch) => {
    if (!isValidElement(ch)) return;
    const el = ch as ReactElement<{ value?: string | number; children?: ReactNode; disabled?: boolean }>;
    if (el.type === "option") {
      const text = textOf(el.props.children);
      out.push({ value: el.props.value !== undefined ? String(el.props.value) : text, label: el.props.children, text, disabled: !!el.props.disabled });
    } else if (el.props.children) collect(el.props.children, out);
  });
  return out;
}

export function Select({ value, onChange, children, className, disabled, id, title, ...aria }: {
  value: string | number | null | undefined;
  onChange?: (e: ChangeEvent) => void;
  children: ReactNode;
  className?: string;
  disabled?: boolean;
  id?: string;
  title?: string;
  "aria-label"?: string;
}) {
  const options = useMemo(() => collect(children), [children]);
  const current = String(value ?? "");
  const selected = options.find((o) => o.value === current);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [pos, setPos] = useState<{ left: number; top: number; width: number; maxW: number; maxH: number; up: boolean } | null>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const listId = useId();
  const typed = useRef({ text: "", at: 0 });

  const place = useCallback(() => {
    const b = btn.current?.getBoundingClientRect();
    if (!b) return;
    const below = window.innerHeight - b.bottom - 12;
    const above = b.top - 12;
    const up = below < 220 && above > below;
    const maxH = Math.min(320, Math.max(140, up ? above : below));
    const width = Math.max(b.width, 180);
    const left = Math.min(Math.max(8, b.left), window.innerWidth - width - 8);
    // The list is at least as wide as the button and may grow (up to the screen edge) to show long options in full.
    const maxW = Math.max(width, Math.min(380, window.innerWidth - left - 8));
    setPos({ left, width, maxW, maxH, up, top: up ? b.top - 6 : b.bottom + 6 });
  }, []);

  const openList = () => {
    if (disabled || !options.length) return;
    place();
    setActive(Math.max(0, options.findIndex((o) => o.value === current)));
    setOpen(true);
  };
  const close = (focus = true) => { setOpen(false); if (focus) btn.current?.focus(); };
  const choose = (o: Opt) => {
    if (o.disabled) return;
    if (o.value !== current) onChange?.({ target: { value: o.value }, currentTarget: { value: o.value } });
    close();
  };

  useLayoutEffect(() => { if (open) place(); }, [open, place, options.length]);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!btn.current?.contains(e.target as Node) && !list.current?.contains(e.target as Node)) close(false);
    };
    const onMove = () => place();
    document.addEventListener("mousedown", onDown);
    window.addEventListener("resize", onMove);
    window.addEventListener("scroll", onMove, true);
    return () => {
      document.removeEventListener("mousedown", onDown);
      window.removeEventListener("resize", onMove);
      window.removeEventListener("scroll", onMove, true);
    };
  }, [open, place]);
  useEffect(() => {
    if (open) list.current?.querySelector<HTMLElement>(`[data-i="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active, open]);

  const step = (from: number, dir: 1 | -1) => {
    for (let i = 1; i <= options.length; i++) {
      const n = (from + dir * i + options.length) % options.length;
      if (!options[n].disabled) return n;
    }
    return from;
  };
  const onKey = (e: KeyboardEvent) => {
    if (disabled) return;
    if (!open) {
      if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); openList(); }
      return;
    }
    if (e.key === "Escape") { e.preventDefault(); close(); }
    else if (e.key === "Tab") close(false);
    else if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => step(a, 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => step(a, -1)); }
    else if (e.key === "Home") { e.preventDefault(); setActive(step(-1, 1)); }
    else if (e.key === "End") { e.preventDefault(); setActive(step(options.length, -1)); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); if (options[active]) choose(options[active]); }
    else if (e.key.length === 1) {
      const now = Date.now();
      typed.current = { text: (now - typed.current.at < 700 ? typed.current.text : "") + e.key.toLowerCase(), at: now };
      const i = options.findIndex((o) => !o.disabled && o.text.toLowerCase().startsWith(typed.current.text));
      if (i >= 0) setActive(i);
    }
  };

  return (
    <>
      <button ref={btn} type="button" id={id} title={title ?? selected?.text} disabled={disabled} onClick={() => (open ? close(false) : openList())} onKeyDown={onKey}
              role="combobox" aria-haspopup="listbox" aria-expanded={open} aria-controls={listId} aria-label={aria["aria-label"]}
              className={clsx("input relative flex items-center gap-2 !pr-9 text-left disabled:cursor-not-allowed disabled:opacity-60",
                open && "!border-brand-500 ring-4 ring-brand-500/20", className)}>
        <span className={clsx("min-w-0 flex-1 truncate", !selected && "text-slate-400 dark:text-navy-400")}>{selected ? selected.label : "Select..."}</span>
        <ChevronDown className={clsx("pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-brand-600 transition-transform duration-200 dark:text-brand-400", open && "rotate-180")} />
      </button>
      {createPortal(
        <AnimatePresence>
          {open && pos && (
            <motion.ul ref={list} id={listId} role="listbox" aria-label={aria["aria-label"]} tabIndex={-1}
                       initial={{ opacity: 0, y: pos.up ? 6 : -6, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
                       exit={{ opacity: 0, y: pos.up ? 6 : -6, scale: 0.98 }} transition={{ duration: 0.14 }}
                       style={{ position: "fixed", left: pos.left, minWidth: pos.width, maxWidth: pos.maxW, width: "max-content", maxHeight: pos.maxH,
                                ...(pos.up ? { bottom: window.innerHeight - pos.top } : { top: pos.top }) }}
                       className="z-[70] overflow-y-auto rounded-[18px] border border-white/90 bg-[#FFFDF6]/95 p-1.5 shadow-[0_18px_40px_rgba(120,90,10,.22)] backdrop-blur-xl dark:border-white/10 dark:bg-[#141414]/95 dark:shadow-[0_18px_40px_rgba(0,0,0,.7)]">
              {options.map((o, i) => {
                const isSel = o.value === current;
                return (
                  <li key={`${o.value}-${i}`} data-i={i} role="option" aria-selected={isSel} aria-disabled={o.disabled || undefined}
                      onMouseEnter={() => !o.disabled && setActive(i)} onMouseDown={(e) => e.preventDefault()} onClick={() => choose(o)}
                      className={clsx("flex cursor-pointer items-center gap-2 rounded-xl px-3 py-2 text-sm transition-colors",
                        o.disabled && "cursor-not-allowed opacity-40",
                        isSel ? "font-semibold text-slate-900 dark:text-white" : "text-slate-700 dark:text-navy-100",
                        i === active && !o.disabled && "bg-brand-500/15 dark:bg-white/[.09]")}>
                    <span className="min-w-0 flex-1 truncate">{o.label}</span>
                    {isSel && <Check className="h-4 w-4 shrink-0 text-brand-600 dark:text-brand-400" />}
                  </li>
                );
              })}
            </motion.ul>
          )}
        </AnimatePresence>,
        document.body,
      )}
    </>
  );
}
