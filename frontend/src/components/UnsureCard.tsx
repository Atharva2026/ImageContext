import { Check, EyeOff, Undo2 } from 'lucide-react';
import type { AnalysisRecord, UncertainReading } from '@/types';
import { useHighlight } from '@/features/analysis/highlight';
import { CropThumb } from './CropThumb';
import { Pin } from './Pin';

const RESOLVED_TEXT = { accepted: 'Accepted re-read', kept: 'Kept first reading', unreadable: 'Marked unreadable' } as const;

export function UnsureCard({
  analysis,
  item,
  n,
  busy,
  onResolve,
}: {
  analysis: AnalysisRecord;
  item: UncertainReading;
  n: number;
  busy: boolean;
  onResolve: (resolution: 'accepted' | 'kept' | 'unreadable') => void;
}) {
  const { setHover } = useHighlight();
  const el = analysis.elements.find((e) => e.id === item.refId);
  const box = el?.box_2d;
  const hover = {
    onMouseEnter: () => setHover(item.refId, 'list'),
    onMouseLeave: () => setHover(null),
  };

  if (item.resolution) {
    return (
      <div className="flex items-center gap-2 rounded-card border border-line-1 px-3 py-2.5 text-[13px] text-muted" {...hover}>
        <Check size={14} className="text-lime" aria-hidden />
        {RESOLVED_TEXT[item.resolution]} · <span className="font-mono text-[12px] text-ink">{el?.label}</span>
      </div>
    );
  }

  return (
    <article className="rounded-card border border-amber/40 bg-amber/[0.04] p-4" aria-labelledby={`unsure-${item.refId}`} {...hover}>
      <header className="flex items-center gap-2">
        <Pin n={n} color="#FFB020" dashed size="sm" />
        <h3 id={`unsure-${item.refId}`} className="label-mono !text-amber">
          Needs your eye
        </h3>
        <span className="ml-auto font-mono text-[11px] text-muted">{item.refId}</span>
      </header>
      <p className="mt-2 text-[13px] text-muted">{item.note}</p>
      {box && (
        <div className="mt-3 grid grid-cols-2 gap-3">
          <figure>
            <figcaption className="mb-1.5 font-mono text-[10px] uppercase tracking-label text-muted">First reading</figcaption>
            <CropThumb src={analysis.image.url} image={analysis.image} box={box} width={150} height={56} pad={0.5} className="w-full" imgStyle={{ filter: 'blur(1.4px) saturate(0.7)' }} />
            <p className="mt-1.5 font-mono text-[13px] text-ink/70 blur-[0.4px]">{item.firstReading}</p>
          </figure>
          <figure>
            <figcaption className="mb-1.5 font-mono text-[10px] uppercase tracking-label text-amber">Zoomed re-read · 4×</figcaption>
            <CropThumb src={analysis.image.url} image={analysis.image} box={box} width={150} height={56} pad={0.05} className="w-full ring-1 ring-amber/50" />
            <p className="mt-1.5 font-mono text-[13px] text-ink">{item.reRead}</p>
          </figure>
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" disabled={busy} className="btn-primary !min-h-[40px] !px-3" onClick={() => onResolve('accepted')}>
          <Check size={15} aria-hidden /> Accept re-read
        </button>
        <button type="button" disabled={busy} className="btn-ghost !min-h-[40px] !px-3" onClick={() => onResolve('kept')}>
          <Undo2 size={15} aria-hidden /> Keep first
        </button>
        <button type="button" disabled={busy} className="btn-quiet !min-h-[40px] !px-3" onClick={() => onResolve('unreadable')}>
          <EyeOff size={15} aria-hidden /> Mark unreadable
        </button>
      </div>
    </article>
  );
}
