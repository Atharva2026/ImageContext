import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Check, Pencil, RefreshCw, RotateCcw, X } from 'lucide-react';
import type { AnalysisRecord } from '@/types';
import * as api from '@/services/api';
import { cn } from '@/lib/cn';
import { useOnline } from '@/lib/online';
import { Chip } from '@/components/Chip';
import { DotSkeleton } from '@/components/States';
import { lineDiff, renderBlocks, type Block } from './blocks';
import { MiniMarkdown } from './MiniMarkdown';

/** Block editor: each section is bound to a JSON path, so edits and regeneration never collide. */
export function MarkdownTab({ analysis }: { analysis: AnalysisRecord }) {
  const blocks = renderBlocks(analysis);
  return (
    <div className="space-y-4 p-5">
      <p className="font-mono text-[11px] leading-relaxed text-muted">
        {blocks.length} blocks · each bound to a JSON path · every save creates a new version (now v{analysis.version})
      </p>
      {blocks.map((b) => (
        <BlockView key={b.path} block={b} analysisId={analysis.id} />
      ))}
    </div>
  );
}

type Mode = { kind: 'view' } | { kind: 'edit'; draft: string } | { kind: 'diff'; proposal: string };

function BlockView({ block, analysisId }: { block: Block; analysisId: string }) {
  const qc = useQueryClient();
  const online = useOnline();
  const [mode, setMode] = useState<Mode>({ kind: 'view' });
  const [flash, setFlash] = useState<string | null>(null);
  const setData = (a: AnalysisRecord) => qc.setQueryData(['analysis', analysisId], a);
  const note = (t: string) => {
    setFlash(t);
    window.setTimeout(() => setFlash(null), 1800);
  };

  const save = useMutation({
    mutationFn: (content: string) => api.updateBlock(analysisId, block.path, content),
    onSuccess: (a) => (setData(a), setMode({ kind: 'view' }), note('Saved as new version')),
  });
  const regen = useMutation({
    mutationFn: () => api.regenerateBlock(analysisId, block.path),
    onSuccess: (proposal) => {
      if (block.edited) setMode({ kind: 'diff', proposal });
      else accept.mutate(proposal);
    },
  });
  const accept = useMutation({
    mutationFn: (proposal: string) => api.acceptRegenerated(analysisId, block.path, proposal),
    onSuccess: (a) => (setData(a), setMode({ kind: 'view' }), note('Regenerated')),
  });

  const headingId = `block-${block.path}`;
  return (
    <section aria-labelledby={headingId} className={cn('rounded-card border bg-raised', block.edited ? 'border-line-3' : 'border-line-1')}>
      <header className="flex flex-wrap items-center gap-2 border-b border-line-1 px-3 py-1.5">
        <h3 id={headingId} className="text-[13px] font-medium text-ink">
          {block.title}
        </h3>
        <span className="font-mono text-[11px] text-muted">{block.path}</span>
        {block.edited && <Chip tone="lime" mono className="!h-5 !px-2">edited</Chip>}
        {flash && <span className="font-mono text-[11px] text-lime" role="status">{flash}</span>}
        <span className="ml-auto flex">
          {mode.kind === 'view' && (
            <>
              <button type="button" className="btn-quiet !min-h-[40px] !px-2.5 !text-[12px]" onClick={() => setMode({ kind: 'edit', draft: block.content })} aria-label={`Edit ${block.title}`}>
                <Pencil size={14} aria-hidden /> Edit
              </button>
              {block.regenerable !== false && (
                <button type="button" className="btn-quiet !min-h-[40px] !px-2.5 !text-[12px]" disabled={regen.isPending || !online} onClick={() => regen.mutate()} aria-label={`Regenerate ${block.title}`}>
                  <RefreshCw size={14} aria-hidden className={regen.isPending ? 'animate-spin' : undefined} /> Regenerate
                </button>
              )}
            </>
          )}
        </span>
      </header>

      <div className="px-3 py-3">
        {regen.isPending ? (
          <DotSkeleton className="h-16" />
        ) : mode.kind === 'edit' ? (
          <div className="space-y-2">
            <textarea
              value={mode.draft}
              onChange={(e) => setMode({ kind: 'edit', draft: e.target.value })}
              aria-label={`${block.title} content`}
              rows={Math.min(14, Math.max(3, mode.draft.split('\n').length + 1))}
              className="w-full resize-y rounded-ctl border border-line-2 bg-bg p-2.5 font-mono text-[12.5px] leading-relaxed text-ink focus:border-lime focus:outline-none"
              autoFocus
            />
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-primary !min-h-[40px] !px-3" disabled={save.isPending} onClick={() => save.mutate(mode.draft)}>
                <Check size={15} aria-hidden /> Save
              </button>
              <button type="button" className="btn-ghost !min-h-[40px] !px-3" onClick={() => setMode({ kind: 'view' })}>
                <X size={15} aria-hidden /> Cancel
              </button>
              {block.edited && (
                <button type="button" className="btn-quiet !min-h-[40px] !px-3" onClick={() => save.mutate(block.generated)}>
                  <RotateCcw size={15} aria-hidden /> Revert to generated
                </button>
              )}
            </div>
          </div>
        ) : mode.kind === 'diff' ? (
          <DiffView mine={block.content} proposal={mode.proposal} busy={accept.isPending} onKeepMine={() => setMode({ kind: 'view' })} onUseNew={() => accept.mutate(mode.proposal)} />
        ) : (
          <MiniMarkdown source={block.content} />
        )}
      </div>
    </section>
  );
}

function DiffView({ mine, proposal, busy, onKeepMine, onUseNew }: { mine: string; proposal: string; busy: boolean; onKeepMine: () => void; onUseNew: () => void }) {
  const diff = lineDiff(mine, proposal);
  return (
    <div className="space-y-3">
      <p className="text-[12.5px] text-muted">You edited this block. Here is what changed in the regenerated version — choose which to keep.</p>
      <pre className="thin-scroll max-h-64 overflow-auto whitespace-pre-wrap rounded-ctl border border-line-2 bg-bg p-2.5 font-mono text-[12px] leading-relaxed">
        {diff.map((d, i) => (
          <div key={i} className={cn(d.type === 'add' && 'bg-lime/10 text-lime', d.type === 'del' && 'bg-amber/10 text-amber line-through decoration-amber/50', d.type === 'same' && 'text-muted')}>
            <span aria-hidden className="mr-2 select-none">{d.type === 'add' ? '+' : d.type === 'del' ? '−' : ' '}</span>
            <span className="sr-only">{d.type === 'add' ? 'added: ' : d.type === 'del' ? 'removed: ' : ''}</span>
            {d.text || ' '}
          </div>
        ))}
      </pre>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn-ghost !min-h-[40px] !px-3" onClick={onKeepMine}>Keep mine</button>
        <button type="button" className="btn-primary !min-h-[40px] !px-3" disabled={busy} onClick={onUseNew}>Use regenerated</button>
      </div>
    </div>
  );
}
