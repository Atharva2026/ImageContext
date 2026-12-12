import type { PaletteEntry } from '@/types';
import { formatShare } from '@/lib/format';

/** Deterministic palette (k-means, not the model): proportional segments plus a hex/share legend. */
export function ColourStrip({ palette }: { palette: PaletteEntry[] }) {
  return (
    <figure className="w-full">
      <div className="flex h-7 w-full overflow-hidden rounded-img border border-line-2" role="img" aria-label={`Palette: ${palette.map((p) => `${p.hex} ${formatShare(p.share)}`).join(', ')}`}>
        {palette.map((p) => (
          <div key={p.hex} style={{ flexGrow: p.share, background: p.hex }} className="h-full min-w-[3px] border-r border-bg/40 last:border-0" title={`${p.hex} · ${formatShare(p.share)}`} />
        ))}
      </div>
      <figcaption className="mt-2 flex flex-wrap gap-x-4 gap-y-1 font-mono text-[11px] text-muted">
        {palette.map((p) => (
          <span key={p.hex} className="inline-flex items-center gap-1.5">
            <span aria-hidden className="h-2.5 w-2.5 rounded-[2px] border border-line-3" style={{ background: p.hex }} />
            <span className="text-ink/90">{p.hex}</span>
            <span>{formatShare(p.share)}</span>
          </span>
        ))}
      </figcaption>
    </figure>
  );
}
