import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';

type Tone = 'default' | 'lime' | 'amber' | 'sky' | 'violet';

const tones: Record<Tone, string> = {
  default: 'border-line-2 text-muted',
  lime: 'border-lime/40 text-lime',
  amber: 'border-amber/45 text-amber',
  sky: 'border-sky/40 text-sky',
  violet: 'border-violet/40 text-violet',
};

export function Chip({
  children,
  tone = 'default',
  mono = false,
  className,
}: {
  children: ReactNode;
  tone?: Tone;
  mono?: boolean;
  className?: string;
}) {
  return (
    <span
      className={cn(
        'inline-flex h-6 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-chip border px-2.5 text-[12px]',
        mono && 'font-mono text-[11px]',
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

/** Selectable chip (mode picker, filters). Real button with aria-pressed, 44px tall hit area. */
export function ToggleChip({
  pressed,
  onClick,
  children,
  role,
}: {
  pressed: boolean;
  onClick: () => void;
  children: ReactNode;
  role?: 'radio';
}) {
  return (
    <button
      type="button"
      role={role}
      aria-pressed={role ? undefined : pressed}
      aria-checked={role ? pressed : undefined}
      onClick={onClick}
      className="group inline-flex min-h-[44px] shrink-0 items-center"
    >
      <span
        className={cn(
          'inline-flex h-8 items-center rounded-chip border px-3.5 text-[13px] transition-colors duration-150',
          pressed
            ? 'border-lime bg-lime text-bg'
            : 'border-line-2 text-ink group-hover:border-line-3 group-hover:bg-hover',
        )}
      >
        {children}
      </span>
    </button>
  );
}
