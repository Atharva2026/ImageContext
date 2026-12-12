import { forwardRef } from 'react';
import type { Element } from '@/types';
import { elementColor, isLowConfidence } from '@/lib/layers';
import { formatConfidence, withAlpha } from '@/lib/format';
import { cn } from '@/lib/cn';
import { Pin } from './Pin';
import { ConfidenceLine } from './ConfidenceLine';

type Props = {
  el: Element;
  n: number;
  active: boolean;
  selected: boolean;
  hiddenLayer: boolean;
  onHover: (id: string | null) => void;
  onSelect: (id: string) => void;
};

export const ElementRow = forwardRef<HTMLButtonElement, Props>(function ElementRow(
  { el, n, active, selected, hiddenLayer, onHover, onSelect },
  ref,
) {
  const color = elementColor(el);
  const low = isLowConfidence(el);
  return (
    <li>
      <button
        ref={ref}
        type="button"
        data-row={el.id}
        aria-pressed={selected}
        onMouseEnter={() => onHover(el.id)}
        onMouseLeave={() => onHover(null)}
        onFocus={() => onHover(el.id)}
        onBlur={() => onHover(null)}
        onClick={() => onSelect(el.id)}
        className={cn(
          'flex min-h-[48px] w-full items-center gap-3 rounded-ctl px-2.5 py-2 text-left transition-colors duration-150',
          !active && 'hover:bg-hover',
          hiddenLayer && !active && 'opacity-50',
        )}
        style={active ? { background: withAlpha(color, 0.08), boxShadow: `inset 0 0 0 1px ${withAlpha(color, 0.4)}` } : undefined}
      >
        <Pin n={n} color={color} dashed={low} size="sm" />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13.5px] text-ink">{el.label}</span>
          <span className="block font-mono text-[11px] text-muted">
            {el.kind} · {el.id}
            <span className="sr-only">
              {el.verified ? ', verified' : ', not verified'}
              {low ? ', low confidence' : ''}
              {hiddenLayer ? ', layer hidden' : ''}
            </span>
          </span>
        </span>
        <ConfidenceLine value={el.confidence} color={low ? '#FFB020' : color} dashed={low} />
        <span className={cn('w-9 text-right font-mono text-[12px]', low ? 'text-amber' : 'text-ink/80')}>
          {formatConfidence(el.confidence)}
        </span>
      </button>
    </li>
  );
});
