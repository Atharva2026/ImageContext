import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { FileDown, FolderOpen, Library, Search, Settings, Upload } from 'lucide-react';
import * as api from '@/services/api';
import type { SearchHit } from '@/types';
import { usePalette } from '@/features/search/palette';
import { downloadText } from '@/lib/download';
import { modeShort } from '@/lib/layers';
import { cn } from '@/lib/cn';
import { CropThumb } from './CropThumb';
import { HighlightedText } from './HighlightedText';

type Item =
  | { kind: 'hit'; id: string; hit: SearchHit }
  | { kind: 'command'; id: string; label: string; icon: ReactNode; hint?: string; run: () => void };

export function CommandPalette() {
  const { open, setOpen } = usePalette();
  const [q, setQ] = useState('');
  const [index, setIndex] = useState(0);
  const navigate = useNavigate();
  const location = useLocation();
  const input = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const restoreFocus = useRef<HTMLElement | null>(null);
  const { data: projects = [] } = useQuery({ queryKey: ['projects'], queryFn: api.listProjects, enabled: open });
  const { data: searchHits } = useQuery({
    queryKey: ['search', q.trim()],
    queryFn: () => api.search(q.trim()),
    enabled: open && q.trim().length > 0,
    placeholderData: keepPreviousData,
    staleTime: 10_000,
  });

  const currentId = location.pathname.match(/^\/analyses\/([^/]+)/)?.[1];

  useEffect(() => {
    if (open) {
      restoreFocus.current = document.activeElement as HTMLElement;
      setQ('');
      setIndex(0);
      requestAnimationFrame(() => input.current?.focus());
    } else restoreFocus.current?.focus?.();
  }, [open]);

  const items = useMemo<Item[]>(() => {
    const go = (to: string) => () => navigate(to);
    const commands: Item[] = [
      { kind: 'command', id: 'upload', label: 'Upload an image', icon: <Upload size={15} />, hint: 'Workspace', run: go('/') },
      ...(currentId
        ? (['md', 'json', 'pack'] as const).map<Item>((f) => ({
            kind: 'command',
            id: `export-${f}`,
            label: `Export current as ${f === 'pack' ? 'context pack' : `context.${f}`}`,
            icon: <FileDown size={15} />,
            hint: currentId,
            run: async () => {
              const out = await api.exportAnalysis(currentId, f);
              downloadText(out.filename, out.content, out.mime);
            },
          }))
        : []),
      { kind: 'command', id: 'library', label: 'Open library', icon: <Library size={15} />, run: go('/library') },
      ...projects.map<Item>((p) => ({ kind: 'command', id: `proj-${p.id}`, label: `Go to project · ${p.name}`, icon: <FolderOpen size={15} />, hint: `${p.count}`, run: go(`/projects/${p.id}`) })),
      { kind: 'command', id: 'settings', label: 'Settings · API tokens and usage', icon: <Settings size={15} />, run: go('/settings') },
    ];
    const needle = q.trim().toLowerCase();
    const hits: Item[] = (searchHits ?? []).slice(0, 6).map((hit) => ({ kind: 'hit', id: `${hit.analysisId}-${hit.elementId ?? hit.label}`, hit }));
    const cmds = needle ? commands.filter((c) => c.kind === 'command' && c.label.toLowerCase().includes(needle)) : commands;
    return [...hits, ...cmds];
  }, [q, projects, currentId, navigate, searchHits]);

  useEffect(() => {
    setIndex(0);
  }, [q]);
  useEffect(() => {
    listRef.current?.querySelector(`[data-index="${index}"]`)?.scrollIntoView({ block: 'nearest' });
  }, [index]);

  const run = (item: Item | undefined) => {
    if (!item) return;
    setOpen(false);
    if (item.kind === 'hit') navigate(`/analyses/${item.hit.analysisId}${item.hit.elementId ? `?el=${item.hit.elementId}` : ''}`);
    else item.run();
  };

  const hitCount = items.filter((i) => i.kind === 'hit').length;

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          className="fixed inset-0 z-[100] flex items-start justify-center bg-bg/80 px-3 pt-[12vh]"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15 }}
          onMouseDown={(e) => e.target === e.currentTarget && setOpen(false)}
        >
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label="Search and commands"
            initial={{ opacity: 0, y: -8, scale: 0.985 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8, scale: 0.985 }}
            transition={{ duration: 0.18 }}
            className="w-full max-w-[640px] overflow-hidden rounded-card border border-line-2 bg-panel shadow-specimen"
            onKeyDown={(e) => {
              if (e.key === 'Escape') setOpen(false);
              if (e.key === 'ArrowDown') (e.preventDefault(), setIndex((i) => Math.min(items.length - 1, i + 1)));
              if (e.key === 'ArrowUp') (e.preventDefault(), setIndex((i) => Math.max(0, i - 1)));
              if (e.key === 'Enter') (e.preventDefault(), run(items[index]));
              if (e.key === 'Tab') e.preventDefault();
            }}
          >
            <div className="flex items-center gap-3 border-b border-line-1 px-4">
              <Search size={17} className="text-muted" aria-hidden />
              <input
                ref={input}
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Search text and elements in every image…"
                aria-label="Search"
                role="combobox"
                aria-expanded="true"
                aria-controls="palette-list"
                aria-activedescendant={items[index] ? `pal-${items[index].id}` : undefined}
                className="h-14 flex-1 bg-transparent text-[15px] text-ink placeholder:text-muted focus:outline-none"
              />
              <span className="kbd">esc</span>
            </div>
            <div ref={listRef} id="palette-list" role="listbox" className="thin-scroll max-h-[56vh] overflow-y-auto p-2">
              {q.trim() && hitCount === 0 && (
                <div className="lighttable mb-2 rounded-ctl border border-dashed border-line-2 px-4 py-6 text-center">
                  <p className="font-serif text-[20px] text-ink">Nothing matches “{q.trim()}”.</p>
                  <p className="mt-1 text-[12.5px] text-muted">Search looks at element labels and extracted text. Try a shorter word.</p>
                </div>
              )}
              {hitCount > 0 && <p className="label-mono px-2 pb-1 pt-1">Matches · {hitCount}</p>}
              {items.map((item, i) => {
                const header = item.kind === 'command' && (i === 0 || items[i - 1].kind === 'hit');
                return (
                  <div key={item.id}>
                    {header && <p className="label-mono px-2 pb-1 pt-3">Commands</p>}
                    <div
                      id={`pal-${item.id}`}
                      role="option"
                      aria-selected={i === index}
                      data-index={i}
                      onMouseMove={() => setIndex(i)}
                      onClick={() => run(item)}
                      className={cn('flex min-h-[44px] cursor-pointer items-center gap-3 rounded-ctl px-2 py-1.5', i === index && 'bg-hover')}
                    >
                      {item.kind === 'hit' ? <HitRow hit={item.hit} /> : (
                        <>
                          <span className="flex h-8 w-8 items-center justify-center rounded-ctl border border-line-2 text-muted" aria-hidden>
                            {item.icon}
                          </span>
                          <span className="flex-1 text-[13.5px]">{item.label}</span>
                          {item.hint && <span className="font-mono text-[11px] text-muted">{item.hint}</span>}
                        </>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="flex gap-4 border-t border-line-1 px-4 py-2 font-mono text-[11px] text-muted">
              <span><span className="kbd">↑</span> <span className="kbd">↓</span> move</span>
              <span><span className="kbd">↵</span> open</span>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

function HitRow({ hit }: { hit: SearchHit }) {
  const peek = api.peekAnalysis(hit.analysisId);
  const image = hit.image ?? peek?.image;
  const mode = hit.mode ?? peek?.mode;
  if (!image) return null;
  const a = { image, mode: mode ?? 'general' };
  return (
    <>
      {hit.box ? (
        <CropThumb src={a.image.url} image={a.image} box={hit.box} width={64} height={44} pad={0.25} className="ring-1 ring-lime/50" />
      ) : (
        <span className="h-11 w-16 rounded-img bg-raised" />
      )}
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[13.5px] text-ink">
          <HighlightedText text={hit.label} match={hit.match} />
        </span>
        <span className="block truncate font-mono text-[11px] text-muted">
          {hit.match ? hit.kind : <mark className="rounded-[2px] bg-lime/25 px-0.5 text-lime">{hit.kind}</mark>} · {hit.elementId ?? 'section'} · {a.image.filename}
        </span>
      </span>
      <span className="font-mono text-[11px] text-muted">{modeShort(a.mode)}</span>
    </>
  );
}
