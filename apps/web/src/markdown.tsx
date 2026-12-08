// Markdown minimal rendu en éléments React (jamais de HTML injecté) : titres, listes, tableaux, gras, code.
import type { ReactNode } from "react";

function inline(s: string): ReactNode[] {
  return s.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean).map((p, i) =>
    p.startsWith("**") ? <strong key={i}>{p.slice(2, -2)}</strong>
      : p.startsWith("`") ? <code key={i} dir="ltr">{p.slice(1, -1)}</code> : p);
}
const cells = (l: string) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());

export function Markdown({ src }: { src: string }) {
  const lines = (src || "").split(/\r?\n/);
  const out: ReactNode[] = [];
  for (let i = 0; i < lines.length;) {
    const l = lines[i];
    if (/^\s*\|/.test(l) && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1] || "")) {
      const head = cells(l); const rows: string[][] = [];
      i += 2;
      while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(cells(lines[i++]));
      out.push(<div key={i} className="my-2 overflow-x-auto rounded-lg border border-line"><table dir="auto">
        <thead><tr>{head.map((h, k) => <th key={k} scope="col" dir="auto">{inline(h)}</th>)}</tr></thead>
        <tbody>{rows.map((r, k) => <tr key={k}>{r.map((c, j) => <td key={j} dir="auto">{inline(c)}</td>)}</tr>)}</tbody></table></div>);
    } else if (/^\s*([-*]|\d+[.)])\s+/.test(l)) {
      const ordered = /^\s*\d/.test(l); const items: string[] = [];
      while (i < lines.length && /^\s*([-*]|\d+[.)])\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*([-*]|\d+[.)])\s+/, ""));
      const Tag = ordered ? "ol" : "ul";
      out.push(<Tag key={i}>{items.map((x, k) => <li key={k} dir="auto">{inline(x)}</li>)}</Tag>);
    } else if (/^#{1,6}\s/.test(l)) {
      out.push(<h4 key={i} dir="auto">{inline(l.replace(/^#+\s/, ""))}</h4>); i++;
    } else if (l.trim()) {
      const para: string[] = [];
      while (i < lines.length && lines[i].trim() && !/^\s*(\||[-*]\s|\d+[.)]\s|#)/.test(lines[i])) para.push(lines[i++]);
      if (!para.length) para.push(lines[i++]);
      out.push(<p key={i} dir="auto">{inline(para.join(" "))}</p>);
    } else i++;
  }
  return <div className="md" dir="auto">{out}</div>;
}
