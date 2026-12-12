import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, Copy, Link2, Share2, X } from 'lucide-react';
import * as api from '@/services/api';
import { copyText } from '@/lib/download';
import { relativeTime } from '@/lib/format';

/** Make, copy and turn off read-only links to one analysis. */
export function SharePopover({ analysisId }: { analysisId: string }) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState<string | null>(null);
  const root = useRef<HTMLDivElement>(null);
  const qc = useQueryClient();
  const key = ['shares', analysisId];
  const links = useQuery({ queryKey: key, queryFn: () => api.listShares(analysisId), enabled: open });
  const create = useMutation({
    mutationFn: () => api.createShare(analysisId),
    onSuccess: async (link) => {
      await qc.invalidateQueries({ queryKey: key });
      copy(link.url, link.id);
    },
  });
  const revoke = useMutation({ mutationFn: api.revokeShare, onSuccess: () => qc.invalidateQueries({ queryKey: key }) });

  const copy = async (url: string, id: string) => {
    await copyText(url);
    setCopied(id);
    setTimeout(() => setCopied(null), 1500);
  };

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => !root.current?.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  return (
    <div ref={root} className="relative">
      <button type="button" className="btn-ghost max-sm:!px-3" aria-expanded={open} aria-haspopup="dialog" onClick={() => setOpen((v) => !v)}>
        <Share2 size={15} aria-hidden />
        <span className="max-lg:sr-only">Share</span>
      </button>
      {open && (
        <div role="dialog" aria-label="Share links" className="absolute right-0 top-[calc(100%+8px)] z-50 w-[340px] rounded-card border border-line-2 bg-raised p-4 shadow-specimen">
          <p className="text-[13.5px] text-ink">Anyone with a link can see this analysis, read-only: the image, boxes, tables and text. Not your chat, projects or costs.</p>
          <button type="button" className="btn-primary mt-3 w-full !min-h-[38px] !text-[13px]" onClick={() => create.mutate()} disabled={create.isPending}>
            <Link2 size={14} aria-hidden /> {create.isPending ? 'Making a link…' : 'Create link and copy it'}
          </button>
          {create.isError && (
            <p role="alert" className="mt-2 text-[12.5px] text-amber">
              {create.error.message}
            </p>
          )}
          {!!links.data?.length && (
            <ul className="mt-4 space-y-1.5 border-t border-line-1 pt-3">
              {links.data.map((l) => (
                <li key={l.id} className="flex items-center gap-2">
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-mono text-[11.5px] text-ink">…/s/{l.token.slice(0, 10)}…</span>
                    <span className="block font-mono text-[10.5px] text-muted">
                      made {relativeTime(l.createdAt)} · {l.views} {l.views === 1 ? 'view' : 'views'}
                    </span>
                  </span>
                  <button type="button" className="btn-quiet !min-h-[30px] !px-2" onClick={() => copy(l.url, l.id)} aria-label="Copy link">
                    {copied === l.id ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />}
                  </button>
                  <button type="button" className="btn-quiet !min-h-[30px] !px-2 hover:!text-amber" onClick={() => revoke.mutate(l.id)} aria-label="Turn off this link">
                    <X size={14} aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p className="sr-only" aria-live="polite">
            {copied ? 'Link copied' : ''}
          </p>
        </div>
      )}
    </div>
  );
}
