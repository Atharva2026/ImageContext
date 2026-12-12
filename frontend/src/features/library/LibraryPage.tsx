import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Search, X } from 'lucide-react';
import type { AnalysisSummary, Box2D } from '@/types';
import * as api from '@/services/api';
import { MODES, modeLabel } from '@/lib/layers';
import { shortDate } from '@/lib/format';
import { TopBar } from '@/components/AppShell';
import { ToggleChip, Chip } from '@/components/Chip';
import { SerifTitle } from '@/components/SerifTitle';
import { Thumb } from '@/components/Thumb';
import { DotSkeleton, EmptyFrame } from '@/components/States';

export function LibraryPage() {
  const [q, setQ] = useState('');
  const [mode, setMode] = useState<string>('all');
  const analyses = useQuery({ queryKey: ['analyses', 'all'], queryFn: () => api.listAnalyses() });
  const { data: projects = [] } = useQuery({ queryKey: ['projects'], queryFn: api.listProjects });

  const hits = useQuery({
    queryKey: ['search', q.trim(), analyses.dataUpdatedAt],
    queryFn: () => api.search(q.trim()),
    enabled: q.trim().length > 0,
    placeholderData: keepPreviousData,
  });
  const matches = useMemo(() => {
    const map = new Map<string, Box2D[]>();
    for (const h of hits.data ?? []) map.set(h.analysisId, [...(map.get(h.analysisId) ?? []), ...(h.box ? [h.box] : [])]);
    return map;
  }, [hits.data]);

  const visible = (analyses.data ?? [])
    .filter((a) => mode === 'all' || a.mode === mode)
    .filter((a) => !q.trim() || matches.has(a.id));

  const groups = [...projects.map((p) => ({ id: p.id, name: p.name })), { id: null, name: 'Unfiled' }]
    .map((p) => ({ ...p, items: visible.filter((a) => a.projectId === p.id) }))
    .filter((g) => g.items.length);

  return (
    <>
      <TopBar />
      <main id="main" className="mx-auto w-full max-w-[1240px] flex-1 px-4 pb-16 pt-8 md:px-8 md:pt-12">
        <p className="label-mono">Library</p>
        <SerifTitle text="Everything you have {laid out}." className="mt-2 text-[38px] md:text-[50px]" />

        <div className="sticky top-[60px] z-20 -mx-4 mt-6 space-y-2 bg-bg px-4 py-3 md:-mx-8 md:px-8">
          <label className="flex min-h-[48px] items-center gap-3 rounded-card border border-line-2 bg-panel px-4 focus-within:border-lime">
            <Search size={17} className="text-muted" aria-hidden />
            <span className="sr-only">Search inside images</span>
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search text and elements inside your images — try “button” or “SYN”"
              className="h-12 flex-1 bg-transparent text-[14px] text-ink placeholder:text-muted focus:outline-none"
            />
            {q && (
              <button type="button" onClick={() => setQ('')} aria-label="Clear search" className="flex h-11 w-11 items-center justify-center text-muted hover:text-ink">
                <X size={16} aria-hidden />
              </button>
            )}
          </label>
          <div className="scrollbar-none -mx-1 flex gap-1 overflow-x-auto px-1" role="group" aria-label="Filter by mode">
            <ToggleChip pressed={mode === 'all'} onClick={() => setMode('all')}>All</ToggleChip>
            {MODES.filter((m) => m.id !== 'auto').map((m) => (
              <ToggleChip key={m.id} pressed={mode === m.id} onClick={() => setMode(m.id)}>
                {m.short}
              </ToggleChip>
            ))}
          </div>
        </div>

        <p className="sr-only" aria-live="polite">{q ? `${visible.length} images match` : ''}</p>

        {analyses.isPending ? (
          <div className="mt-8 grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-4">
            {[0, 1, 2, 3].map((i) => <DotSkeleton key={i} className="aspect-[16/10]" />)}
          </div>
        ) : groups.length === 0 ? (
          <div className="mt-8">
            <EmptyFrame
              title={q ? `Nothing matches “${q}”.` : 'No images in this mode yet.'}
              action={<button type="button" className="btn-ghost" onClick={() => (setQ(''), setMode('all'))}>Clear search and filters</button>}
            >
              Search looks at element labels and extracted text, not file names.
            </EmptyFrame>
          </div>
        ) : (
          <div className="mt-6 space-y-12">
            {groups.map((g) => (
              <section key={g.id ?? 'unfiled'} aria-labelledby={`g-${g.id}`}>
                <div className="mb-4 flex items-baseline gap-3 border-b border-line-1 pb-2">
                  <h2 id={`g-${g.id}`} className="font-serif text-[26px] text-ink">
                    {g.id ? <Link to={`/projects/${g.id}`} className="hover:text-lime">{g.name}</Link> : g.name}
                  </h2>
                  <span className="font-mono text-[11px] text-muted">{g.items.length}</span>
                </div>
                <ul className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-4">
                  {g.items.map((a) => (
                    <LibraryCard key={a.id} a={a} boxes={matches.get(a.id)} />
                  ))}
                </ul>
              </section>
            ))}
          </div>
        )}
      </main>
    </>
  );
}

function LibraryCard({ a, boxes }: { a: AnalysisSummary; boxes?: Box2D[] }) {
  return (
    <li>
      <Link to={`/analyses/${a.id}`} className="group relative block overflow-hidden rounded-card border border-line-1 transition-colors duration-150 hover:border-line-3 focus-visible:border-lime">
        <Thumb image={a.image} boxes={boxes} />
        {boxes && (
          <Chip tone="lime" mono className="absolute left-2 top-2 bg-bg">
            {boxes.length} {boxes.length === 1 ? 'match' : 'matches'}
          </Chip>
        )}
        <span className="absolute inset-x-0 bottom-0 flex translate-y-full flex-wrap items-center gap-x-2 gap-y-0.5 border-t border-line-2 bg-bg/95 px-3 py-2 font-mono text-[11px] text-muted transition-transform duration-200 group-hover:translate-y-0 group-focus-visible:translate-y-0">
          <span className="text-ink">{modeLabel(a.mode)}</span>
          <span>· {shortDate(a.createdAt)}</span>
          <span>· {a.elements.length} elements</span>
        </span>
      </Link>
      <p className="mt-2 flex items-center gap-2 font-mono text-[11px] text-muted">
        <span className="text-ink">{String(a.specimenNo).padStart(3, '0')}</span>
        <span className="truncate">{a.image.filename}</span>
        {a.status === 'partial' && <span className="ml-auto text-amber">partial</span>}
      </p>
    </li>
  );
}
