import { Fragment, lazy, Suspense, type ReactNode } from "react";

// Diagram/chart renderers load only when an answer contains one (keeps the chat light).
const MermaidDiagram = lazy(() => import("./ChatVisuals").then((m) => ({ default: m.MermaidDiagram })));
const ChatChart = lazy(() => import("./ChatVisuals").then((m) => ({ default: m.ChatChart })));
const visualFallback = <div className="my-3 h-40 animate-pulse rounded-2xl bg-brand-500/5" aria-label="Loading visual" />;

/**
 * Safe Markdown renderer for chat answers (no raw HTML).
 * Renders headings (any level), lists, numbered lists, code blocks, tables, quotes, dividers, bold/italic, links and
 * citations, and quietly removes decoration models sometimes add (lines of ### / --- / |||| / \\\\, escaped symbols,
 * LaTeX delimiters) so answers read cleanly.
 */
const ESC = "\u0000"; // marks an escaped character so it is shown literally, not treated as formatting

const LIST = /^\s*([-*+•]|\d+[.)])\s+/;
const HR = /^\s*([-*_=~])(\s*\1){2,}\s*$/;                   // --- *** ___ === ~~~
const JUNK_RE = /^\s*[#|\\/*=~_^`.+-]{2,}\s*$/;               // ####, ||||, \\\\, ////, ***** lines on their own
const JUNK = { test: (l: string) => JUNK_RE.test(l.split(ESC).join("")) };
const TABLE_SEP = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

function clean(text: string) {
  return text
    .replace(/\r/g, "")
    .replace(/\\\(|\\\)|\\\[|\\\]/g, "")                            // LaTeX \( \) \[ \] (before escapes)
    .replace(/\$\$([^$]+)\$\$/g, "$1")
    .replace(/\\([!-/:-@[-`{-~])/g, (_, c) => ESC + c);         // \* \# \| \$ ... -> shown literally
}

const cells = (row: string) => row.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());

export function Markdown({ text, onCite }: { text: string; onCite?: (n: number) => void }) {
  const blocks: ReactNode[] = [];
  const lines = clean(text).split("\n");
  let i = 0;
  let key = 0;
  const startsBlock = (l: string) =>
    /^\s*#{1,6}\s/.test(l) || l.startsWith("```") || LIST.test(l) || HR.test(l) || JUNK.test(l) || /^\s*>/.test(l) || /^\s*\|.*\|\s*$/.test(l);

  while (i < lines.length) {
    const line = lines[i];
    if (line.trim().startsWith("```")) {
      const lang = line.trim().slice(3).trim().toLowerCase();
      const code: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) code.push(lines[i++]);
      i++;
      const body = code.join("\n").split(ESC).join("");
      if (lang === "mermaid") blocks.push(<Suspense key={key++} fallback={visualFallback}><MermaidDiagram code={body} /></Suspense>);
      else if (lang === "chart") blocks.push(<Suspense key={key++} fallback={visualFallback}><ChatChart code={body} /></Suspense>);
      else blocks.push(<pre key={key++}><code>{body}</code></pre>);
      continue;
    }
    const h = /^\s*(#{1,6})\s+(.*?)\s*#*\s*$/.exec(line);
    if (h) {
      const level = h[1].length;
      const Tag = level <= 2 ? "h3" : "h4";
      if (h[2].trim()) blocks.push(<Tag key={key++}>{inline(h[2], onCite)}</Tag>);
      i++;
      continue;
    }
    if (HR.test(line)) {
      // a divider between sections reads as extra space; never stack two
      if (blocks.length && i + 1 < lines.length) blocks.push(<div key={key++} className="h-1" aria-hidden />);
      i++;
      continue;
    }
    if (JUNK.test(line)) { i++; continue; }
    // Tables: | a | b |  +  |---|---|
    if (/^\s*\|.*\|\s*$/.test(line) && i + 1 < lines.length && TABLE_SEP.test(lines[i + 1])) {
      const head = cells(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i]) && !JUNK.test(lines[i])) {
        const r = cells(lines[i++]);
        if (r.some(Boolean)) rows.push(r); // skip empty decoration rows like ||||||
      }
      blocks.push(
        <div key={key++} className="chat-table">
          <table>
            <thead><tr>{head.map((c, j) => <th key={j}>{inline(c, onCite)}</th>)}</tr></thead>
            <tbody>{rows.map((r, ri) => <tr key={ri}>{head.map((_, j) => <td key={j}>{inline(r[j] ?? "", onCite)}</td>)}</tr>)}</tbody>
          </table>
        </div>,
      );
      continue;
    }
    if (/^\s*\|.*\|\s*$/.test(line)) {
      // a stray pipe row without a header separator: show its cells as plain text
      blocks.push(<p key={key++}>{inline(cells(line).filter(Boolean).join(" · "), onCite)}</p>);
      i++;
      continue;
    }
    if (/^\s*>/.test(line)) {
      const q: string[] = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) q.push(lines[i++].replace(/^\s*>\s?/, ""));
      blocks.push(<blockquote key={key++}>{inline(q.join(" "), onCite)}</blockquote>);
      continue;
    }
    if (LIST.test(line)) {
      const ordered = /^\s*\d+[.)]/.test(line);
      const items: { text: string; sub: boolean }[] = [];
      while (i < lines.length && (LIST.test(lines[i]) || (lines[i].trim() && /^\s{2,}\S/.test(lines[i]) && items.length))) {
        const l = lines[i];
        if (LIST.test(l)) items.push({ text: l.replace(LIST, ""), sub: /^\s{2,}/.test(l) });
        else items[items.length - 1].text += " " + l.trim(); // wrapped continuation line
        i++;
      }
      const L = ordered ? "ol" : "ul";
      blocks.push(
        <L key={key++}>
          {items.map((it, j) => <li key={j} className={it.sub ? "ml-4 list-[circle]" : undefined}>{inline(it.text, onCite)}</li>)}
        </L>,
      );
      continue;
    }
    if (!line.trim()) { i++; continue; }
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !startsBlock(lines[i])) para.push(lines[i++]);
    if (!para.length) { i++; continue; }
    blocks.push(<p key={key++}>{inline(para.join(" "), onCite)}</p>);
  }
  return <div className="prose-chat">{blocks}</div>;
}

function inline(src: string, onCite?: (n: number) => void): ReactNode[] {
  const s = src.trim();
  const out: ReactNode[] = [];
  const re = /(\*\*\*[^*]+\*\*\*|\*\*[^*]+\*\*|__[^_]+__|(?<![\w])_(?=\S)[^\n]+?(?<=\S)_(?![\w])|\*(?=\S)[^*\n]+?(?<=\S)\*|`[^`]+`|\[\d+(?:\s*,\s*\d+)*\]|\[[^\]]+\]\((https?:\/\/[^)\s]+)\))/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let k = 0;
  const text = (t: string) => t.replace(/\*{2,}|_{3,}|#{2,}/g, "").split(ESC).join(""); // drop orphan markers
  while ((m = re.exec(s))) {
    if (m.index > last) out.push(<Fragment key={k++}>{text(s.slice(last, m.index))}</Fragment>);
    const t = m[0];
    if (t.startsWith("***")) out.push(<strong key={k++}>{inline(t.slice(3, -3), onCite)}</strong>);
    else if (t.startsWith("**") || t.startsWith("__")) out.push(<strong key={k++}>{inline(t.slice(2, -2), onCite)}</strong>);
    else if (t.startsWith("`")) out.push(<code key={k++}>{t.slice(1, -1).split(ESC).join("")}</code>);
    else if (/^\[\d/.test(t) && !t.includes("](")) {
      for (const n of t.slice(1, -1).split(",").map((x) => Number(x.trim()))) {
        out.push(
          <button key={k++} type="button" onClick={() => onCite?.(n)}
                  className="mx-0.5 inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-md bg-brand-500/15 px-1 align-text-top text-[10px] font-bold text-brand-600 hover:bg-brand-500/30 dark:text-brand-400">
            {n}
          </button>,
        );
      }
    } else if (t.startsWith("[")) {
      const label = t.slice(1, t.indexOf("]"));
      out.push(<a key={k++} href={m[2]} target="_blank" rel="noreferrer noopener">{text(label)}</a>);
    } else out.push(<em key={k++}>{inline(t.slice(1, -1), onCite)}</em>);
    last = m.index + t.length;
  }
  if (last < s.length) out.push(<Fragment key={k++}>{text(s.slice(last))}</Fragment>);
  return out;
}
