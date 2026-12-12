import type { ReactNode } from 'react';
import { travelDashboard } from '@/mocks/analysis.travel-dashboard';
import { HighlightProvider, useHighlight } from '@/features/analysis/highlight';
import { elementColor, isLowConfidence } from '@/lib/layers';
import { cn } from '@/lib/cn';
import { BoxOverlay } from './BoxOverlay';
import { Pin } from './Pin';

// A finished result for the travel-dashboard sample, so people see what they get before they upload.
// The boxes come from the sample's analysis and line up with /samples/travel-dashboard.png.
const SHOWN = ['el_2', 'el_3', 'el_5', 'el_6', 'el_8'];
const elements = SHOWN.map((id) => travelDashboard.elements.find((e) => e.id === id)!);
const numbers = new Map(elements.map((e, i) => [e.id, i + 1]));
const unsure = travelDashboard.uncertain[0];
const table = travelDashboard.tables![0];

/**
 * A finished sample analysis: the image with pinned regions, what was found, and what was flagged.
 * `compact` (sign-in screen) stacks the image over a short two-column summary; the full version
 * (empty home page) puts the details beside the image and adds the extracted table.
 */
export function SampleResult({ compact = false, footer }: { compact?: boolean; footer?: ReactNode }) {
  const found = (
    <div>
      <p className="label-mono">Found · {travelDashboard.elements.length} regions</p>
      <ul className="mt-2 space-y-0.5">
        {elements.map((el) => (
          <FoundRow key={el.id} id={el.id} n={numbers.get(el.id)!} compact={compact} />
        ))}
      </ul>
    </div>
  );
  const flagged = (
    <div className="rounded-ctl border border-amber/40 bg-amber/[0.05] p-3">
      <p className="label-mono !text-amber">Flagged, not guessed</p>
      <p className="mt-1.5 text-[13px] leading-relaxed text-ink">
        Read “{unsure.firstReading}” at first. A zoomed re-read gives “{unsure.reRead}”, marked for you to check.
      </p>
    </div>
  );

  return (
    <HighlightProvider>
      <figure className={cn('card overflow-hidden', !compact && 'grid lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]')}>
        <div className={cn('border-b border-line-1 bg-raised p-3', !compact && 'lg:border-b-0 lg:border-r')}>
          <div className="relative">
            <img src="/samples/travel-dashboard.png" width={1600} height={1000} alt="Sample screenshot of a travel booking dashboard" className="block h-auto w-full rounded-[6px]" />
            <BoxOverlay elements={elements} numbers={numbers} />
          </div>
        </div>
        {compact ? (
          <figcaption className="grid gap-4 p-4 sm:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] sm:items-start">
            {found}
            {flagged}
          </figcaption>
        ) : (
          <figcaption className="space-y-4 p-5">
            {found}
            {flagged}
            <div>
              <p className="label-mono">Table · ready as CSV</p>
              <table className="mt-2 w-full text-[13px]">
                <caption className="sr-only">{table.caption}</caption>
                <tbody>
                  {table.rows.map((r) => (
                    <tr key={r[0]} className="border-t border-line-1">
                      <td className="py-1.5 pr-3 text-ink">{r[0]}</td>
                      <td className="py-1.5 text-right font-mono text-[12px] text-muted">{r[2]}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {footer}
          </figcaption>
        )}
      </figure>
    </HighlightProvider>
  );
}

function FoundRow({ id, n, compact }: { id: string; n: number; compact: boolean }) {
  const el = elements.find((e) => e.id === id)!;
  const { hoveredId, setHover } = useHighlight();
  const low = isLowConfidence(el);
  return (
    <li
      onMouseEnter={() => setHover(id, 'list')}
      onMouseLeave={() => setHover(null)}
      className={cn('flex items-center gap-2.5 rounded-[6px] px-1.5 transition-colors duration-150', compact ? 'py-0.5' : 'py-1.5', hoveredId === id && 'bg-hover')}
    >
      <Pin n={n} color={elementColor(el)} dashed={low} size="sm" />
      <span className="min-w-0 flex-1 truncate text-[13px] text-ink">{el.label}</span>
      {!compact && <span className="font-mono text-[11px] text-muted">{el.kind}</span>}
      <span className={cn('w-9 text-right font-mono text-[11px]', low ? 'text-amber' : 'text-muted')}>{Math.round(el.confidence * 100)}%</span>
    </li>
  );
}
