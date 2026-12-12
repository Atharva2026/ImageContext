import { motion, useReducedMotion } from 'framer-motion';
import { Check, X } from 'lucide-react';
import type { Stage } from '@/types';
import { formatMs } from '@/lib/format';
import { cn } from '@/lib/cn';

export const STAGE_NAMES = ['Ingest', 'Sanitise', 'Cache', 'Route', 'Palette', 'Extract', 'Validate', 'Verify', 'Render', 'Persist'];

const STAGE_COLOR: Record<string, string> = {
  Ingest: '#9A968C',
  Sanitise: '#9A968C',
  Cache: '#9A968C',
  Route: '#7DD3FC',
  Palette: '#C084FC',
  Extract: '#D4FF3F',
  Validate: '#7DD3FC',
  Verify: '#FFB020',
  Render: '#ECE8DF',
  Persist: '#9A968C',
};

/** Completed run: 5-column grid of stages, each with a coloured top border. */
export function PipelineLog({ stages, totalMs }: { stages: Stage[]; totalMs: number }) {
  return (
    <section aria-labelledby="pipeline-heading" className="card p-4">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 id="pipeline-heading" className="label-mono">
          Pipeline · {stages.length} stages
        </h2>
        <span className="font-mono text-[11px] text-muted">{formatMs(totalMs)} total</span>
      </div>
      <ol className="grid grid-cols-2 gap-px overflow-hidden rounded-ctl bg-line-1 sm:grid-cols-5">
        {stages.map((s, i) => (
          <li key={s.name} className="bg-panel px-3 pb-3 pt-2.5" style={{ boxShadow: `inset 0 2px 0 ${STAGE_COLOR[s.name] ?? '#9A968C'}` }}>
            <div className="flex items-baseline justify-between gap-2">
              <span className="font-mono text-[10px] text-muted">{String(i + 1).padStart(2, '0')}</span>
              <span className="font-mono text-[10px] text-muted">{formatMs(s.ms)}</span>
            </div>
            <div className="mt-1 text-[13px] font-medium text-ink">{s.name}</div>
            <div className="mt-0.5 truncate font-mono text-[11px] text-muted" title={s.detail}>
              {s.detail}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** Live run: mono log that fills in as stage events arrive. */
export function PipelineStream({ stages, failedAt }: { stages: Stage[]; failedAt?: string }) {
  const reduce = useReducedMotion();
  const done = new Map(stages.map((s) => [s.name, s]));
  const runningIndex = failedAt ? -1 : STAGE_NAMES.findIndex((n) => !done.has(n));
  let elapsed = 0;
  return (
    <ol className="font-mono text-[12px]" aria-live="polite" aria-label="Pipeline progress">
      {STAGE_NAMES.map((name, i) => {
        const s = done.get(name);
        if (s) elapsed += s.ms;
        const running = i === runningIndex;
        const failed = failedAt === name;
        return (
          <motion.li
            key={name}
            initial={false}
            animate={{ opacity: s || running || failed ? 1 : 0.38 }}
            transition={{ duration: reduce ? 0 : 0.2 }}
            className="grid grid-cols-[20px_76px_1fr_auto] items-center gap-2 border-b border-line-1 py-2 last:border-0"
          >
            <span className="flex h-4 w-4 items-center justify-center" aria-hidden>
              {s ? (
                <Check size={13} strokeWidth={2.4} className="text-lime" />
              ) : failed ? (
                <X size={13} strokeWidth={2.4} className="text-amber" />
              ) : running ? (
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-lime" />
              ) : (
                <span className="h-1 w-1 rounded-full bg-line-3" />
              )}
            </span>
            <span className={cn(s ? 'text-ink' : failed ? 'text-amber' : 'text-muted')}>{name}</span>
            <span className={cn('truncate', s ? 'text-ink/80' : 'text-muted')}>
              {s ? s.detail : failed ? 'failed' : running ? 'working…' : ''}
              <span className="sr-only">{s ? ' — done' : running ? ' — in progress' : failed ? '' : ' — waiting'}</span>
            </span>
            <span className="text-right text-muted">{s ? `+${formatMs(elapsed)}` : ''}</span>
          </motion.li>
        );
      })}
    </ol>
  );
}
