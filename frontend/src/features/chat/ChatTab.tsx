import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ArrowUp } from 'lucide-react';
import type { AnalysisRecord } from '@/types';
import * as api from '@/services/api';
import { elementColor } from '@/lib/layers';
import { useOnline } from '@/lib/online';
import { useHighlight } from '@/features/analysis/highlight';
import { DotSkeleton } from '@/components/States';

const SUGGESTIONS = ['What is the primary action?', 'List every piece of text', 'Which items are uncertain?'];

export function ChatTab({ analysis }: { analysis: AnalysisRecord }) {
  const qc = useQueryClient();
  const online = useOnline();
  const [text, setText] = useState('');
  const end = useRef<HTMLDivElement>(null);
  const send = useMutation({
    mutationFn: (q: string) => api.sendChat(analysis.id, q),
    onSuccess: (msgs) =>
      qc.setQueryData<AnalysisRecord>(['analysis', analysis.id], (a) => (a ? { ...a, chat: [...a.chat, ...msgs] } : a)),
  });
  useEffect(() => {
    end.current?.scrollIntoView({ block: 'nearest' });
  }, [analysis.chat.length, send.isPending]);

  const submit = (e?: FormEvent, q = text) => {
    e?.preventDefault();
    if (!q.trim() || send.isPending) return;
    send.mutate(q.trim());
    setText('');
  };

  return (
    <div className="flex h-full min-h-[420px] flex-col">
      <div className="flex-1 space-y-5 p-5" aria-live="polite">
        {analysis.chat.length === 0 && !send.isPending && (
          <div>
            <p className="font-serif text-[22px] leading-snug text-ink">Ask about this image. Answers point at the regions they come from.</p>
            <div className="mt-4 flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" disabled={!online} onClick={() => submit(undefined, s)} className="min-h-[40px] rounded-chip border border-line-2 px-3 text-[12.5px] text-muted transition-colors hover:border-line-3 hover:text-ink">
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {analysis.chat.map((m) => (
          <div key={m.id}>
            <p className="label-mono mb-1">{m.role === 'user' ? 'You' : 'Context'}</p>
            {m.role === 'user' ? (
              <p className="text-[14px] text-ink">{m.content}</p>
            ) : (
              <p className="text-[14px] leading-relaxed text-ink/90">
                <CitedText text={m.content} analysis={analysis} />
              </p>
            )}
          </div>
        ))}
        {send.isPending && (
          <div>
            <p className="label-mono mb-2">Context</p>
            <DotSkeleton className="h-10" />
          </div>
        )}
        <div ref={end} />
      </div>
      <form onSubmit={submit} className="sticky bottom-0 border-t border-line-1 bg-panel p-3">
        <div className="flex items-end gap-2 rounded-card border border-line-2 bg-bg p-1.5 focus-within:border-lime">
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) submit(e);
            }}
            rows={1}
            disabled={!online}
            placeholder={online ? 'Ask about this image…' : 'Chat is paused while offline'}
            aria-label="Ask about this image"
            className="max-h-32 min-h-[40px] flex-1 resize-none bg-transparent px-2 py-2 text-[14px] text-ink placeholder:text-muted focus:outline-none"
          />
          <button type="submit" aria-label="Send" disabled={!text.trim() || send.isPending || !online} className="flex h-10 w-10 items-center justify-center rounded-ctl bg-lime text-bg disabled:opacity-40">
            <ArrowUp size={17} aria-hidden />
          </button>
        </div>
      </form>
    </div>
  );
}

/** Turns [el_7] markers into chips that light up the matching box on hover. */
function CitedText({ text, analysis }: { text: string; analysis: AnalysisRecord }) {
  const { setHover, select } = useHighlight();
  const parts = text.split(/(\[el_\d+\])/g);
  return (
    <>
      {parts.map((p, i) => {
        const m = /^\[(el_\d+)\]$/.exec(p);
        if (!m) return <span key={i}>{p}</span>;
        const el = analysis.elements.find((e) => e.id === m[1]);
        if (!el) return <span key={i}>{p}</span>;
        const n = analysis.elements.indexOf(el) + 1;
        return (
          <button
            key={i}
            type="button"
            onMouseEnter={() => setHover(el.id, 'chat')}
            onMouseLeave={() => setHover(null)}
            onFocus={() => setHover(el.id, 'chat')}
            onBlur={() => setHover(null)}
            onClick={() => select(el.id)}
            aria-label={`Element ${n}: ${el.label}`}
            className="mx-0.5 inline-flex h-6 items-center gap-1 rounded-chip border border-line-3 px-2 align-middle font-mono text-[11px] text-ink transition-colors hover:border-current"
            style={{ color: elementColor(el) }}
          >
            <span aria-hidden className="h-1.5 w-1.5 rounded-full" style={{ background: elementColor(el) }} />
            <span className="text-ink">{el.id}</span>
          </button>
        );
      })}
    </>
  );
}
