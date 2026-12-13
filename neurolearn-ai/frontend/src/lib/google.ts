/** Google Identity Services ("Sign in with Google") loader. The script comes from Google; we only receive an ID token. */

interface GsiButtonOptions {
  type?: "standard" | "icon";
  theme?: "outline" | "filled_blue" | "filled_black";
  size?: "large" | "medium" | "small";
  text?: "signin_with" | "signup_with" | "continue_with" | "signin";
  shape?: "rectangular" | "pill" | "circle" | "square";
  logo_alignment?: "left" | "center";
  width?: number;
  locale?: string;
}

interface GsiApi {
  accounts: {
    id: {
      initialize(opts: { client_id: string; callback: (r: { credential: string }) => void; ux_mode?: "popup" | "redirect";
        auto_select?: boolean; cancel_on_tap_outside?: boolean; itp_support?: boolean; use_fedcm_for_prompt?: boolean }): void;
      renderButton(el: HTMLElement, opts: GsiButtonOptions): void;
      disableAutoSelect(): void;
    };
  };
}

declare global {
  interface Window { google?: GsiApi }
}

const SRC = "https://accounts.google.com/gsi/client";
let loading: Promise<GsiApi> | null = null;

export function loadGoogle(): Promise<GsiApi> {
  if (window.google?.accounts?.id) return Promise.resolve(window.google);
  if (loading) return loading;
  loading = new Promise<GsiApi>((resolve, reject) => {
    const s = document.createElement("script");
    s.src = SRC;
    s.async = true;
    s.defer = true;
    s.onload = () => (window.google?.accounts?.id ? resolve(window.google) : reject(new Error("Google sign-in failed to start")));
    s.onerror = () => { loading = null; reject(new Error("Could not reach Google. Check your internet connection.")); };
    document.head.appendChild(s);
  });
  return loading;
}

/** Forget the Google session hint on sign-out so the next visitor is not signed in automatically. */
export function googleSignOut() {
  try { window.google?.accounts.id.disableAutoSelect(); } catch { /* not loaded */ }
}
