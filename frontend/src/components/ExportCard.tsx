import { useState, type ReactNode } from 'react';
import { Check, Copy, Download } from 'lucide-react';

export function ExportCard({
  icon,
  filename,
  description,
  meta,
  action,
  onRun,
}: {
  icon: ReactNode;
  filename: string;
  description: string;
  meta?: string;
  action: 'download' | 'copy';
  onRun: () => Promise<void> | void;
}) {
  const [done, setDone] = useState(false);
  const run = async () => {
    await onRun();
    setDone(true);
    window.setTimeout(() => setDone(false), 1600);
  };
  return (
    <button
      type="button"
      onClick={run}
      className="group flex min-h-[44px] flex-col gap-2 rounded-card border border-line-1 bg-raised p-3 text-left transition-colors duration-150 hover:border-line-3 hover:bg-hover"
    >
      <span className="flex w-full items-center gap-2 text-muted">
        <span aria-hidden className="text-ink/80">{icon}</span>
        <span className="ml-auto inline-flex items-center gap-1 font-mono text-[11px] group-hover:text-ink">
          {done ? <Check size={13} className="text-lime" aria-hidden /> : action === 'copy' ? <Copy size={13} aria-hidden /> : <Download size={13} aria-hidden />}
          <span aria-live="polite">{done ? (action === 'copy' ? 'Copied' : 'Saved') : action === 'copy' ? 'Copy' : 'Download'}</span>
        </span>
      </span>
      <span className="font-mono text-[12.5px] text-ink">{filename}</span>
      <span className="text-[12px] leading-snug text-muted">{description}</span>
      {meta && <span className="font-mono text-[11px] text-lime">{meta}</span>}
    </button>
  );
}
