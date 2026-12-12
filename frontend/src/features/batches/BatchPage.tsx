import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, Check } from 'lucide-react';
import type { Batch, BatchItem } from '@/types';
import * as api from '@/services/api';
import { modeShort } from '@/lib/layers';
import { cn } from '@/lib/cn';
import { TopBar } from '@/components/AppShell';
import { SerifTitle } from '@/components/SerifTitle';
import { Thumb } from '@/components/Thumb';
import { DotSkeleton, EmptyFrame } from '@/components/States';
import { plainTitle } from '@/features/editor/blocks';

const FINISHED = new Set(['succeeded', 'partial', 'failed']);

/** One batch (a PDF's pages or several files): live progress, then a contact sheet of the results. */
export function BatchPage() {
  const { id = '' } = useParams();
  const batch = useQuery({
    queryKey: ['batch', id],
    queryFn: () => api.getBatch(id),
    refetchInterval: (q) => (q.state.data && q.state.data.done < q.state.data.total ? 1500 : false),
  });

  if (batch.isError)
    return (
      <>
        <TopBar />
        <main id="main" className="mx-auto w-full max-w-xl flex-1 px-4 py-16">
          <EmptyFrame title="This batch is not on the table." action={<Link to="/" className="btn-ghost">Back to workspace</Link>} />
        </main>
      </>
    );

  const b = batch.data;
  return (
    <>
      <TopBar />
      <main id="main" className="mx-auto w-full max-w-[1240px] flex-1 px-4 pb-16 pt-8 md:px-8 md:pt-12">
        {!b ? (
          <DotSkeleton className="h-64" />
        ) : (
          <>
            <p className="label-mono">Batch · {b.label}</p>
            <SerifTitle
              text={b.done < b.total ? `${b.total} pages, {in progress}.` : `${b.total} pages, {laid out}.`}
              className="mt-2 text-[38px] md:text-[50px]"
            />
            <Progress b={b} />
            <ol className="mt-8 grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-3 lg:grid-cols-5">
              {b.items.map((it) => (
                <li key={it.id}>
                  <ItemCard it={it} />
                </li>
              ))}
            </ol>
          </>
        )}
      </main>
    </>
  );
}

function Progress({ b }: { b: Batch }) {
  const pct = b.total ? (b.done / b.total) * 100 : 0;
  const failed = b.counts.failed ?? 0;
  return (
    <div className="mt-6 max-w-xl" role="status" aria-live="polite">
      <div className="flex items-baseline justify-between font-mono text-[12px] text-muted">
        <span>
          <span className="text-ink">{b.done}</span> / {b.total} done
          {failed > 0 && <span className="text-amber"> · {failed} failed</span>}
          {(b.counts.partial ?? 0) > 0 && <span> · {b.counts.partial} partial</span>}
        </span>
        <span>{b.done < b.total ? 'analysing one page at a time' : 'finished'}</span>
      </div>
      <div className="mt-2 h-[3px] overflow-hidden rounded-full bg-line-2" aria-hidden>
        <div className="h-full rounded-full bg-lime transition-[width] duration-500" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function ItemCard({ it }: { it: BatchItem }) {
  const busy = !FINISHED.has(it.status);
  return (
    <Link to={`/analyses/${it.id}`} className="group block rounded-card">
      <Thumb image={it.image} className={cn('rounded-card border transition-colors duration-150 group-hover:border-line-3', busy ? 'border-line-1 opacity-60' : 'border-line-1')} />
      <span className="mt-2 flex items-center gap-2 font-mono text-[11px] text-muted">
        <span className="text-ink">{String(it.index + 1).padStart(2, '0')}</span>
        {it.status === 'succeeded' && <span>{modeShort(it.mode)}</span>}
        <span className="ml-auto inline-flex items-center gap-1">
          {busy ? (
            <span className={cn('inline-flex items-center gap-1', it.status === 'running' ? 'text-lime' : '')}>
              <span className={cn('h-1.5 w-1.5 rounded-full', it.status === 'running' ? 'animate-pulse bg-lime' : 'bg-line-3')} aria-hidden />
              {it.status === 'running' ? 'analysing' : 'queued'}
            </span>
          ) : it.status === 'failed' ? (
            <span className="inline-flex items-center gap-1 text-amber">
              <AlertTriangle size={11} aria-hidden /> {it.errorCode?.toLowerCase().replace(/_/g, ' ') ?? 'failed'}
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 text-lime">
              <Check size={11} aria-hidden /> {it.status === 'partial' ? 'partial' : 'done'}
            </span>
          )}
        </span>
      </span>
      <span className="mt-0.5 block truncate text-[13px] text-ink/90 group-hover:text-ink">
        {it.title ? plainTitle(it.title) : it.image.filename}
      </span>
    </Link>
  );
}
