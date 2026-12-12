import { useState } from 'react';
import { Check, Copy, Download } from 'lucide-react';
import type { DataTable } from '@/types';
import { cn } from '@/lib/cn';
import { toCsv } from '@/lib/csv';
import { copyText, downloadText } from '@/lib/download';
import { useHighlight } from './highlight';

/** Tables read from the image as real rows and columns, each copyable or downloadable as CSV. */
export function TablesSection({ tables, baseName }: { tables: DataTable[]; baseName: string }) {
  if (!tables.length) return null;
  return (
    <section aria-labelledby="tables-h" className="space-y-4">
      <h2 id="tables-h" className="label-mono">
        Tables · {tables.length}
      </h2>
      {tables.map((t, i) => (
        <TableCard key={t.id} table={t} filename={`${baseName}${tables.length > 1 ? `-table-${i + 1}` : '-table'}.csv`} n={i + 1} />
      ))}
    </section>
  );
}

function TableCard({ table: t, filename, n }: { table: DataTable; filename: string; n: number }) {
  const { hoveredId, selectedId, setHover, select } = useHighlight();
  const [copied, setCopied] = useState(false);
  const head = t.hasHeader ? t.rows[0] : null;
  const body = t.hasHeader ? t.rows.slice(1) : t.rows;
  const active = hoveredId === t.id || selectedId === t.id;
  const csv = toCsv(t.rows);
  const cols = t.rows[0]?.length ?? 0;

  return (
    <figure
      className={cn('overflow-hidden rounded-card border transition-colors', active ? 'border-line-3' : 'border-line-1')}
      onMouseEnter={() => setHover(t.id, 'list')}
      onMouseLeave={() => setHover(null)}
    >
      <figcaption className="flex flex-wrap items-center gap-2 border-b border-line-1 px-3 py-2">
        <button type="button" className="min-w-0 flex-1 truncate text-left text-[13.5px] text-ink hover:underline" onClick={() => select(selectedId === t.id ? null : t.id)}>
          {t.caption ?? `Table ${n}`}
        </button>
        <span className={cn('font-mono text-[11px]', t.confidence < 0.6 ? 'text-amber' : 'text-muted')}>
          {body.length} × {cols} · {t.confidence.toFixed(2)}
        </span>
        <button
          type="button"
          className="btn-quiet !min-h-[30px] !px-2 !text-[12px]"
          onClick={async () => {
            await copyText(csv);
            setCopied(true);
            setTimeout(() => setCopied(false), 1400);
          }}
        >
          {copied ? <Check size={13} aria-hidden /> : <Copy size={13} aria-hidden />} {copied ? 'Copied' : 'Copy CSV'}
        </button>
        <button type="button" className="btn-quiet !min-h-[30px] !px-2 !text-[12px]" onClick={() => downloadText(filename, csv, 'text/csv')}>
          <Download size={13} aria-hidden /> CSV
        </button>
      </figcaption>
      <div className="max-h-[320px] overflow-auto">
        <table className="w-full border-collapse text-[12.5px]">
          {head && (
            <thead className="sticky top-0 bg-raised">
              <tr>
                {head.map((c, i) => (
                  <th key={i} scope="col" className="border-b border-line-2 px-3 py-1.5 text-left font-medium text-ink">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
          )}
          <tbody>
            {body.map((row, r) => (
              <tr key={r} className="border-b border-line-1 last:border-0">
                {row.map((c, i) => (
                  <td key={i} className={cn('px-3 py-1.5 align-top', c === 'UNREADABLE' ? 'font-mono text-amber' : 'text-ink/90')}>
                    {c}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  );
}
