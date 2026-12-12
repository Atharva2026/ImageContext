import type { ReactNode } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { Activity, FolderOpen, Library, LogOut, ScanLine, Search, Settings } from 'lucide-react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { signOut, useAuth } from '@/lib/auth';
import * as api from '@/services/api';
import { usePalette } from '@/features/search/palette';
import { modKeyLabel } from '@/lib/keyboard';
import { useOnline } from '@/lib/online';
import { cn } from '@/lib/cn';
import { Wordmark } from './Wordmark';
import { OfflineBanner } from './States';
import { CommandPalette } from './CommandPalette';

const NAV = [
  { to: '/', label: 'Workspace', icon: ScanLine, end: true },
  { to: '/library', label: 'Library', icon: Library },
  { to: '/projects', label: 'Projects', icon: FolderOpen },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function SearchPill({ className }: { className?: string }) {
  const { setOpen } = usePalette();
  return (
    <button
      type="button"
      onClick={() => setOpen(true)}
      aria-label="Search and commands"
      aria-keyshortcuts="Control+K Meta+K"
      className={cn(
        'inline-flex min-h-[44px] items-center gap-2 rounded-chip border border-line-2 pl-3 pr-1.5 text-[13px] text-muted transition-colors duration-150 hover:border-line-3 hover:text-ink',
        className,
      )}
    >
      <Search size={15} aria-hidden />
      <span className="hidden sm:inline">Search</span>
      <span className="kbd ml-2 hidden !h-6 !px-1.5 sm:inline-flex">{modKeyLabel} K</span>
    </button>
  );
}

export function NavLinks() {
  const usage = useQuery({ queryKey: ['usage'], queryFn: api.getUsage, staleTime: 60_000 });
  const items = usage.data?.isAdmin ? [...NAV, { to: '/admin', label: 'Admin', icon: Activity, end: false }] : NAV;
  return (
    <nav aria-label="Main" className="flex items-center gap-0.5">
      {items.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) =>
            cn(
              'inline-flex min-h-[44px] items-center gap-2 rounded-ctl px-3 text-[13px] transition-colors duration-150',
              isActive ? 'text-ink' : 'text-muted hover:text-ink',
            )
          }
        >
          {({ isActive }) => (
            <>
              <Icon size={16} aria-hidden className={isActive ? 'text-lime' : undefined} />
              <span className="max-md:sr-only">{label}</span>
            </>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

/** Signed-in email and a sign-out button. Hidden when the server has no sign-in (dev mode, mocks). */
function AccountButton() {
  const { kind, session } = useAuth();
  const qc = useQueryClient();
  if (!kind || !session) return null;
  return (
    <button
      type="button"
      onClick={() => signOut().then(() => qc.clear())}
      title={session.user.email ? `Signed in as ${session.user.email}` : undefined}
      className="inline-flex min-h-[44px] items-center gap-2 rounded-chip border border-line-2 px-3 text-[13px] text-muted transition-colors duration-150 hover:border-line-3 hover:text-ink"
    >
      <span className="max-w-[160px] truncate max-md:hidden">{session.user.email}</span>
      <LogOut size={15} aria-hidden />
      <span className="sr-only">Sign out</span>
    </button>
  );
}

/** Top bar used by every page. Pages can replace the middle with their own content. */
export function TopBar({ children }: { children?: ReactNode }) {
  return (
    <header className="sticky top-0 z-40 border-b border-line-1 bg-bg">
      <div className="flex min-h-[60px] flex-wrap items-center gap-x-4 gap-y-1 px-4 lg:px-6">
        <Wordmark />
        {children ?? (
          <>
            <span className="h-5 w-px bg-line-2 max-sm:hidden" aria-hidden />
            <NavLinks />
            <div className="flex-1" />
            <SearchPill />
            <AccountButton />
          </>
        )}
      </div>
    </header>
  );
}

export function AppShell() {
  const online = useOnline();
  return (
    <div className="flex min-h-full flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-[200] focus:rounded-ctl focus:bg-lime focus:px-3 focus:py-2 focus:text-bg">
        Skip to content
      </a>
      {!online && <OfflineBanner />}
      <Outlet />
      <CommandPalette />
    </div>
  );
}
