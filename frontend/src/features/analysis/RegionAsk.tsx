import { useRef, useState, type PointerEvent as ReactPointerEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus, X } from 'lucide-react';
import type { AnalysisRecord, Box2D, RegionAnswer } from '@/types';
import * as api from '@/services/api';
import { useHotkeys } from '@/lib/keyboard';
import { boxToStyle } from '@/lib/boxToStyle';
import { useHighlight } from './highlight';

const MIN = 8; // smallest box, on the 0-1000 grid, that counts as a drag rather than a click

const clamp = (v: number) => Math.max(0, Math.min(1000, Math.round(v)));

/**
 * Drag a box over the image and ask what it is. The crop goes to the vision model; the answer can be
 * kept as a verified element (a new version) or thrown away. Sits above the box overlay while active.
 */
export function RegionAsk({ analysis, onDone }: { analysis: AnalysisRecord; onDone: () => void }) {
  const qc = useQueryClient();
  const { select } = useHighlight();
  const layer = useRef<HTMLDivElement>(null);
  const start = useRef<[number, number] | null>(null);
  const [box, setBox] = useState<Box2D | null>(null);
  const [drawing, setDrawing] = useState(false);
  const [question, setQuestion] = useState('');
  const [label, setLabel] = useState('');

  const ask = useMutation({
    mutationFn: (b: Box2D) => api.askRegion(analysis.id, b, question.trim()),
    onSuccess: (r) => setLabel(r.confidence > 0 ? r.label : ''),
  });
  const add = useMutation({
    // The user may correct the label; whatever they add is theirs, so it is stored as verified.
    mutationFn: (r: RegionAnswer) =>
      api.addElement(analysis.id, { box_2d: r.box_2d, label: label.trim(), kind: r.kind, text: label.trim() === r.label ? r.text : null, confidence: label.trim() === r.label ? Math.max(r.confidence, 0.6) : 0.9 }),
    onSuccess: (a) => {
      qc.setQueryData(['analysis', analysis.id], a);
      const newest = a.elements.reduce((m, e) => (Number(e.id.slice(3)) > Number(m.id.slice(3)) ? e : m), a.elements[0]);
      reset();
      if (newest) select(newest.id);
    },
  });

  const reset = () => {
    setBox(null);
    setQuestion('');
    setLabel('');
    ask.reset();
    add.reset();
  };

  useHotkeys([{ combo: 'escape', handler: () => (box ? reset() : onDone()), allowInInputs: true }]);

  const point = (e: ReactPointerEvent): [number, number] => {
    const r = layer.current!.getBoundingClientRect();
    return [clamp(((e.clientY - r.top) / r.height) * 1000), clamp(((e.clientX - r.left) / r.width) * 1000)];
  };

  const onDown = (e: ReactPointerEvent) => {
    if (e.button !== 0 || ask.isPending) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    start.current = point(e);
    reset();
    setDrawing(true);
  };
  const onMove = (e: ReactPointerEvent) => {
    if (!drawing || !start.current) return;
    const [y0, x0] = start.current;
    const [y1, x1] = point(e);
    setBox([Math.min(y0, y1), Math.min(x0, x1), Math.max(y0, y1), Math.max(x0, x1)]);
  };
  const onUp = () => {
    setDrawing(false);
    start.current = null;
    if (box && (box[2] - box[0] < MIN || box[3] - box[1] < MIN)) setBox(null);
  };

  const answer = ask.data;
  const below = !box || box[2] < 640;
  const popStyle = box
    ? {
        left: `min(${box[1] / 10}%, calc(100% - min(100%, 340px)))`,
        ...(below ? { top: `calc(${box[2] / 10}% + 10px)` } : { bottom: `calc(${100 - box[0] / 10}% + 10px)` }),
      }
    : undefined;

  return (
    <>
      <div
        ref={layer}
        className="absolute inset-0 z-10 cursor-crosshair touch-none rounded-img bg-bg/10"
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerCancel={onUp}
        aria-hidden
      >
        {box && (
          <div
            className="pointer-events-none absolute rounded-[3px] border-2 border-dashed border-lime"
            style={{ ...boxToStyle(box), background: 'rgb(212 255 63 / 0.10)', boxShadow: '0 0 0 9999px rgb(14 15 17 / 0.35)' }}
          />
        )}
        {!box && !drawing && (
          <p className="pointer-events-none absolute left-1/2 top-3 -translate-x-1/2 rounded-full border border-line-2 bg-bg/90 px-3 py-1.5 font-mono text-[11.5px] text-ink">
            Drag a box around anything · Esc to stop
          </p>
        )}
      </div>

      {box && !drawing && (
        <div
          role="dialog"
          aria-label="Ask about this region"
          className="absolute z-20 w-[340px] max-w-full rounded-card border border-line-2 bg-raised p-3.5 shadow-specimen"
          style={popStyle}
        >
          {!answer ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                ask.mutate(box);
              }}
            >
              <label className="label-mono" htmlFor="region-q">
                Ask about this region
              </label>
              <input
                id="region-q"
                autoFocus
                value={question}
                maxLength={500}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="What is this? (optional)"
                className="mt-2 w-full rounded-ctl border border-line-2 bg-bg px-3 py-2 text-[13.5px] text-ink placeholder:text-muted focus:border-lime/60 focus:outline-none"
                disabled={ask.isPending}
              />
              {ask.isError && (
                <p role="alert" className="mt-2 text-[12.5px] text-amber">
                  {ask.error.message}
                </p>
              )}
              <div className="mt-3 flex items-center justify-end gap-2">
                <button type="button" className="btn-quiet !min-h-[34px] !px-2.5 !text-[12.5px]" onClick={reset}>
                  Cancel
                </button>
                <button type="submit" className="btn-primary !min-h-[34px] !px-3.5 !text-[12.5px]" disabled={ask.isPending}>
                  {ask.isPending ? 'Reading the crop…' : 'Ask'}
                </button>
              </div>
            </form>
          ) : (
            <div aria-live="polite">
              <div className="flex items-start gap-2">
                <p className="min-w-0 flex-1 font-serif text-[21px] leading-tight text-ink">{answer.label}</p>
                <button type="button" className="btn-quiet !min-h-[28px] !px-1" onClick={reset} aria-label="Discard">
                  <X size={15} aria-hidden />
                </button>
              </div>
              <p className="mt-1 font-mono text-[11px] text-muted">
                {answer.kind} · confidence <span className={answer.confidence < 0.6 ? 'text-amber' : 'text-ink'}>{answer.confidence.toFixed(2)}</span>
              </p>
              {answer.text && <p className="mt-2 rounded-ctl border border-line-1 bg-bg px-2.5 py-1.5 font-mono text-[12px] text-ink">“{answer.text}”</p>}
              {answer.unreadable && <p className="mt-2 text-[12.5px] text-amber">There is text here the model could not read; it did not guess.</p>}
              <p className="mt-2 text-[13.5px] leading-relaxed text-ink/90">{answer.answer}</p>
              <label className="label-mono mt-3 block" htmlFor="region-label">
                Name it
              </label>
              <input
                id="region-label"
                value={label}
                maxLength={200}
                onChange={(e) => setLabel(e.target.value)}
                placeholder="Name this region to keep it"
                className="mt-1.5 w-full rounded-ctl border border-line-2 bg-bg px-3 py-2 text-[13.5px] text-ink placeholder:text-muted focus:border-lime/60 focus:outline-none"
              />
              {add.isError && (
                <p role="alert" className="mt-2 text-[12.5px] text-amber">
                  {add.error.message}
                </p>
              )}
              <div className="mt-3 flex items-center justify-end gap-2">
                <button type="button" className="btn-quiet !min-h-[34px] !px-2.5 !text-[12.5px]" onClick={reset}>
                  Discard
                </button>
                <button type="button" className="btn-primary !min-h-[34px] !px-3.5 !text-[12.5px]" onClick={() => add.mutate(answer)} disabled={add.isPending || !label.trim()}>
                  <Plus size={14} aria-hidden /> Add as element
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </>
  );
}
