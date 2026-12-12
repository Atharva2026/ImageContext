import { useEffect, useRef } from 'react';
import { useReducedMotion } from 'framer-motion';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Braces, FileText, Package, Palette } from 'lucide-react';
import type { AnalysisRecord } from '@/types';
import * as api from '@/services/api';
import type { LayerState } from './useLayers';
import { useHighlight } from './highlight';
import { ElementRow } from '@/components/ElementRow';
import { UnsureCard } from '@/components/UnsureCard';
import { ExportCard } from '@/components/ExportCard';
import { Chip } from '@/components/Chip';
import { copyText, downloadText } from '@/lib/download';
import { estimateTokens, formatInt } from '@/lib/format';
import { renderContextPack } from '@/features/editor/blocks';
import { revealInPanel } from '@/lib/reveal';
import { TablesSection } from './TablesSection';

export function StructuredTab({ analysis, layers }: { analysis: AnalysisRecord; layers: LayerState }) {
  const qc = useQueryClient();
  const reduce = useReducedMotion();
  const { hoveredId, source, selectedId, setHover, select } = useHighlight();
  const rows = useRef(new Map<string, HTMLButtonElement>());

  // Image → list: hovering or clicking a box brings its row into view.
  useEffect(() => {
    const node = source === 'image' && hoveredId ? rows.current.get(hoveredId) : undefined;
    // On stacked layouts, hovering the image must not drag the page away from it.
    if (node) revealInPanel(node, { smooth: !reduce });
  }, [hoveredId, source, reduce]);
  useEffect(() => {
    const node = selectedId ? rows.current.get(selectedId) : undefined;
    if (node && !revealInPanel(node, { center: true, smooth: !reduce }))
      node.scrollIntoView({ block: 'center', behavior: reduce ? 'auto' : 'smooth' });
  }, [selectedId, reduce]);

  const resolve = useMutation({
    mutationFn: (v: { refId: string; resolution: 'accepted' | 'kept' | 'unreadable' }) => api.resolveUncertain(analysis.id, v.refId, v.resolution),
    onSuccess: (a) => qc.setQueryData(['analysis', analysis.id], a),
  });

  const exportFile = async (format: api.ExportFormat) => {
    const out = await api.exportAnalysis(analysis.id, format);
    downloadText(out.filename, out.content, out.mime);
  };
  const pack = renderContextPack(analysis);
  const summary = analysis.overrides.summary ?? analysis.summary;
  const open = analysis.uncertain.filter((u) => !u.resolution);
  const done = analysis.uncertain.filter((u) => u.resolution);
  const base = analysis.image.filename.replace(/\.\w+$/, '');

  return (
    <div className="space-y-8 p-5">
      <section aria-labelledby="summary-h">
        <div className="mb-2 flex items-center gap-2">
          <h2 id="summary-h" className="label-mono">Summary</h2>
          {analysis.overrides.summary && <Chip tone="lime" mono className="!h-5 !px-2">edited</Chip>}
        </div>
        <p className="font-serif text-[23px] leading-[1.28] text-ink">{summary}</p>
      </section>

      <section aria-labelledby="elements-h">
        <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="elements-h" className="label-mono">Elements · {analysis.elements.length}</h2>
          <p className="flex items-center gap-3 font-mono text-[10.5px] text-muted">
            <span className="inline-flex items-center gap-1.5"><svg width="16" height="2" aria-hidden><line x1="0" y1="1" x2="16" y2="1" stroke="#9A968C" strokeWidth="2" /></svg>verified</span>
            <span className="inline-flex items-center gap-1.5"><svg width="16" height="2" aria-hidden><line x1="0" y1="1" x2="16" y2="1" stroke="#FFB020" strokeWidth="2" strokeDasharray="3 3" /></svg>below 0.6</span>
          </p>
        </div>
        <p id="elements-desc" className="sr-only">
          This list is the text alternative for the boxes drawn on the image. Focus a row to highlight its box.
        </p>
        <ul className="-mx-2.5 space-y-0.5" aria-describedby="elements-desc">
          {analysis.elements.map((el, i) => (
            <ElementRow
              key={el.id}
              ref={(node) => {
                if (node) rows.current.set(el.id, node);
                else rows.current.delete(el.id);
              }}
              el={el}
              n={i + 1}
              active={hoveredId === el.id || selectedId === el.id}
              selected={selectedId === el.id}
              hiddenLayer={!layers[el.layer]}
              onHover={(id) => setHover(id, 'list')}
              onSelect={(id) => select(selectedId === id ? null : id)}
            />
          ))}
        </ul>
      </section>

      <TablesSection tables={analysis.tables ?? []} baseName={base} />

      {analysis.uncertain.length > 0 && (
        <section aria-labelledby="unsure-h" className="space-y-3">
          <h2 id="unsure-h" className="label-mono">
            Uncertain · {open.length} open{done.length ? ` · ${done.length} resolved` : ''}
          </h2>
          {[...open, ...done].map((u) => (
            <UnsureCard
              key={u.refId}
              analysis={analysis}
              item={u}
              n={analysis.elements.findIndex((e) => e.id === u.refId) + 1}
              busy={resolve.isPending}
              onResolve={(resolution) => resolve.mutate({ refId: u.refId, resolution })}
            />
          ))}
        </section>
      )}

      <section aria-labelledby="export-h">
        <h2 id="export-h" className="label-mono mb-2">Export</h2>
        <div className="grid grid-cols-2 gap-2">
          <ExportCard icon={<FileText size={16} />} filename="context.md" description="Rendered from the JSON. For notes, Obsidian, Notion." action="download" onRun={() => exportFile('md')} />
          <ExportCard icon={<Braces size={16} />} filename="context.json" description="The validated document. Source of truth." action="download" onRun={() => exportFile('json')} />
          <ExportCard
            icon={<Package size={16} />}
            filename="Context pack"
            description="Tagged block with element ids, for Claude, Cursor or ChatGPT."
            meta={`≈ ${formatInt(estimateTokens(pack))} tokens`}
            action="copy"
            onRun={() => copyText(pack)}
          />
          {analysis.mode === 'ui' && (
            <ExportCard icon={<Palette size={16} />} filename={`${base}.tokens.json`} description="Palette, type and spacing guesses, component tree." action="download" onRun={() => exportFile('tokens')} />
          )}
        </div>
      </section>
    </div>
  );
}
