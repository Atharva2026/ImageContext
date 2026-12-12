import { useMemo } from 'react';
import { useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Eye } from 'lucide-react';
import * as api from '@/services/api';
import { relativeTime } from '@/lib/format';
import { Wordmark } from '@/components/Wordmark';
import { SerifTitle } from '@/components/SerifTitle';
import { BoxOverlay } from '@/components/BoxOverlay';
import { ColourStrip } from '@/components/ColourStrip';
import { DotSkeleton, EmptyFrame } from '@/components/States';
import { Specimen } from '@/features/analysis/Specimen';
import { HighlightProvider, useHighlight } from '@/features/analysis/highlight';
import { TablesSection } from '@/features/analysis/TablesSection';
import { MiniMarkdown } from '@/features/editor/MiniMarkdown';

/** The read-only page behind a share link. Needs no account; shows nothing but the analysis itself. */
export function SharedPage() {
  const { token = '' } = useParams();
  const q = useQuery({ queryKey: ['shared', token], queryFn: () => api.getShared(token), retry: false, staleTime: 60_000 });

  return (
    <div className="flex min-h-full flex-col">
      <header className="border-b border-line-1 bg-bg">
        <div className="flex min-h-[60px] items-center gap-4 px-4 lg:px-6">
          <Wordmark />
          <span className="inline-flex items-center gap-1.5 font-mono text-[11.5px] text-muted">
            <Eye size={13} aria-hidden /> shared · read-only
          </span>
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-[1240px] flex-1 px-4 pb-16 pt-8 md:px-8">
        {q.isError ? (
          <EmptyFrame title="This link does not open anything.">It may have been turned off by the person who shared it, or the analysis was deleted.</EmptyFrame>
        ) : !q.data ? (
          <DotSkeleton className="h-96" />
        ) : (
          <HighlightProvider>
            <Shared data={q.data} />
          </HighlightProvider>
        )}
      </main>
    </div>
  );
}

function Shared({ data: s }: { data: Awaited<ReturnType<typeof api.getShared>> }) {
  const numbers = useMemo(() => new Map(s.elements.map((e, i) => [e.id, i + 1])), [s.elements]);
  const { select, selectedId, setHover, hoveredId } = useHighlight();
  const blocks = s.blocks.filter((b) => b.content.trim() && !['summary', 'elements', 'notes'].includes(b.path));
  const base = s.image.filename.replace(/\.\w+$/, '');

  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
      <section className="min-w-0 space-y-5">
        <div>
          <p className="label-mono">
            {s.image.filename} · analysed {relativeTime(s.analysedAt)} · v{s.version}
          </p>
          <SerifTitle text={s.title} className="mt-2 text-[34px] md:text-[44px]" />
          <p className="mt-3 max-w-2xl font-serif text-[20px] leading-snug text-ink/90">{s.summary}</p>
        </div>
        <div className="lighttable rounded-card border border-line-1 p-5">
          <Specimen image={s.image} alt={`${s.image.filename}: ${s.summary}`}>
            <BoxOverlay elements={s.elements} numbers={numbers} onBoxClick={(id) => select(selectedId === id ? null : id)} />
          </Specimen>
        </div>
        <ColourStrip palette={s.palette} />
      </section>

      <aside className="min-w-0 space-y-8">
        <section aria-labelledby="sh-elements">
          <h2 id="sh-elements" className="label-mono mb-2">
            Elements · {s.elements.length}
          </h2>
          <ol className="-mx-2 max-h-[420px] overflow-auto">
            {s.elements.map((e, i) => (
              <li key={e.id}>
                <button
                  type="button"
                  onMouseEnter={() => setHover(e.id, 'list')}
                  onMouseLeave={() => setHover(null)}
                  onClick={() => select(selectedId === e.id ? null : e.id)}
                  className={`flex w-full items-baseline gap-3 rounded-ctl px-2 py-1.5 text-left text-[13.5px] ${hoveredId === e.id || selectedId === e.id ? 'bg-raised' : ''}`}
                >
                  <span className="w-6 shrink-0 font-mono text-[11px] text-muted">{i + 1}</span>
                  <span className="min-w-0 flex-1 truncate text-ink">{e.label}</span>
                  <span className="font-mono text-[11px] text-muted">{e.kind}</span>
                </button>
              </li>
            ))}
          </ol>
        </section>
        <TablesSection tables={s.tables} baseName={base} />
        {blocks.map((b) => (
          <section key={b.path} aria-label={b.title}>
            <h2 className="label-mono mb-2">{b.title}</h2>
            <div className="text-[13.5px] leading-relaxed text-ink/90">
              <MiniMarkdown source={b.content} />
            </div>
          </section>
        ))}
      </aside>
    </div>
  );
}
