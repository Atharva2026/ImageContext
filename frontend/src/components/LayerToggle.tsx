import { cn } from '@/lib/cn';

export function LayerToggle({
  label,
  color,
  hotkey,
  pressed,
  count,
  onToggle,
}: {
  label: string;
  color: string;
  hotkey: string;
  pressed: boolean;
  count?: number;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      aria-keyshortcuts={hotkey}
      onClick={onToggle}
      className={cn(
        'inline-flex min-h-[44px] shrink-0 items-center gap-2 rounded-ctl border px-3 text-[13px] transition-colors duration-150',
        pressed ? 'border-line-3 bg-raised text-ink' : 'border-line-1 text-muted hover:text-ink',
      )}
    >
      <span
        aria-hidden
        className="h-2.5 w-2.5 rounded-full transition-all duration-150"
        style={pressed ? { background: color } : { boxShadow: `inset 0 0 0 1.5px ${color}` }}
      />
      {label}
      {count !== undefined && <span className="font-mono text-[11px] text-muted">{count}</span>}
      <span className="kbd ml-0.5">{hotkey}</span>
    </button>
  );
}
