import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeftRight } from 'lucide-react';
import type { Box2D, CompareResult, CompareSide, Element } from '@/types';
import * as api from '@/services/api';
import { boxToStyle } from '@/lib/boxToStyle';
import { cn } from '@/lib/cn';
import { relativeTime } from '@/lib/format';
import { TopBar } from '@/components/AppShell';
import { SerifTitle } from '@/components/SerifTitle';
import { DotSkeleton, EmptyFrame } from '@/components/States';
import { Specimen } from '@/features/analysis/Specimen';

const TONE = {
  added: { color: 'rgb(var(--c-lime))', label: 'Added', text: 'text-lime' },
  changed: { color: 'rgb(var(--c-amber))', label: 'Changed', text: 'text-amber' },
  removed: { color: 'rgb(var(--c-violet))', label: 'Removed', text: 'text-violet' },
} as const;
type Tone = keyof typeof TONE;
type Mark = { key: string; box: Box2D | null; tone: Tone };

const CHANGE_WORDS = { text: 'new text', moved: 'moved', resized: 'resized', kind: 'new kind' } as const;

/** Two analyses side by side: what was added, removed, relabelled, moved or resized. */
export function ComparePage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const before = params.get('before') ?? '';
  const after = params.get('after') ?? '';
  const [hover, setHover] = useState<string | null>(null);
  const q = useQuery({ queryKey: ['compare', before, after], queryFn: () => api.compareAnalyses(before, after), enabled: !!before && !!after });

  if (!before || !after || q.isError)
    return (
      <Shell>
        <EmptyFrame title={q.isError ? 'These two cannot be compared.' : 'Pick two analyses to compare.'} action={<Link to="/library" className="btn-ghost">Open the library</Link>}>
          {q.isError ? q.error.message : 'Open an analysis and choose “Compare with…”.'}
        </EmptyFrame>
      </Shell>
    );
  if (!q.data)
    return (
      <Shell>
        <DotSkeleton className="h-80" />
      </Shell>
    );

  const c = q.data;
  const marksBefore: Mark[] = [
    ...c.removed.map((e) => ({ key: `r:${e.id}`, box: e.box_2d, tone: 'removed' as const })),
    ...c.changed.map((x, i) => ({ key: `c:${i}`, box: x.before.box_2d, tone: 'changed' as const })),
  ];
  const marksAfter: Mark[] = [
    ...c.added.map((e) => ({ key: `a:${e.id}`, box: e.box_2d, tone: 'added' as const })),
    ...c.changed.map((x, i) => ({ key: `c:${i}`, box: x.after.box_2d, tone: 'changed' as const })),
  ];

  return (
    <Shell>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="label-mono">Compare</p>
          <SerifTitle text="What {changed}." className="mt-2 text-[40px] md:text-[52px]" />
        </div>
        <button type="button" className="btn-ghost" onClick={() => navigate(`/compare?before=${after}&after=${before}`, { replace: true })}>
          <ArrowLeftRight size={15} aria-hidden /> Swap before and after
        </button>
      </div>

      {!c.sameMode && (
        <p className="mt-4 max-w-2xl rounded-ctl border border-amber/40 px-3 py-2 text-[13px] text-amber">
          These were analysed as different kinds of image ({c.before.mode} and {c.after.mode}), so most elements will not line up.
        </p>
      )}

      <section aria-labelledby="changes-h" className="mt-6 max-w-3xl">
        <h2 id="changes-h" className="sr-only">Summary of changes</h2>
        <ul className="space-y-1 text-[15px] leading-relaxed text-ink">
          {c.summary.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
        <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 font-mono text-[12px] text-muted">
          {(['added', 'changed', 'removed'] as const).map((t) => (
            <span key={t} className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-[2px] border-2" style={{ borderColor: TONE[t].color }} aria-hidden />
              {c[t].length} {TONE[t].label.toLowerCase()}
            </span>
          ))}
          <span>{c.unchanged} unchanged</span>
        </p>
      </section>

      <div className="mt-8 grid gap-8 lg:grid-cols-2">
        <Side label="Before" side={c.before} marks={marksBefore} hover={hover} onHover={setHover} />
        <Side label="After" side={c.after} marks={marksAfter} hover={hover} onHover={setHover} />
      </div>

      <ChangeList c={c} hover={hover} onHover={setHover} />
    </Shell>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <>
      <TopBar />
      <main id="main" className="mx-auto w-full max-w-[1320px] flex-1 px-4 pb-16 pt-8 md:px-8 md:pt-12">
        {children}
      </main>
    </>
  );
}

function Side({ label, side, marks, hover, onHover }: { label: string; side: CompareSide; marks: Mark[]; hover: string | null; onHover: (k: string | null) => void }) {
  return (
    <figure className="lighttable min-w-0 rounded-card border border-line-1 p-5">
      <figcaption className="mb-4 flex items-baseline justify-between gap-3">
        <span className="min-w-0">
          <span className="label-mono">{label}</span>{' '}
          <Link to={`/analyses/${side.id}`} className="truncate text-[14px] text-ink hover:underline">
            {side.title}
          </Link>
        </span>
        <span className="shrink-0 font-mono text-[11px] text-muted">
          {side.image.filename} · {relativeTime(side.createdAt)}
        </span>
      </figcaption>
      <Specimen image={side.image} alt={`${label}: ${side.title}`} maxHeight="56vh">
        <div className="absolute inset-0" aria-hidden>
          {marks
            .filter((m) => m.box)
            .map((m) => {
              const on = hover === m.key;
              return (
                <div
                  key={m.key}
                  className="absolute rounded-[3px] transition-[opacity,box-shadow] duration-150"
                  style={{
                    ...boxToStyle(m.box!),
                    border: `${on ? 2.5 : 1.5}px ${m.tone === 'removed' ? 'dashed' : 'solid'} ${TONE[m.tone].color}`,
                    background: on ? `color-mix(in srgb, ${TONE[m.tone].color} 16%, transparent)` : 'transparent',
                    boxShadow: on ? `0 0 18px 2px color-mix(in srgb, ${TONE[m.tone].color} 50%, transparent)` : '0 0 0 1px rgb(14 15 17 / 0.45)',
                    opacity: hover && !on ? 0.35 : 1,
                  }}
                  onMouseEnter={() => onHover(m.key)}
                  onMouseLeave={() => onHover(null)}
                />
              );
            })}
        </div>
      </Specimen>
    </figure>
  );
}

function ChangeList({ c, hover, onHover }: { c: CompareResult; hover: string | null; onHover: (k: string | null) => void }) {
  const row = (key: string, tone: Tone, body: React.ReactNode) => (
    <li
      key={key}
      onMouseEnter={() => onHover(key)}
      onMouseLeave={() => onHover(null)}
      className={cn('flex items-baseline gap-3 rounded-ctl px-3 py-2 transition-colors', hover === key ? 'bg-raised' : '')}
    >
      <span className={cn('w-[70px] shrink-0 font-mono text-[11px]', TONE[tone].text)}>{TONE[tone].label}</span>
      <span className="min-w-0 text-[13.5px] text-ink">{body}</span>
    </li>
  );
  const name = (e: Element) => (
    <>
      “{e.label}” <span className="font-mono text-[11px] text-muted">{e.kind}</span>
    </>
  );
  const total = c.added.length + c.removed.length + c.changed.length;
  if (!total) return null;
  return (
    <section aria-labelledby="list-h" className="mt-10 max-w-3xl">
      <h2 id="list-h" className="label-mono mb-2">
        Every difference · {total}
      </h2>
      <ul className="-mx-3">
        {c.changed.map((x, i) =>
          row(
            `c:${i}`,
            'changed',
            <>
              {x.changes.includes('text') ? (
                <>
                  “{x.before.label}” → “{x.after.label}”
                </>
              ) : (
                name(x.after)
              )}{' '}
              <span className="font-mono text-[11px] text-muted">{x.changes.map((w) => CHANGE_WORDS[w]).join(' · ')}</span>
            </>,
          ),
        )}
        {c.added.map((e) => row(`a:${e.id}`, 'added', name(e)))}
        {c.removed.map((e) => row(`r:${e.id}`, 'removed', name(e)))}
      </ul>
    </section>
  );
}
