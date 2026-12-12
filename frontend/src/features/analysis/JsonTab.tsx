import { useState, type ReactNode } from 'react';
import { Check, Copy } from 'lucide-react';
import type { AnalysisRecord } from '@/types';
import { copyText } from '@/lib/download';

const TOKEN = /("(?:\\.|[^"\\])*")(\s*:)?|\b(true|false|null)\b|(-?\d+(?:\.\d+)?)/g;

function highlight(json: string) {
  const out: ReactNode[] = [];
  let last = 0;
  let k = 0;
  for (const m of json.matchAll(TOKEN)) {
    out.push(json.slice(last, m.index));
    const [whole, str, colon, kw, num] = m;
    if (str) out.push(<span key={k++} className={colon ? 'text-sky' : 'text-lime/90'}>{str}</span>, colon ?? '');
    else if (kw) out.push(<span key={k++} className="text-violet">{kw}</span>);
    else if (num) out.push(<span key={k++} className="text-amber">{num}</span>);
    else out.push(whole);
    last = (m.index ?? 0) + whole.length;
  }
  out.push(json.slice(last));
  return out;
}

export function JsonTab({ analysis }: { analysis: AnalysisRecord }) {
  const [copied, setCopied] = useState(false);
  const { overrides: _o, chat: _c, ...doc } = analysis;
  const json = JSON.stringify(doc, null, 2);
  return (
    <div className="p-5">
      <div className="mb-2 flex items-center justify-between">
        <p className="font-mono text-[11px] text-muted">context.json · schema {analysis.schemaVersion} · source of truth</p>
        <button
          type="button"
          className="btn-quiet !min-h-[40px] !px-2.5 !text-[12px]"
          onClick={async () => {
            await copyText(json);
            setCopied(true);
            setTimeout(() => setCopied(false), 1400);
          }}
        >
          {copied ? <Check size={14} className="text-lime" aria-hidden /> : <Copy size={14} aria-hidden />}
          <span aria-live="polite">{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className="thin-scroll overflow-auto rounded-card border border-line-1 bg-bg p-3 font-mono text-[11.5px] leading-[1.6] text-muted">
        <code>{highlight(json)}</code>
      </pre>
    </div>
  );
}
