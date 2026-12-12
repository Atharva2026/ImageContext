import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { cn } from '@/lib/cn';

export type MenuItem = { id: string; label: ReactNode; hint?: string; disabled?: boolean; onSelect: () => void };

/** Small popover menu with keyboard support (arrows, Enter, Escape). */
export function Menu({
  trigger,
  items,
  align = 'right',
  label,
}: {
  trigger: (props: { open: boolean; toggle: () => void; id: string }) => ReactNode;
  items: MenuItem[];
  align?: 'left' | 'right';
  label: string;
}) {
  const [open, setOpen] = useState(false);
  const [index, setIndex] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const id = useId();

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', onDown);
    setIndex(0);
    requestAnimationFrame(() => list.current?.focus());
    return () => document.removeEventListener('mousedown', onDown);
  }, [open]);

  const choose = (item: MenuItem) => {
    if (item.disabled) return;
    setOpen(false);
    item.onSelect();
  };

  return (
    <div ref={root} className="relative">
      {trigger({ open, toggle: () => setOpen((o) => !o), id })}
      <AnimatePresence>
        {open && (
          <motion.ul
            ref={list}
            id={id}
            role="menu"
            aria-label={label}
            tabIndex={-1}
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.15 }}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setOpen(false);
              if (e.key === 'ArrowDown') {
                e.preventDefault();
                setIndex((i) => (i + 1) % items.length);
              }
              if (e.key === 'ArrowUp') {
                e.preventDefault();
                setIndex((i) => (i - 1 + items.length) % items.length);
              }
              if (e.key === 'Enter') {
                e.preventDefault();
                choose(items[index]);
              }
            }}
            className={cn(
              'absolute top-[calc(100%+6px)] z-50 min-w-[230px] rounded-card border border-line-2 bg-raised p-1 shadow-specimen outline-none',
              align === 'right' ? 'right-0' : 'left-0',
            )}
          >
            {items.map((item, i) => (
              <li
                key={item.id}
                role="menuitem"
                aria-disabled={item.disabled}
                onMouseEnter={() => setIndex(i)}
                onClick={() => choose(item)}
                className={cn(
                  'flex min-h-[40px] cursor-pointer items-center gap-3 rounded-ctl px-3 text-[13px]',
                  i === index && 'bg-hover',
                  item.disabled && 'cursor-not-allowed opacity-50',
                )}
              >
                <span className="flex-1">{item.label}</span>
                {item.hint && <span className="font-mono text-[11px] text-muted">{item.hint}</span>}
              </li>
            ))}
          </motion.ul>
        )}
      </AnimatePresence>
    </div>
  );
}
