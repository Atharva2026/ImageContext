import { Link } from 'react-router-dom';
import { motion, useReducedMotion } from 'framer-motion';
import type { AnalysisSummary } from '@/types';
import { modeShort } from '@/lib/layers';
import { relativeTime } from '@/lib/format';
import { Thumb } from '@/components/Thumb';

/** Recent analyses laid out like a photographer's contact sheet: frames with mono frame numbers. */
export function ContactSheet({ items }: { items: AnalysisSummary[] }) {
  const reduce = useReducedMotion();
  return (
    <ol className="grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-3 lg:grid-cols-5">
      {items.map((a, i) => (
        <motion.li key={a.id} initial={reduce ? false : { opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: reduce ? 0 : i * 0.04, duration: 0.2 }}>
          <Link to={`/analyses/${a.id}`} className="group block rounded-card">
            <Thumb image={a.image} className="rounded-card border border-line-1 transition-colors duration-150 group-hover:border-line-3" />
            <span className="mt-2 flex items-center gap-2 font-mono text-[11px] text-muted">
              <span className="text-ink">{String(a.specimenNo).padStart(3, '0')}</span>
              <span>{modeShort(a.mode)}</span>
              {a.status === 'running' ? (
                <span className="ml-auto inline-flex items-center gap-1 text-lime">
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-lime" aria-hidden /> analysing
                </span>
              ) : (
                <span className="ml-auto">{relativeTime(a.createdAt)}</span>
              )}
            </span>
            <span className="mt-0.5 block truncate text-[13px] text-ink/90 group-hover:text-ink">{a.image.filename}</span>
          </Link>
        </motion.li>
      ))}
    </ol>
  );
}
