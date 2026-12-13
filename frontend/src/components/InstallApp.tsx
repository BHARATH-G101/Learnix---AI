import { useState } from "react";
import { Download, PlusSquare, Share } from "lucide-react";
import { APK_URL, useInstallKind } from "../lib/pwa";
import { useToast } from "../lib/toast";
import { Modal } from "./ui";

/** One "Install app" action for every device: Android downloads the APK, iPhone/iPad shows
 *  Add to Home Screen steps, desktop Chrome/Edge uses the browser's install prompt. */
export function useInstallApp() {
  const { kind, installed, install } = useInstallKind();
  const toast = useToast();
  const [iosOpen, setIosOpen] = useState(false);

  const start = async () => {
    if (kind === "apk") {
      const a = document.createElement("a");
      a.href = APK_URL;
      a.download = "Learnix-AI.apk";
      document.body.appendChild(a);
      a.click();
      a.remove();
      toast.info("Downloading Learnix AI", "When it finishes, open Learnix-AI.apk and tap Install. If Android asks, allow installs from your browser.");
    } else if (kind === "ios") {
      setIosOpen(true);
    } else if (kind === "prompt") {
      if (await install()) toast.success("Learnix AI installed", "Launch it from your desktop or start menu.");
    }
  };

  const modal = (
    <Modal open={iosOpen} onClose={() => setIosOpen(false)} title="Install on iPhone / iPad">
      <ol className="space-y-3 text-sm">
        <li className="flex items-start gap-3"><span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brand-500/20 font-bold">1</span>
          <span>In <b>Safari</b>, tap the <b>Share</b> button <Share className="inline h-4 w-4 align-[-2px]" /> at the bottom of the screen.</span></li>
        <li className="flex items-start gap-3"><span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brand-500/20 font-bold">2</span>
          <span>Scroll down and tap <b>Add to Home Screen</b> <PlusSquare className="inline h-4 w-4 align-[-2px]" />, then <b>Add</b>.</span></li>
      </ol>
      <p className="muted mt-4 text-xs">Apple only allows apps from the App Store, so on iPhone Learnix installs this way and opens full-screen like an app.</p>
    </Modal>
  );

  return { kind, installed, start, modal, icon: Download };
}
