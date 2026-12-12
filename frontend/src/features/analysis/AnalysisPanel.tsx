import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { ChevronUp } from 'lucide-react';
import { cn } from '@/lib/cn';

export type TabKey = 'structured' | 'markdown' | 'json' | 'chat';
const TABS: { key: TabKey; label: string }[] = [
  { key: 'structured', label: 'Structured' },
  { key: 'markdown', label: 'Markdown' },
  { key: 'json', label: 'JSON' },
  { key: 'chat', label: 'Chat' },
];

export type SheetSize = 'peek' | 'half' | 'full';

/**
 * Right-hand panel on desktop; flows below the image on tablets; a bottom sheet on phones.
 */
export function AnalysisPanel({
  tab,
  onTab,
  sheet,
  onSheet,
  children,
}: {
  tab: TabKey;
  onTab: (t: TabKey) => void;
  sheet: SheetSize;
  onSheet: (s: SheetSize) => void;
  children: ReactNode;
}) {
  const reduce = useReducedMotion();
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const scroller = useRef<HTMLDivElement>(null);
  const [mounted, setMounted] = useState(false);
  useEffect(() => {
    setMounted(true);
  }, []);
  useEffect(() => {
    if (mounted) scroller.current?.scrollTo({ top: 0 });
  }, [tab]); // eslint-disable-line react-hooks/exhaustive-deps

  const onKey = (e: KeyboardEvent) => {
    const i = TABS.findIndex((t) => t.key === tab);
    const next = e.key === 'ArrowRight' ? (i + 1) % TABS.length : e.key === 'ArrowLeft' ? (i - 1 + TABS.length) % TABS.length : -1;
    if (next < 0) return;
    e.preventDefault();
    onTab(TABS[next].key);
    tabRefs.current[TABS[next].key]?.focus();
  };

  return (
    <aside
      aria-label="Analysis"
      className={cn(
        'flex min-w-0 flex-col bg-panel',
        'lg:sticky lg:top-[60px] lg:h-[calc(100vh-60px)] lg:border-l lg:border-line-1',
        'md:max-lg:border-t md:max-lg:border-line-1',
        'max-md:fixed max-md:inset-x-0 max-md:bottom-0 max-md:z-30 max-md:rounded-t-[16px] max-md:border-t max-md:border-line-2 max-md:shadow-[0_-20px_50px_-10px_rgb(0_0_0/0.7)] max-md:transition-[height] max-md:duration-200',
        sheet === 'peek' && 'max-md:h-[118px]',
        sheet === 'half' && 'max-md:h-[55vh]',
        sheet === 'full' && 'max-md:h-[90vh]',
      )}
    >
      <button
        type="button"
        className="flex min-h-[44px] w-full flex-col items-center justify-center md:hidden"
        aria-label={sheet === 'full' ? 'Collapse panel' : 'Expand panel'}
        aria-expanded={sheet !== 'peek'}
        onClick={() => onSheet(sheet === 'peek' ? 'half' : sheet === 'half' ? 'full' : 'peek')}
      >
        <span className="h-1 w-10 rounded-full bg-line-3" aria-hidden />
        <ChevronUp size={14} aria-hidden className={cn('mt-0.5 text-muted transition-transform', sheet === 'full' && 'rotate-180')} />
      </button>
      <div role="tablist" aria-label="Analysis views" onKeyDown={onKey} className="flex shrink-0 gap-1 border-b border-line-1 px-3">
        {TABS.map((t) => (
          <button
            key={t.key}
            ref={(n) => {
              tabRefs.current[t.key] = n;
            }}
            role="tab"
            id={`tab-${t.key}`}
            aria-selected={tab === t.key}
            aria-controls="analysis-tabpanel"
            tabIndex={tab === t.key ? 0 : -1}
            onClick={() => {
              onTab(t.key);
              if (sheet === 'peek') onSheet('half');
            }}
            className={cn('relative min-h-[46px] px-3 text-[13px] transition-colors duration-150', tab === t.key ? 'text-ink' : 'text-muted hover:text-ink')}
          >
            {t.label}
            {tab === t.key && (
              <motion.span layoutId="tab-underline" className="absolute inset-x-2 -bottom-px h-[2px] rounded-full bg-lime" transition={{ duration: reduce ? 0 : 0.2 }} />
            )}
          </button>
        ))}
      </div>
      <div ref={scroller} data-scroller className="thin-scroll min-h-0 flex-1 lg:overflow-y-auto max-md:overflow-y-auto">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={tab}
            id="analysis-tabpanel"
            role="tabpanel"
            aria-labelledby={`tab-${tab}`}
            initial={reduce ? false : { opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reduce ? undefined : { opacity: 0, y: -4 }}
            transition={{ duration: 0.16 }}
            className="h-full"
          >
            {children}
          </motion.div>
        </AnimatePresence>
      </div>
    </aside>
  );
}
