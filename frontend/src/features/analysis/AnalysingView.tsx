import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { AlertTriangle, RotateCw } from 'lucide-react';
import type { AnalysisRecord, ApiError, Element, Stage } from '@/types';
import * as api from '@/services/api';
import { TopBar } from '@/components/AppShell';
import { BoxOverlay } from '@/components/BoxOverlay';
import { PipelineStream, STAGE_NAMES } from '@/components/PipelineLog';
import { ElementRow } from '@/components/ElementRow';
import { SerifTitle } from '@/components/SerifTitle';
import { DotSkeleton } from '@/components/States';
import { useHighlight } from './highlight';
import { Specimen } from './Specimen';

/** Live view while the pipeline runs: scan line, live log, pins popping in as elements arrive. */
export function AnalysingView({ analysis, onSettled }: { analysis: AnalysisRecord; onSettled: () => void }) {
  const [stages, setStages] = useState<Stage[]>([]);
  const [elements, setElements] = useState<Element[]>([]);
  const [error, setError] = useState<ApiError | null>(null);
  const [finished, setFinished] = useState(false);
  const { hoveredId, setHover } = useHighlight();

  useEffect(() => {
    let settle: number | undefined;
    const stop = api.streamAnalysis(analysis.id, {
      onEvent(e) {
        if (e.type === 'stage') setStages((s) => [...s, e.stage]);
        if (e.type === 'element') setElements((els) => [...els, e.element]);
        if (e.type === 'error') setError(e.error);
        if (e.type === 'done') {
          setFinished(true);
          settle = window.setTimeout(onSettled, 900);
        }
      },
    });
    return () => {
      stop();
      clearTimeout(settle);
    };
  }, [analysis.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const numbers = useMemo(() => new Map(elements.map((e, i) => [e.id, i + 1])), [elements]);
  const current = STAGE_NAMES[stages.length];
  const extracting = stages.some((s) => s.name === 'Extract');
  const failedAt = error ? current : undefined;
  const route = stages.find((s) => s.name === 'Route')?.detail;

  return (
    <>
      <TopBar />
      <main id="main" className="grid flex-1 lg:grid-cols-[minmax(0,65fr)_minmax(360px,35fr)]">
        <section className="lighttable min-w-0 px-4 pb-10 pt-6 md:px-8" aria-labelledby="analysing-title">
          <div className="mx-auto max-w-[1080px] space-y-5">
            <div>
              <p className="label-mono">
                Specimen {String(analysis.specimenNo).padStart(3, '0')} · {error ? 'stopped' : finished ? 'done' : 'analysing'}
                {route ? ` · route ${route}` : ''}
              </p>
              <span id="analysing-title">
                <SerifTitle text={error ? 'The reading {stopped}' : finished ? 'Laid out and {pinned}' : 'Reading the {specimen}…'} className="mt-2 text-[34px] md:text-[42px]" />
              </span>
            </div>
            <div className="py-3">
              <Specimen image={analysis.image} alt={analysis.image.filename} scanning={!error && !finished}>
                <BoxOverlay elements={elements} numbers={numbers} />
              </Specimen>
            </div>
            <p className="font-mono text-[12px] text-muted" aria-live="polite">
              {error
                ? `${error.code} at ${current}`
                : finished
                  ? `${elements.length} elements pinned · opening results`
                  : extracting
                    ? `${current ?? 'Finishing'} · ${elements.length} elements so far`
                    : `${current ?? 'Starting'}…`}
            </p>
          </div>
        </section>

        <aside aria-label="Pipeline progress" className="min-w-0 border-line-1 bg-panel p-5 lg:border-l max-lg:border-t">
          {error && <FailedCard analysis={analysis} error={error} />}
          <h2 className="label-mono mb-2">Pipeline · live</h2>
          <PipelineStream stages={stages} failedAt={failedAt} />

          <h2 className="label-mono mb-2 mt-8">Elements · {elements.length}</h2>
          <ul className="-mx-2.5 space-y-0.5">
            {elements.map((el, i) => (
              <ElementRow key={el.id} el={el} n={i + 1} active={hoveredId === el.id} selected={false} hiddenLayer={false} onHover={(id) => setHover(id, 'list')} onSelect={() => undefined} />
            ))}
          </ul>
          {!error && !finished && (
            <div className="mt-2 space-y-2" aria-hidden>
              {[0, 1, 2].map((i) => (
                <DotSkeleton key={i} className="h-10" />
              ))}
            </div>
          )}
        </aside>
      </main>
    </>
  );
}

export function FailedCard({ analysis, error }: { analysis: AnalysisRecord; error: ApiError }) {
  const navigate = useNavigate();
  const retry = useMutation({
    mutationFn: (mode?: string) => (mode ? api.createAnalysis({ rerunOf: analysis.id, mode: mode as 'general' }) : api.retryAnalysis(analysis.id)),
    onSuccess: ({ analysisId }) => navigate(`/analyses/${analysisId}`),
  });
  return (
    <div role="alert" className="mb-6 rounded-card border border-amber/45 bg-amber/[0.05] p-4">
      <div className="flex items-center gap-2 text-amber">
        <AlertTriangle size={16} aria-hidden />
        <span className="font-mono text-[12px]">{error.code}</span>
      </div>
      <p className="mt-2 font-serif text-[22px] leading-snug text-ink">This analysis failed.</p>
      <p className="mt-1 text-[13px] text-muted">{error.message} Nothing was charged against your quota.</p>
      <div className="mt-4 flex flex-wrap gap-2">
        {error.retryable && (
          <button type="button" className="btn-primary" disabled={retry.isPending} onClick={() => retry.mutate(undefined)}>
            <RotateCw size={15} aria-hidden className={retry.isPending ? 'animate-spin' : undefined} /> Retry
          </button>
        )}
        <button type="button" className="btn-ghost" disabled={retry.isPending} onClick={() => retry.mutate('general')}>
          Try as General
        </button>
        <Link to="/" className="btn-quiet">Back to workspace</Link>
      </div>
    </div>
  );
}
