import { useEffect, useState } from "react";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

let deferred: BeforeInstallPromptEvent | null = null;
const listeners = new Set<() => void>();

export function registerServiceWorker() {
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferred = e as BeforeInstallPromptEvent;
    listeners.forEach((l) => l());
  });
  window.addEventListener("appinstalled", () => {
    deferred = null;
    listeners.forEach((l) => l());
  });
  // Only in production builds: the Vite dev server serves modules that must not be cached.
  if ("serviceWorker" in navigator && import.meta.env.PROD) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch((err) => console.warn("SW registration failed", err));
    });
  }
}

export function isStandalone(): boolean {
  return window.matchMedia("(display-mode: standalone)").matches ||
    (navigator as unknown as { standalone?: boolean }).standalone === true;
}

/** Returns an install() function when the browser offers PWA installation. */
export function useInstallPrompt() {
  const [available, setAvailable] = useState(!!deferred);
  useEffect(() => {
    const l = () => setAvailable(!!deferred);
    listeners.add(l);
    return () => {
      listeners.delete(l);
    };
  }, []);
  const install = async () => {
    if (!deferred) return false;
    await deferred.prompt();
    const { outcome } = await deferred.userChoice;
    deferred = null;
    setAvailable(false);
    return outcome === "accepted";
  };
  return { available, install, installed: isStandalone() };
}

/** Signed Android app (Trusted Web Activity) served by the backend. */
export const APK_URL = "/download/Learnix-AI.apk";

export function devicePlatform(): "android" | "ios" | "desktop" {
  const ua = navigator.userAgent || "";
  if (/android/i.test(ua)) return "android";
  // iPadOS 13+ reports itself as a Mac; touch support tells them apart.
  if (/iphone|ipad|ipod/i.test(ua) || (/macintosh/i.test(ua) && navigator.maxTouchPoints > 1)) return "ios";
  return "desktop";
}

/** True inside the Learnix Android app (it opens the site with ?app=android, remembered for the session). */
export function inAndroidApp(): boolean {
  try {
    if (sessionStorage.getItem("lx-app") === "1") return true;
  } catch { /* storage blocked */ }
  return document.referrer.startsWith("android-app://com.learnix.ai");
}

export type InstallKind = "apk" | "ios" | "prompt" | "none";

/** What "Install app" should do on this device. */
export function useInstallKind() {
  const { available, install, installed } = useInstallPrompt();
  const inApp = installed || inAndroidApp();
  const p = devicePlatform();
  const kind: InstallKind = inApp ? "none" : p === "android" ? "apk" : p === "ios" ? "ios" : available ? "prompt" : "none";
  return { kind, installed: inApp, install };
}
