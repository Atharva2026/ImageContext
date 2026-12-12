import { createElement } from 'react';
import { cn } from '@/lib/cn';

/** Serif heading; the word in {braces} is set in italic. */
export function SerifTitle({ text, as = 'h1', className }: { text: string; as?: 'h1' | 'h2' | 'h3'; className?: string }) {
  const parts = text.split(/(\{[^}]+\})/g).filter(Boolean);
  return createElement(
    as,
    { className: cn('font-serif font-normal leading-[1.05] tracking-[-0.01em] text-ink', className) },
    parts.map((p, i) =>
      p.startsWith('{') ? (
        <em key={i} className="italic text-lime">
          {p.slice(1, -1)}
        </em>
      ) : (
        <span key={i}>{p}</span>
      ),
    ),
  );
}
