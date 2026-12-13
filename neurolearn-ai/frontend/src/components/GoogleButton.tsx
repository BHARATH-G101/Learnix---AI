import { Loader2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { loadGoogle } from "../lib/google";
import { useTheme } from "../lib/theme";

let providers: Promise<{ google_client_id: string | null }> | null = null;
const getProviders = () => (providers ??= api.get<{ google_client_id: string | null }>("/auth/providers").catch(() => {
  providers = null;
  return { google_client_id: null };
}));

/**
 * "Sign in / Sign up with Google". Renders nothing unless the server has GOOGLE_CLIENT_ID set.
 * Google returns a signed ID token; `onCredential` sends it to the backend, which verifies it.
 */
export function GoogleButton({ mode, onCredential, disabled }:
  { mode: "login" | "register"; onCredential: (credential: string) => void | Promise<void>; disabled?: boolean }) {
  const { theme } = useTheme();
  const box = useRef<HTMLDivElement>(null);
  const handler = useRef(onCredential);
  handler.current = onCredential;
  const [clientId, setClientId] = useState<string | null | undefined>(undefined);
  const [error, setError] = useState("");

  useEffect(() => { void getProviders().then((p) => setClientId(p.google_client_id)); }, []);

  useEffect(() => {
    if (!clientId || !box.current) return;
    let cancelled = false;
    loadGoogle().then((g) => {
      if (cancelled || !box.current) return;
      g.accounts.id.initialize({
        client_id: clientId,
        callback: (r) => void handler.current(r.credential),
        ux_mode: "popup",
        auto_select: false,
        cancel_on_tap_outside: true,
        itp_support: true,
      });
      box.current.innerHTML = "";
      g.accounts.id.renderButton(box.current, {
        type: "standard",
        theme: theme === "dark" ? "filled_black" : "outline",
        size: "large",
        shape: "pill",
        text: mode === "register" ? "signup_with" : "signin_with",
        logo_alignment: "center",
        width: Math.min(400, Math.max(220, Math.floor(box.current.parentElement?.clientWidth ?? 320))),
      });
      setError("");
    }).catch((e: Error) => !cancelled && setError(e.message));
    return () => { cancelled = true; };
  }, [clientId, mode, theme]);

  if (clientId === null) return null; // Google sign-in not configured on the server
  return (
    <div className="mt-5">
      <div className="mb-5 flex items-center gap-3 text-xs">
        <span className="h-px flex-1 bg-slate-300/70 dark:bg-white/10" />
        <span className="muted font-medium uppercase tracking-wider">or</span>
        <span className="h-px flex-1 bg-slate-300/70 dark:bg-white/10" />
      </div>
      <div className={disabled ? "pointer-events-none opacity-60" : undefined}>
        {clientId === undefined && <div className="flex justify-center py-2"><Loader2 className="h-5 w-5 animate-spin text-brand-500" /></div>}
        <div ref={box} className="flex min-h-[44px] justify-center" aria-label={mode === "register" ? "Sign up with Google" : "Sign in with Google"} />
      </div>
      {error && <p className="mt-2 text-center text-xs text-rose-500">{error}</p>}
    </div>
  );
}
