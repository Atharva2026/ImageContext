import type { ReactNode } from 'react';

/** Renders the small Markdown subset our templates emit: paragraphs, bullet lists, tables, _italics_. */
export function MiniMarkdown({ source }: { source: string }) {
  const lines = source.split('\n');
  const out: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (line.startsWith('|')) {
      const rows: string[][] = [];
      while (i < lines.length && lines[i].startsWith('|')) {
        if (!/^\|[-|\s]+\|$/.test(lines[i])) rows.push(lines[i].split('|').slice(1, -1).map((c) => c.trim()));
        i++;
      }
      const [head, ...body] = rows;
      out.push(
        <div key={i} className="overflow-x-auto">
          <table className="w-full border-collapse font-mono text-[11.5px]">
            <thead>
              <tr>{head.map((h, k) => <th key={k} className="border-b border-line-2 px-2 py-1 text-left font-normal text-muted">{h}</th>)}</tr>
            </thead>
            <tbody>
              {body.map((r, k) => (
                <tr key={k}>{r.map((c, j) => <td key={j} className="border-b border-line-1 px-2 py-1 text-ink/90">{c}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }
    if (line.startsWith('- ')) {
      const items: string[] = [];
      while (i < lines.length && lines[i].startsWith('- ')) items.push(lines[i++].slice(2));
      out.push(
        <ul key={i} className="space-y-1">
          {items.map((t, k) => (
            <li key={k} className="flex gap-2 text-[13.5px] text-ink/90">
              <span aria-hidden className="mt-[9px] h-1 w-1 shrink-0 rounded-full bg-muted" />
              <span>{t}</span>
            </li>
          ))}
        </ul>,
      );
      continue;
    }
    if (line.trim()) {
      const italic = /^_(.*)_$/.exec(line.trim());
      out.push(
        <p key={i} className={italic ? 'text-[13px] italic text-muted' : 'text-[13.5px] text-ink/90'}>
          {italic ? italic[1] : line}
        </p>,
      );
    }
    i++;
  }
  return <div className="space-y-2">{out}</div>;
}
