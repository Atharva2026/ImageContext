import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { ChevronDown, ChevronLeft, ChevronRight, Download, RotateCw, ScanSearch } from 'lucide-react';
import type { AnalysisRecord, Mode } from '@/types';
import * as api from '@/services/api';
import { LAYERS, MODES, modeLabel } from '@/lib/layers';
import { useHotkeys } from '@/lib/keyboard';
import { copyText, downloadText } from '@/lib/download';
import { formatInt, formatMs, formatUsd, relativeTime, shortHash } from '@/lib/format';
import { renderContextPack } from '@/features/editor/blocks';
import { MarkdownTab } from '@/features/editor/MarkdownTab';
import { ChatTab } from '@/features/chat/ChatTab';
import { TopBar, SearchPill } from '@/components/AppShell';
import { BoxOverlay } from '@/components/BoxOverlay';
import { RegionAsk } from './RegionAsk';
import { LayerToggle } from '@/components/LayerToggle';
import { ColourStrip } from '@/components/ColourStrip';
import { PipelineLog } from '@/components/PipelineLog';
import { SerifTitle } from '@/components/SerifTitle';
import { Chip } from '@/components/Chip';
import { Menu } from '@/components/Menu';
import { Banner } from '@/components/States';
import { useHighlight } from './highlight';
import { useLayers } from './useLayers';
import { Specimen } from './Specimen';
import { StructuredTab } from './StructuredTab';
import { JsonTab } from './JsonTab';
import { AnalysisPanel, type SheetSize, type TabKey } from './AnalysisPanel';

export function ResultsView({ analysis: a, forcePartial = false }: { analysis: AnalysisRecord; forcePartial?: boolean }) {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { layers, toggle } = useLayers();
  const { select, selectedId } = useHighlight();
  const [tab, setTab] = useState<TabKey>('structured');
  const [sheet, setSheet] = useState<SheetSize>('peek');
  const numbers = useMemo(() => new Map(a.elements.map((e, i) => [e.id, i + 1])), [a.elements]);
  const { data: projects = [] } = useQuery({ queryKey: ['projects'], queryFn: api.listProjects });
  const project = projects.find((p) => p.id === a.projectId);
  const partial = forcePartial || a.status === 'partial';

  // Deep link from search: /analyses/:id?el=el_5
  useEffect(() => {
    const el = params.get('el');
    if (el) select(el);
  }, [params, select]);

  const [asking, setAsking] = useState(false);
  useHotkeys([
    { combo: 'escape', handler: () => select(null) },
    { combo: 'r', handler: () => setAsking((v) => !v) },
  ]);

  const rerun = useMutation({
    mutationFn: (mode: Mode) => api.createAnalysis({ rerunOf: a.id, mode, projectId: a.projectId }),
    onSuccess: ({ analysisId }) => navigate(`/analyses/${analysisId}`),
  });

  const doExport = async (format: api.ExportFormat) => {
    if (format === 'pack') return copyText(renderContextPack(a));
    const out = await api.exportAnalysis(a.id, format);
    downloadText(out.filename, out.content, out.mime);
  };

  const onBoxClick = (id: string) => {
    select(selectedId === id ? null : id);
    setTab('structured');
    if (sheet === 'peek') setSheet('half');
  };

  const counts = {
    components: a.elements.filter((e) => e.layer === 'components').length,
    text: a.elements.filter((e) => e.layer === 'text').length,
    colours: a.palette.length,
    unsure: a.elements.filter((e) => e.layer === 'unsure').length,
  };

  return (
    <>
      <TopBar>
        <nav aria-label="Breadcrumb" className="min-w-0 font-mono text-[12px] text-muted">
          <ol className="flex min-w-0 items-center gap-1.5">
            <li className="max-sm:hidden">
              {project ? <Link to={`/projects/${project.id}`} className="hover:text-ink">{project.name}</Link> : <Link to="/library" className="hover:text-ink">Library</Link>}
            </li>
            <li aria-hidden className="max-sm:hidden">/</li>
            {a.batch && (
              <>
                <li className="max-sm:hidden">
                  <Link to={`/batches/${a.batch.id}`} className="hover:text-ink">{a.batch.label}</Link>
                </li>
                <li aria-hidden className="max-sm:hidden">/</li>
              </>
            )}
            <li aria-current="page" className="truncate text-ink">{a.image.filename}</li>
          </ol>
        </nav>
        {a.batch && <BatchStepper batch={a.batch} />}
        <div className="flex items-center gap-1.5 max-md:hidden">
          <Chip>
            {modeLabel(a.mode)} · <span className="font-mono text-[11px]">auto {a.routeConfidence.toFixed(2)}</span>
          </Chip>
          <Chip mono>
            v{a.version} · {a.edits} {a.edits === 1 ? 'edit' : 'edits'}
          </Chip>
        </div>
        <div className="flex-1" />
        <div className="flex items-center gap-2">
          <SearchPill />
          <Menu
            label="Re-run as"
            trigger={({ open, toggle: t, id }) => (
              <button type="button" className="btn-ghost max-sm:!px-3" aria-haspopup="menu" aria-expanded={open} aria-controls={id} onClick={t} disabled={rerun.isPending}>
                <RotateCw size={15} aria-hidden className={rerun.isPending ? 'animate-spin' : undefined} />
                <span className="max-sm:sr-only">Re-run as…</span>
              </button>
            )}
            items={MODES.filter((m) => m.id !== 'auto').map((m) => ({
              id: m.id,
              label: m.label,
              hint: m.id === a.mode ? 'current' : undefined,
              onSelect: () => rerun.mutate(m.id),
            }))}
          />
          <Menu
            label="Export"
            trigger={({ open, toggle: t, id }) => (
              <button type="button" className="btn-primary max-sm:!px-3" aria-haspopup="menu" aria-expanded={open} aria-controls={id} onClick={t}>
                <Download size={15} aria-hidden />
                <span className="max-sm:sr-only">Export</span>
                <ChevronDown size={14} aria-hidden className="-mr-1 max-sm:hidden" />
              </button>
            )}
            items={[
              { id: 'md', label: 'context.md', hint: 'Markdown', onSelect: () => doExport('md') },
              { id: 'json', label: 'context.json', hint: 'JSON', onSelect: () => doExport('json') },
              { id: 'pack', label: 'Copy context pack', hint: 'for agents', onSelect: () => doExport('pack') },
              ...(a.mode === 'ui' ? [{ id: 'tokens', label: 'design-tokens.json', hint: 'UI only', onSelect: () => doExport('tokens') }] : []),
            ]}
          />
        </div>
      </TopBar>

      <main id="main" className="grid flex-1 lg:grid-cols-[minmax(0,65fr)_minmax(360px,35fr)]">
        <section aria-labelledby="specimen-title" className="lighttable min-w-0 px-4 pb-8 pt-6 md:px-8 max-md:pb-[60vh]">
          <div className="mx-auto max-w-[1080px] space-y-5">
            <div>
              <p className="label-mono">
                Specimen {String(a.specimenNo).padStart(3, '0')} · analysed {relativeTime(a.createdAt)}
              </p>
              <SerifTitle text={a.title} className="mt-2 text-[34px] md:text-[42px]" />
              <span id="specimen-title" className="sr-only">{a.title.replace(/[{}]/g, '')}</span>
            </div>

            {partial && (
              <Banner
                title="Partial result."
                action={
                  <button type="button" className="btn-ghost !min-h-[36px] !px-3 !text-[12px]" onClick={() => rerun.mutate(a.mode as Mode)}>
                    <RotateCw size={14} aria-hidden /> Retry missing section
                  </button>
                }
              >
                {a.error?.message ?? 'One section did not validate and was left out. Everything shown here passed validation.'}
              </Banner>
            )}

            <div role="toolbar" aria-label="Layers (keys 1 to 4)" className="scrollbar-none -mx-4 flex gap-2 overflow-x-auto px-4 md:mx-0 md:px-0">
              {LAYERS.map((l) => (
                <LayerToggle key={l.key} label={l.label} color={l.color} hotkey={l.hotkey} pressed={layers[l.key]} count={counts[l.key]} onToggle={() => toggle(l.key)} />
              ))}
              <span className="mx-1 w-px shrink-0 self-stretch bg-line-2" aria-hidden />
              <button
                type="button"
                aria-pressed={asking}
                aria-keyshortcuts="r"
                onClick={() => setAsking((v) => !v)}
                className={
                  'inline-flex min-h-[44px] shrink-0 items-center gap-2 rounded-ctl border px-3 text-[13px] transition-colors duration-150 ' +
                  (asking ? 'border-lime/50 bg-lime/[0.06] text-lime' : 'border-line-1 text-muted hover:text-ink')
                }
              >
                <ScanSearch size={15} aria-hidden /> Ask about a region <kbd className="font-mono text-[11px] opacity-70">R</kbd>
              </button>
            </div>

            <div className="py-3">
              <Specimen image={a.image} alt={`${a.image.filename}: ${a.summary}`} describedBy="elements-h">
                <BoxOverlay elements={a.elements} numbers={numbers} isVisible={(el) => layers[el.layer]} stagger onBoxClick={onBoxClick} />
                {asking && <RegionAsk analysis={a} onDone={() => setAsking(false)} />}
              </Specimen>
            </div>

            {layers.colours && <ColourStrip palette={a.palette} />}

            <PipelineLog stages={a.stages} totalMs={a.latencyMs} />
          </div>
        </section>

        <AnalysisPanel tab={tab} onTab={setTab} sheet={sheet} onSheet={setSheet}>
          {tab === 'structured' && <StructuredTab analysis={a} layers={layers} />}
          {tab === 'markdown' && <MarkdownTab analysis={a} />}
          {tab === 'json' && <JsonTab analysis={a} />}
          {tab === 'chat' && <ChatTab analysis={a} />}
        </AnalysisPanel>
      </main>

      <footer className="border-t border-line-1 bg-bg px-4 py-3 md:px-6 max-md:pb-[130px]">
        <p className="flex flex-wrap gap-x-2 gap-y-1 font-mono text-[11px] text-muted">
          {[
            a.model,
            `prompt ${a.promptVersion}`,
            `schema ${a.schemaVersion}`,
            `${formatInt(a.tokens)} tokens`,
            formatUsd(a.costUsd),
            formatMs(a.latencyMs),
            a.image.exifStripped ? 'EXIF stripped' : 'EXIF kept',
            `#${shortHash(a.image.sha256)}`,
          ].map((s, i) => (
            <span key={s} className="whitespace-nowrap">
              {i > 0 && <span aria-hidden className="mr-2 text-line-3">·</span>}
              {s}
            </span>
          ))}
        </p>
      </footer>
    </>
  );
}

/** "2 / 12" with previous/next, for an analysis that is one page or file of a batch. */
function BatchStepper({ batch }: { batch: NonNullable<AnalysisRecord['batch']> }) {
  const navigate = useNavigate();
  useHotkeys([
    { combo: '[', handler: () => batch.prevId && navigate(`/analyses/${batch.prevId}`) },
    { combo: ']', handler: () => batch.nextId && navigate(`/analyses/${batch.nextId}`) },
  ]);
  const step = 'btn-quiet !min-h-[36px] !px-1.5 disabled:opacity-30';
  return (
    <div className="flex items-center font-mono text-[12px] text-muted" aria-label="Pages in this batch">
      <button type="button" className={step} disabled={!batch.prevId} onClick={() => navigate(`/analyses/${batch.prevId}`)} aria-label="Previous page ([)">
        <ChevronLeft size={15} aria-hidden />
      </button>
      <span className="tabular-nums">
        <span className="text-ink">{batch.index + 1}</span> / {batch.total}
      </span>
      <button type="button" className={step} disabled={!batch.nextId} onClick={() => navigate(`/analyses/${batch.nextId}`)} aria-label="Next page (])">
        <ChevronRight size={15} aria-hidden />
      </button>
    </div>
  );
}
