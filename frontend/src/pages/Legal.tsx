import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Logo } from "../components/Logo";

const UPDATED = "13 December 2026";

function Page({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="min-h-[100dvh] px-4 pb-16 pt-[calc(20px+env(safe-area-inset-top,0px))]">
      <div className="mx-auto max-w-3xl">
        <div className="mb-6 flex items-center justify-between gap-3">
          <Logo />
          <Link to="/login" className="btn-ghost !py-2 text-sm"><ArrowLeft className="h-4 w-4" /> Back</Link>
        </div>
        <article className="card card-pad space-y-5 text-sm leading-relaxed [&_h2]:mt-7 [&_h2]:text-base [&_h2]:font-bold [&_li]:ml-5 [&_li]:list-disc [&_ul]:space-y-1.5">
          <header>
            <h1 className="text-2xl font-extrabold tracking-tight">{title}</h1>
            <p className="muted mt-1 text-xs">Last updated {UPDATED}</p>
          </header>
          {children}
          <p className="muted border-t border-slate-200 pt-4 text-xs dark:border-white/10">
            See also: <Link className="font-semibold text-brand-600 hover:underline dark:text-brand-400" to="/privacy">Privacy Policy</Link>
            {" · "}<Link className="font-semibold text-brand-600 hover:underline dark:text-brand-400" to="/terms">Terms of Service</Link>
          </p>
        </article>
      </div>
    </div>
  );
}

export function Privacy() {
  return (
    <Page title="Privacy Policy">
      <p>
        Learnix AI ("Learnix", "we") is a self-learning knowledge platform. This policy explains what information Learnix
        collects when you use this site or the Learnix Android app, how it is used, and the choices you have.
      </p>

      <h2>Information we collect</h2>
      <ul>
        <li><b>Account details:</b> your name, email address and role. If you sign up with a password, only a secure
          (bcrypt) hash of it is stored, never the password itself.</li>
        <li><b>Google sign-in:</b> if you choose "Sign in with Google", Google shares your name, email address and Google
          account ID with Learnix. We use these only to create and sign in to your Learnix account. We do not receive your
          Google password and do not access your Gmail, Drive, contacts or any other Google data.</li>
        <li><b>Content you add:</b> documents and text you upload, the knowledge extracted from them, your conversations with
          the AI assistant, feedback you give on answers, and datasets or models you create.</li>
        <li><b>Security and activity logs:</b> records such as sign-ins, account changes and administrator actions, including
          the time and IP address, used to keep accounts secure.</li>
      </ul>

      <h2>How we use it</h2>
      <ul>
        <li>To provide Learnix: sign you in, store and search your knowledge, and answer your questions.</li>
        <li>To keep the service secure, prevent abuse (for example rate limiting) and fix problems.</li>
        <li>We do <b>not</b> sell your information, show ads, or use it for advertising or tracking.</li>
      </ul>

      <h2>AI answers and third-party services</h2>
      <p>
        To write an answer, Learnix sends your question, the most relevant passages from the knowledge base and recent
        messages from the same conversation to an AI provider: <b>Groq</b> or <b>Google Gemini</b> (and Anthropic Claude if
        enabled by the administrator). These providers process the request to generate the answer under their own terms and
        privacy policies. If no provider is available, Learnix answers using only its built-in, on-server method.
      </p>
      <p>Learnix also relies on these services to run:</p>
      <ul>
        <li><b>Render</b> - hosts the Learnix website and server.</li>
        <li><b>Supabase</b> - hosts the database that stores accounts, knowledge and conversations.</li>
        <li><b>Google</b> - provides "Sign in with Google" when you choose to use it.</li>
      </ul>

      <h2>Cookies and local storage</h2>
      <p>
        Learnix stores your sign-in session and display preferences (such as light or dark mode) in your browser's local
        storage. We do not use advertising or analytics cookies. Google's sign-in button may set its own cookies when you
        use it.
      </p>

      <h2>How long we keep information</h2>
      <p>
        Your account and content are kept until you or an administrator delete them. Deleting an account removes it from
        Learnix; security logs may be kept for a limited time to protect the service.
      </p>

      <h2>Your choices and rights</h2>
      <ul>
        <li>You can view and update your name, email and password in <b>Settings</b>.</li>
        <li>You can delete conversations and knowledge you added.</li>
        <li>You can ask the Learnix administrator to export or delete your account and data.</li>
        <li>You can stop using Google sign-in at any time and remove Learnix's access from your Google Account settings
          (myaccount.google.com/permissions).</li>
      </ul>

      <h2>Security</h2>
      <p>
        Connections use HTTPS, passwords are hashed, sessions are signed tokens that expire, and access is limited by role.
        No system is perfectly secure, so please use a strong, unique password.
      </p>

      <h2>Children</h2>
      <p>Learnix is not intended for children under 13, and we do not knowingly collect their information.</p>

      <h2>Changes</h2>
      <p>If this policy changes, the new version will be posted on this page with a new "Last updated" date.</p>

      <h2>Contact</h2>
      <p>For privacy questions or requests, contact the Learnix AI administrator at the support email shown on the Google
        sign-in screen for Learnix AI.</p>
    </Page>
  );
}

export function Terms() {
  return (
    <Page title="Terms of Service">
      <p>By creating an account or using Learnix AI ("Learnix"), on the web or in the Android app, you agree to these terms.</p>

      <h2>Your account</h2>
      <ul>
        <li>Give accurate information and keep your password private. You are responsible for activity on your account.</li>
        <li>Administrators may approve, change, disable or delete accounts to keep the service working and secure.</li>
      </ul>

      <h2>Your content</h2>
      <ul>
        <li>You keep ownership of the documents and text you add. You give Learnix permission to store and process them
          only to provide the service to you and other members of your Learnix workspace.</li>
        <li>Only upload content you have the right to use. Do not upload content that is illegal, infringes others' rights,
          or contains other people's sensitive personal information without permission.</li>
      </ul>

      <h2>Acceptable use</h2>
      <ul>
        <li>Do not try to break, overload or gain unauthorised access to Learnix or other users' accounts.</li>
        <li>Do not use Learnix to create harmful, abusive or unlawful material.</li>
      </ul>

      <h2>AI answers</h2>
      <p>
        Answers are generated automatically from your knowledge base and AI models and can be incomplete or wrong. Check
        important information yourself. Learnix does not give professional financial, trading, investment, legal or medical
        advice; any such content is for information only.
      </p>

      <h2>Availability</h2>
      <p>
        Learnix is provided "as is", without warranties. It may be changed, paused or discontinued, and may be unavailable
        at times (for example while the server starts up). Keep your own copies of important files.
      </p>

      <h2>Limitation of liability</h2>
      <p>To the extent allowed by law, Learnix and its operators are not liable for indirect or consequential losses, or for
        decisions made based on its answers.</p>

      <h2>Changes</h2>
      <p>These terms may be updated; the new version will be posted here. Continuing to use Learnix means you accept them.</p>

      <h2>Contact</h2>
      <p>Questions about these terms can be sent to the Learnix AI administrator at the support email shown on the Google
        sign-in screen for Learnix AI.</p>
    </Page>
  );
}
