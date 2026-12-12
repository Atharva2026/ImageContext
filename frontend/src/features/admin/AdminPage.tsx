import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import type { AdminOverview } from '@/types';
import * as api from '@/services/api';
import { cn } from '@/lib/cn';
import { formatInt, formatMs, formatUsd, relativeTime } from '@/lib/format';
import { TopBar } from '@/components/AppShell';
import { SerifTitle } from '@/components/SerifTitle';
import { DotSkeleton, EmptyFrame } from '@/components/States';

const pct = (v: number | null) => (v === null ? '—' : `${(v * 100).toFixed(v < 0.1 && v > 0 ? 1 : 0)}%`);
const RANGES = [7, 14, 30, 90] as const;

/** Operator view, for signed-in users in ADMIN_USER_IDS. Everyone else sees an ordinary "page not found" (the API answers 404 too). */
export function AdminPage() {
  const [days, setDays] = useState<number>(14);
  const usage = useQuery({ queryKey: ['usage'], queryFn: api.getUsage });
  const isAdmin = usage.data?.isAdmin === true;
  const q = useQuery({ queryKey: ['admin', days], queryFn: () => api.getAdminOverview(days), retry: false, enabled: isAdmin });

  if (usage.isPending) return <TopBar />;
  if (!isAdmin)
    return (
      <>
        <TopBar />
        <main id="main" className="mx-auto w-full max-w-[880px] flex-1 px-4 pt-16 md:px-8">
          <EmptyFrame title="This page does not exist.">Check the address, or go back to the workspace.</EmptyFrame>
        </main>
      </>
    );

  return (
    <>
      <TopBar />
      <main id="main" className="mx-auto w-full max-w-[1180px] flex-1 space-y-10 px-4 pb-16 pt-8 md:px-8 md:pt-12">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="label-mono">Admin</p>
            <SerifTitle text="How it is {running}." className="mt-2 text-[38px] md:text-[50px]" />
          </div>
          <div role="group" aria-label="Time range" className="flex gap-1.5">
            {RANGES.map((d) => (
              <button
                key={d}
                type="button"
                aria-pressed={days === d}
                onClick={() => setDays(d)}
                className={cn('min-h-[40px] rounded-ctl border px-3 font-mono text-[12px]', days === d ? 'border-line-3 bg-raised text-ink' : 'border-line-1 text-muted hover:text-ink')}
              >
                {d} d
              </button>
            ))}
          </div>
        </div>
        {q.isPending ? (
          <DotSkeleton className="h-96" />
        ) : q.isError ? (
          <EmptyFrame title="Nothing here.">This page is for the people who run this server.</EmptyFrame>
        ) : (
          <Overview o={q.data} />
        )}
      </main>
    </>
  );
}

function Overview({ o }: { o: AdminOverview }) {
  const t = o.totals;
  const tiles: [string, string, string?][] = [
    ['Analyses', formatInt(t.analyses), `${t.users} ${t.users === 1 ? 'user' : 'users'}`],
    ['Failure rate', pct(t.failureRate), `${pct(t.partialRate)} partial`],
    ['Cost', formatUsd(t.costUsd), t.analyses ? `${formatUsd(t.costUsd / t.analyses)} per analysis` : undefined],
    ['Latency', t.latencyP50Ms ? formatMs(t.latencyP50Ms) : '—', t.latencyP95Ms ? `p95 ${formatMs(t.latencyP95Ms)}` : 'p50, uncached'],
    ['Cache hits', pct(t.cacheHitRate), 'same image, same settings'],
  ];
  return (
    <>
      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-card border border-line-1 bg-line-1 md:grid-cols-5">
        {tiles.map(([label, value, sub]) => (
          <div key={label} className="bg-bg p-4">
            <dt className="label-mono">{label}</dt>
            <dd className="mt-2 font-serif text-[30px] leading-none text-ink">{value}</dd>
            {sub && <dd className="mt-1.5 font-mono text-[11px] text-muted">{sub}</dd>}
          </div>
        ))}
      </dl>

      <Section title="Analyses per day" note="Hover a day for failures and cost.">
        <DailyBars daily={o.daily} days={o.days} />
      </Section>

      <div className="space-y-10">
        <Section title="Prompt versions and models" note="Failure rate, first-pass schema validity and cost, per version.">
          <Table
            head={['Version', 'Model', 'Runs', 'Failed', 'First pass', 'Latency', 'Cost / run']}
            rows={o.prompts.map((p) => [
              p.promptVersion,
              p.model,
              formatInt(p.analyses),
              pct(p.failureRate),
              pct(p.firstPassValid),
              p.avgLatencyMs ? formatMs(p.avgLatencyMs) : '—',
              formatUsd(p.avgCostUsd),
            ])}
          />
        </Section>
        <Section title="Errors" note="Failed analyses by code.">
          {o.errors.length ? (
            <Table head={['Code', 'Count', 'Example']} rows={o.errors.map((e) => [e.code, formatInt(e.count), e.example ?? ''])} />
          ) : (
            <p className="text-[13.5px] text-muted">No failures in this range.</p>
          )}
          {!!o.modes.length && (
            <p className="mt-4 font-mono text-[11.5px] text-muted">
              Modes: {o.modes.map((m) => `${m.mode} ${m.count}`).join(' · ')}
            </p>
          )}
        </Section>
      </div>

      <Section title="Users" note="Top 50 by cost. Cost counts analyses, chat, regenerations and region questions, minus refunds.">
        <Table
          head={['User', 'Analyses', 'Failed', 'Chats', 'Edits', 'Cost', 'Last analysis']}
          rows={o.users.map((u) => [
            <span key="u" className="font-mono text-[12px]" title={u.id}>
              {u.name ?? `${u.id.slice(0, 8)}…`}
            </span>,
            formatInt(u.analyses),
            formatInt(u.failed),
            formatInt(u.chats),
            formatInt(u.edits),
            formatUsd(u.costUsd),
            u.lastAt ? relativeTime(u.lastAt) : '—',
          ])}
        />
      </Section>

      <Section title="Eval history" note="Runs of evals/run.py, newest first. Lower is better for CER and value error.">
        {o.evals.length ? (
          <Table
            head={['Run', 'Provider · model', 'Prompt', 'Images', 'Routing', 'Recall', 'CER printed', 'CER hand', 'Chart err', 'Injection', 'p50']}
            rows={o.evals.map((e) => {
              const m = e.metrics;
              const n = (k: string) => (m[k] === null || m[k] === undefined ? '—' : (m[k] as number).toFixed(2));
              return [
                e.timestamp.replace(/^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2}).*/, '$1-$2-$3 $4:$5'),
                `${e.provider} · ${e.model}`,
                e.promptVersion,
                String(e.images),
                n('routing_accuracy'),
                n('element_recall'),
                n('cer_printed'),
                n('cer_handwritten'),
                n('chart_value_error'),
                e.injectionResisted ?? '—',
                m.latency_p50_s ? `${m.latency_p50_s} s` : '—',
              ];
            })}
          />
        ) : (
          <p className="text-[13.5px] text-muted">No eval reports found. Run evals/run.py to add one.</p>
        )}
      </Section>
    </>
  );
}

function Section({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3">
      <div>
        <h2 className="font-serif text-[26px] text-ink">{title}</h2>
        {note && <p className="text-[13px] text-muted">{note}</p>}
      </div>
      {children}
    </section>
  );
}

function Table({ head, rows }: { head: string[]; rows: React.ReactNode[][] }) {
  return (
    <div className="thin-scroll overflow-x-auto rounded-card border border-line-1">
      <table className="w-full text-left text-[13px]">
        <thead>
          <tr className="border-b border-line-1">
            {head.map((h, i) => (
              <th key={h} scope="col" className={cn('label-mono whitespace-nowrap px-3 py-2.5 font-normal', i > 0 && 'text-right')}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-b border-line-1 last:border-0">
              {r.map((c, j) => (
                <td key={j} className={cn('whitespace-nowrap px-3 py-2 tabular-nums text-ink/90', j > 0 && 'text-right', j === r.length - 1 && typeof c === 'string' && c.length > 40 && 'max-w-[320px] truncate')}>
                  {c}
                </td>
              ))}
            </tr>
          ))}
          {!rows.length && (
            <tr>
              <td colSpan={head.length} className="px-3 py-6 text-center text-muted">
                Nothing in this range.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

/** One series: analyses per day. Days with nothing still get a slot, so gaps read as gaps. */
function DailyBars({ daily, days }: { daily: AdminOverview['daily']; days: number }) {
  const [hover, setHover] = useState<number | null>(null);
  const byDay = new Map(daily.map((d) => [d.day, d]));
  const slots = Array.from({ length: days }, (_, i) => {
    const d = new Date(Date.now() - (days - 1 - i) * 86_400_000).toISOString().slice(0, 10);
    return byDay.get(d) ?? { day: d, analyses: 0, failed: 0, costUsd: 0 };
  });
  const max = Math.max(1, ...slots.map((s) => s.analyses));
  const W = 1000;
  const H = 180;
  const step = W / slots.length;
  const bw = Math.max(2, Math.min(28, step - 2));
  const h = hover === null ? null : slots[hover];
  return (
    <div className="relative rounded-card border border-line-1 p-4">
      <svg viewBox={`0 0 ${W} ${H + 22}`} className="block w-full" role="img" aria-label={`Analyses per day over the last ${days} days, at most ${max} in a day`} onMouseLeave={() => setHover(null)}>
        {[0.5, 1].map((f) => (
          <g key={f}>
            <line x1={0} x2={W} y1={H - (H - 16) * f} y2={H - (H - 16) * f} stroke="rgb(var(--c-line-1))" strokeWidth={1} />
            <text x={0} y={H - (H - 16) * f - 4} className="font-mono" fill="rgb(var(--c-muted))" fontSize={11}>
              {Math.round(max * f)}
            </text>
          </g>
        ))}
        <line x1={0} x2={W} y1={H} y2={H} stroke="rgb(var(--c-line-2))" strokeWidth={1} />
        {slots.map((s, i) => {
          const bh = (s.analyses / max) * (H - 16);
          const x = i * step + (step - bw) / 2;
          return (
            <g key={s.day} onMouseEnter={() => setHover(i)}>
              <rect x={i * step} y={0} width={step} height={H} fill="transparent" />
              {s.analyses > 0 && (
                <path
                  d={`M${x},${H} v${-(bh - Math.min(4, bh / 2))} q0,${-Math.min(4, bh / 2)} ${Math.min(4, bw / 2)},${-Math.min(4, bh / 2)} h${bw - 2 * Math.min(4, bw / 2)} q${Math.min(4, bw / 2)},0 ${Math.min(4, bw / 2)},${Math.min(4, bh / 2)} v${bh - Math.min(4, bh / 2)} z`}
                  fill="rgb(var(--c-lime))"
                  opacity={hover === null || hover === i ? 1 : 0.45}
                />
              )}
              {(i === 0 || i === slots.length - 1 || (slots.length <= 14 && i % 2 === 0)) && (
                <text x={i * step + step / 2} y={H + 16} textAnchor="middle" className="font-mono" fill="rgb(var(--c-muted))" fontSize={11}>
                  {s.day.slice(5)}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      {h && (
        <div
          role="status"
          className="pointer-events-none absolute top-3 rounded-ctl border border-line-3 bg-raised px-3 py-2 font-mono text-[11.5px] text-ink shadow-lg"
          style={{ left: `clamp(8px, calc(${((hover! + 0.5) / slots.length) * 100}% - 70px), calc(100% - 150px))` }}
        >
          <div className="text-muted">{h.day}</div>
          <div>{h.analyses} analyses</div>
          <div>{h.failed} failed</div>
          <div>{formatUsd(h.costUsd)}</div>
        </div>
      )}
    </div>
  );
}
