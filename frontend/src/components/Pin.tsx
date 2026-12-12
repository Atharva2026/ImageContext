import { cn } from '@/lib/cn';

/** Numbered pin, like a label on a textbook figure. Dashed ring = low confidence. */
export function Pin({
  n,
  color,
  dashed = false,
  size = 'md',
  className,
}: {
  n: number;
  color: string;
  dashed?: boolean;
  size?: 'sm' | 'md';
  className?: string;
}) {
  const d = size === 'sm' ? 18 : 22;
  return (
    <span
      aria-hidden
      className={cn('relative inline-flex shrink-0 items-center justify-center rounded-full font-mono font-medium', className)}
      style={{
        width: d,
        height: d,
        fontSize: size === 'sm' ? 10 : 11,
        background: dashed ? '#0E0F11' : color,
        color: dashed ? color : '#0E0F11',
        border: dashed ? `1.5px dashed ${color}` : '1.5px solid #0E0F11',
        boxShadow: '0 1px 3px rgb(0 0 0 / 0.5)',
      }}
    >
      {n}
    </span>
  );
}
