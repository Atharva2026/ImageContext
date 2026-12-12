import type { ReactNode } from 'react';
import { AlertTriangle, WifiOff } from 'lucide-react';
import { cn } from '@/lib/cn';

/** Dot-grid skeleton, used in place of grey bars. */
export function DotSkeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn('skeleton-dots rounded-ctl', className)} />;
}

export function Banner({
  tone = 'amber',
  icon,
  title,
  children,
  action,
}: {
  tone?: 'amber' | 'muted';
  icon?: ReactNode;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div
      role="status"
      className={cn(
        'flex flex-wrap items-center gap-x-3 gap-y-2 rounded-card border px-4 py-3 text-[13px]',
        tone === 'amber' ? 'border-amber/45 bg-amber/[0.06] text-ink' : 'border-line-2 bg-raised text-ink',
      )}
    >
      <span aria-hidden className={tone === 'amber' ? 'text-amber' : 'text-muted'}>
        {icon ?? <AlertTriangle size={16} />}
      </span>
      <span className="font-medium">{title}</span>
      {children && <span className="text-muted">{children}</span>}
      {action && <span className="ml-auto">{action}</span>}
    </div>
  );
}

export function OfflineBanner() {
  return (
    <div role="status" className="flex items-center justify-center gap-2 border-b border-amber/30 bg-amber/[0.07] px-4 py-2 text-[12.5px] text-ink">
      <WifiOff size={14} className="text-amber" aria-hidden />
      You are offline. Uploads, chat and regenerate are paused; analyses you already opened stay readable.
    </div>
  );
}

/** Empty state drawn as an empty light-table frame. */
export function EmptyFrame({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="lighttable flex flex-col items-center justify-center rounded-card border border-dashed border-line-2 px-6 py-14 text-center">
      <svg width="40" height="40" viewBox="0 0 40 40" aria-hidden className="mb-4 text-line-3">
        <path d="M2 12V2h10M28 2h10v10M38 28v10H28M12 38H2V28" fill="none" stroke="currentColor" strokeWidth="2" />
      </svg>
      <p className="font-serif text-[24px] leading-tight text-ink">{title}</p>
      {children && <p className="mt-2 max-w-sm text-[13px] text-muted">{children}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}
