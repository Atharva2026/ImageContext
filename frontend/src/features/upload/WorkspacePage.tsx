import { useEffect, useState } from 'react';
import { Globe } from 'lucide-react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Mode } from '@/types';
import * as api from '@/services/api';
import { MODES } from '@/lib/layers';
import { useOnline } from '@/lib/online';
import { TopBar } from '@/components/AppShell';
import { ToggleChip } from '@/components/Chip';
import { SerifTitle } from '@/components/SerifTitle';
import { DotSkeleton } from '@/components/States';
import { SampleResult } from '@/components/SampleResult';
import { ContactSheet } from '@/features/library/ContactSheet';
import { DropZone, isPdf } from './DropZone';

const SAMPLES = [
  { key: 'ui', label: 'Travel dashboard' },
  { key: 'diagram', label: 'Network sketch' },
  { key: 'document', label: 'Lecture notes' },
] as const;

export function WorkspacePage() {
  const [params] = useSearchParams();
  const demo = params.get('demo');
  const projectId = params.get('project');
  const navigate = useNavigate();
  const qc = useQueryClient();
  const online = useOnline();
  const [mode, setMode] = useState<Mode>('auto');
  const [upload, setUpload] = useState<{ name: string; pct: number } | null>(null);

  useEffect(() => {
    if (demo === 'quota') {
      api.exhaustQuota();
      qc.invalidateQueries({ queryKey: ['usage'] });
    }
  }, [demo, qc]);

  const usage = useQuery({ queryKey: ['usage'], queryFn: api.getUsage });
  const recent = useQuery({ queryKey: ['analyses', 'recent'], queryFn: () => api.listAnalyses() });
  const { data: projects = [] } = useQuery({ queryKey: ['projects'], queryFn: api.listProjects });
  const targetProject = projects.find((p) => p.id === projectId);

  const start = useMutation({
    mutationFn: async (input: { file?: File; sample?: (typeof SAMPLES)[number]['key']; url?: string }) => {
      const name = input.file?.name ?? (input.url ? `capturing ${input.url.replace(/^https?:\/\//, '')}` : `${input.sample}-sample.png`);
      setUpload({ name, pct: 4 });
      const tick = window.setInterval(() => setUpload((u) => (u ? { ...u, pct: Math.min(92, u.pct + 9) } : u)), 60);
      try {
        const res = await api.createAnalysis({ ...input, mode, projectId: projectId ?? undefined, demo: demo === 'fail' ? 'failed' : demo === 'partial' ? 'partial' : undefined });
        setUpload({ name, pct: 100 });
        await new Promise((r) => setTimeout(r, 180));
        return res;
      } finally {
        clearInterval(tick);
      }
    },
    onSuccess: ({ analysisId }) => {
      qc.invalidateQueries({ queryKey: ['usage'] });
      navigate(`/analyses/${analysisId}`);
    },
    onError: () => setUpload(null),
  });

  const startBatch = useMutation({
    mutationFn: async (files: File[]) => {
      setUpload({ name: files.length === 1 ? files[0].name : `${files.length} files`, pct: 4 });
      const tick = window.setInterval(() => setUpload((u) => (u ? { ...u, pct: Math.min(92, u.pct + 3) } : u)), 120);
      try {
        return await api.createBatch({ files, mode, projectId });
      } finally {
        clearInterval(tick);
      }
    },
    onSuccess: ({ batchId }) => {
      qc.invalidateQueries({ queryKey: ['usage'] });
      qc.invalidateQueries({ queryKey: ['analyses'] });
      navigate(`/batches/${batchId}`);
    },
    onError: () => setUpload(null),
  });
  const failure = start.error ?? startBatch.error;

  const quotaReached = usage.data ? usage.data.analysesToday >= usage.data.dailyQuota : false;
  const items = demo === 'empty' ? [] : (recent.data ?? []);
  const resetsIn = usage.data ? Math.max(1, Math.round((new Date(usage.data.resetsAt).getTime() - Date.now()) / 3_600_000)) : 0;

  return (
    <>
      <TopBar />
      <main id="main" className="mx-auto w-full max-w-[1240px] flex-1 px-4 pb-16 pt-8 md:px-8 md:pt-12">
        <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="label-mono">Workspace{targetProject ? ` · into ${targetProject.name}` : ''}</p>
            <SerifTitle text="Lay an image on the {table}." className="mt-2 text-[40px] md:text-[56px]" />
            <p className="mt-3 max-w-xl text-[14.5px] text-muted">
              Screenshots, diagrams, handwritten notes and charts. Every finding is pinned to the region of the image it came from, and anything unsure is flagged instead of guessed.
            </p>
          </div>
          {usage.data && (
            <p className="font-mono text-[11px] text-muted">
              <span className={quotaReached ? 'text-amber' : 'text-ink'}>{usage.data.analysesToday}</span> / {usage.data.dailyQuota} analyses today
            </p>
          )}
        </div>

        <DropZone
          onFiles={(files) => (files.length === 1 && !isPdf(files[0]) ? start.mutate({ file: files[0] }) : startBatch.mutate(files))}
          allowPdf={!api.USE_MOCKS}
          upload={upload}
          disabled={quotaReached || !online}
          blockedMessage={
            !online ? (
              <p className="text-[14px] text-ink">You are offline. Uploading will be back when the connection is.</p>
            ) : (
              <>
                <p className="font-serif text-[26px] leading-tight text-ink">Today’s quota is used up.</p>
                <p className="mt-2 text-[13.5px] text-muted">
                  {usage.data?.dailyQuota} of {usage.data?.dailyQuota} analyses used. It resets at midnight, in about {resetsIn} h. Saved analyses, search and exports still work.
                </p>
                <Link to="/settings" className="btn-ghost mt-5">See usage</Link>
              </>
            )
          }
        />
        {!api.USE_MOCKS && <UrlForm disabled={quotaReached || !online || start.isPending} onSubmit={(url) => start.mutate({ url })} />}
        {failure && (
          <p role="alert" className="mt-3 text-[13px] text-amber">
            {failure.message}
          </p>
        )}

        <div className="mt-5 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <p className="label-mono mb-1" id="mode-label">Analyse as</p>
            <div role="radiogroup" aria-labelledby="mode-label" className="scrollbar-none -mx-1 flex gap-1.5 overflow-x-auto px-1">
              {MODES.map((m) => (
                <ToggleChip key={m.id} role="radio" pressed={mode === m.id} onClick={() => setMode(m.id)}>
                  {m.label}
                </ToggleChip>
              ))}
            </div>
          </div>
          <div>
            <p className="label-mono mb-1">No image to hand? Try a sample</p>
            <div className="flex flex-wrap gap-1.5">
              {SAMPLES.map((s) => (
                <button key={s.key} type="button" disabled={quotaReached || !!upload || !online} onClick={() => start.mutate({ sample: s.key })} className="min-h-[44px] rounded-ctl border border-line-2 px-3 text-[13px] text-ink transition-colors hover:border-line-3 hover:bg-hover disabled:opacity-50">
                  {s.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <section aria-labelledby="recent-h" className="mt-14">
          <div className="mb-4 flex items-baseline justify-between">
            <h2 id="recent-h" className="font-serif text-[28px] text-ink">Recent</h2>
            <Link to="/library" className="inline-flex min-h-[44px] items-center font-mono text-[12px] text-muted hover:text-ink">Library →</Link>
          </div>
          {recent.isPending ? (
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
              {[0, 1, 2, 3, 4].map((i) => (
                <DotSkeleton key={i} className="aspect-[16/10]" />
              ))}
            </div>
          ) : items.length ? (
            <ContactSheet items={items.slice(0, 10)} />
          ) : (
            <div>
              <p className="mb-4 max-w-[62ch] text-[14px] leading-relaxed text-muted">
                Nothing on the table yet. Here is what a finished analysis looks like. Yours will collect here as a contact sheet.
              </p>
              <SampleResult
                footer={
                  <button type="button" disabled={quotaReached || !!upload || !online} onClick={() => start.mutate({ sample: 'ui' })} className="btn-primary w-full">
                    Run this sample yourself
                  </button>
                }
              />
            </div>
          )}
        </section>
      </main>
    </>
  );
}

/** Analyse a public web page: the server screenshots it, then it is analysed like any upload. */
function UrlForm({ disabled, onSubmit }: { disabled: boolean; onSubmit: (url: string) => void }) {
  const [url, setUrl] = useState('');
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (url.trim()) onSubmit(url.trim());
      }}
      className="mt-3 flex flex-wrap items-center gap-2"
    >
      <label htmlFor="page-url" className="flex min-h-[44px] flex-1 items-center gap-2 rounded-ctl border border-line-2 bg-panel px-3 focus-within:border-lime">
        <Globe size={15} className="text-muted" aria-hidden />
        <span className="sr-only">Web page link</span>
        <input
          id="page-url"
          type="text"
          inputMode="url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="Or paste a web page link to analyse it, e.g. example.com/pricing"
          className="min-w-0 flex-1 bg-transparent text-[13.5px] text-ink placeholder:text-muted focus:outline-none"
        />
      </label>
      <button type="submit" className="btn-ghost" disabled={disabled || !url.trim()}>
        Capture and analyse
      </button>
    </form>
  );
}
