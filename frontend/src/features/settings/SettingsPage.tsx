import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Check, Copy, ExternalLink, KeyRound, LogOut, Plus } from 'lucide-react';
import { signOut, signOutEverywhere, useAuth } from '@/lib/auth';
import * as api from '@/services/api';
import { copyText } from '@/lib/download';
import { formatInt, formatUsd, relativeTime } from '@/lib/format';
import { isSimulatedOffline, setSimulatedOffline, useOnline } from '@/lib/online';
import { TopBar } from '@/components/AppShell';
import { SerifTitle } from '@/components/SerifTitle';
import { DotSkeleton } from '@/components/States';

export function SettingsPage() {
  return (
    <>
      <TopBar />
      <main id="main" className="mx-auto w-full max-w-[880px] flex-1 space-y-12 px-4 pb-16 pt-8 md:px-8 md:pt-12">
        <div>
          <p className="label-mono">Settings</p>
          <SerifTitle text="Usage and {access}." className="mt-2 text-[38px] md:text-[50px]" />
        </div>
        <AccountSection />
        <UsageSection />
        <TokensSection />
        {!api.USE_MOCKS && <NotionSection />}
        <StatesSection />
      </main>
    </>
  );
}

const MCP_API_URL = (import.meta.env.VITE_API_URL as string | undefined) ?? 'http://localhost:8000';

function AccountSection() {
  const { session, kind } = useAuth();
  const qc = useQueryClient();
  if (!kind || !session) return null;
  return (
    <section aria-labelledby="account-h" className="card flex flex-wrap items-center gap-4 p-5">
      <div className="min-w-0 flex-1">
        <h2 id="account-h" className="label-mono">Signed in as</h2>
        <p className="mt-1 truncate text-[15px] text-ink">{session?.user.email}</p>
      </div>
      {kind === 'local' && (
        <button type="button" className="btn-quiet" onClick={() => signOutEverywhere().then(() => qc.clear())}>
          Sign out everywhere
        </button>
      )}
      <button type="button" className="btn-ghost" onClick={() => signOut().then(() => qc.clear())}>
        <LogOut size={15} aria-hidden /> Sign out
      </button>
    </section>
  );
}

function UsageSection() {
  const { data } = useQuery({ queryKey: ['usage'], queryFn: api.getUsage });
  if (!data) return <DotSkeleton className="h-32" />;
  const share = data.analysesToday / data.dailyQuota;
  const full = share >= 1;
  return (
    <section aria-labelledby="usage-h" className="card p-5">
      <h2 id="usage-h" className="label-mono">Today</h2>
      <div className="mt-3 flex items-baseline gap-2">
        <span className={`font-serif text-[44px] leading-none ${full ? 'text-amber' : 'text-ink'}`}>{data.analysesToday}</span>
        <span className="font-mono text-[13px] text-muted">/ {data.dailyQuota} analyses</span>
      </div>
      <div className="mt-4 h-2 overflow-hidden rounded-full bg-line-1" role="meter" aria-valuemin={0} aria-valuemax={data.dailyQuota} aria-valuenow={data.analysesToday} aria-label="Analyses used today">
        <div className={`h-full rounded-full ${full ? 'bg-amber' : 'bg-lime'}`} style={{ width: `${Math.min(100, share * 100)}%` }} />
      </div>
      <dl className="mt-5 grid grid-cols-3 gap-4 font-mono text-[12px]">
        <div><dt className="text-muted">tokens</dt><dd className="mt-1 text-ink">{formatInt(data.tokensToday)}</dd></div>
        <div><dt className="text-muted">cost</dt><dd className="mt-1 text-ink">{formatUsd(data.costTodayUsd)}</dd></div>
        <div><dt className="text-muted">resets</dt><dd className="mt-1 text-ink">00:00 local</dd></div>
      </dl>
    </section>
  );
}

function TokensSection() {
  const qc = useQueryClient();
  const [label, setLabel] = useState('');
  const [secret, setSecret] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [confirming, setConfirming] = useState<string | null>(null);
  const { data: tokens } = useQuery({ queryKey: ['tokens'], queryFn: api.listTokens });
  const create = useMutation({
    mutationFn: api.createToken,
    onSuccess: ({ secret }) => (setSecret(secret), setLabel(''), qc.invalidateQueries({ queryKey: ['tokens'] })),
  });
  const revoke = useMutation({ mutationFn: api.revokeToken, onSuccess: () => (setConfirming(null), qc.invalidateQueries({ queryKey: ['tokens'] })) });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (label.trim()) create.mutate(label.trim());
  };
  const snippet = `{
  "mcpServers": {
    "imagecontext": {
      "command": "python",
      "args": ["/path/to/ImageContext/mcp_server/server.py"],
      "env": {
        "IMAGECONTEXT_API_URL": "${MCP_API_URL}",
        "IMAGECONTEXT_TOKEN": "${secret ?? 'ick_…'}"
      }
    }
  }
}`;

  return (
    <section aria-labelledby="tokens-h" className="space-y-4">
      <div>
        <h2 id="tokens-h" className="font-serif text-[28px] text-ink">API tokens for MCP</h2>
        <p className="mt-1 text-[13.5px] text-muted">Coding agents use a token to call search_contexts, get_context and analyze_image on your behalf.</p>
      </div>
      <form onSubmit={submit} className="flex flex-wrap gap-2">
        <label htmlFor="tok-label" className="sr-only">Token label</label>
        <input id="tok-label" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Label, e.g. Claude Code · desktop" className="min-h-[44px] flex-1 rounded-ctl border border-line-2 bg-panel px-3 text-[13.5px] text-ink placeholder:text-muted focus:border-lime focus:outline-none" />
        <button type="submit" className="btn-primary" disabled={!label.trim() || create.isPending}>
          <Plus size={15} aria-hidden /> Create token
        </button>
      </form>
      {secret && (
        <div role="status" className="rounded-card border border-lime/40 bg-lime/[0.04] p-4">
          <p className="text-[13px] text-ink">Copy this token now. It will not be shown again.</p>
          <div className="mt-2 flex items-center gap-2">
            <code className="flex-1 truncate rounded-ctl border border-line-2 bg-bg px-3 py-2.5 font-mono text-[12.5px] text-lime">{secret}</code>
            <button type="button" className="btn-ghost" onClick={async () => (await copyText(secret), setCopied(true), setTimeout(() => setCopied(false), 1400))}>
              {copied ? <Check size={15} className="text-lime" aria-hidden /> : <Copy size={15} aria-hidden />} {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
        </div>
      )}
      <ul className="divide-y divide-line-1 rounded-card border border-line-1">
        {(tokens ?? []).map((t) => (
          <li key={t.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
            <KeyRound size={16} className="text-muted" aria-hidden />
            <span className="min-w-0 flex-1">
              <span className="block text-[13.5px] text-ink">{t.label}</span>
              <span className="block font-mono text-[11px] text-muted">
                {t.prefix}•••• · created {relativeTime(t.createdAt)} · {t.lastUsedAt ? `used ${relativeTime(t.lastUsedAt)}` : 'never used'}
              </span>
            </span>
            {confirming === t.id ? (
              <span className="flex items-center gap-2">
                <span className="text-[12.5px] text-amber">Revoke {t.label}?</span>
                <button type="button" className="btn-ghost !min-h-[40px] !border-amber/50 !px-3 !text-amber" onClick={() => revoke.mutate(t.id)}>Revoke</button>
                <button type="button" className="btn-quiet !min-h-[40px] !px-3" onClick={() => setConfirming(null)}>Cancel</button>
              </span>
            ) : (
              <button type="button" className="btn-quiet !min-h-[40px] !px-3" onClick={() => setConfirming(t.id)} aria-label={`Revoke ${t.label}`}>Revoke</button>
            )}
          </li>
        ))}
        {tokens?.length === 0 && <li className="px-4 py-6 text-center text-[13px] text-muted">No tokens. Create one to connect a coding agent.</li>}
      </ul>
      <div>
        <p className="label-mono mb-2">Claude Code / Cursor config</p>
        <pre className="thin-scroll overflow-x-auto rounded-card border border-line-1 bg-panel p-4 font-mono text-[12px] leading-relaxed text-ink/90">{snippet}</pre>
      </div>
    </section>
  );
}

function NotionSection() {
  const qc = useQueryClient();
  const [token, setToken] = useState('');
  const [parent, setParent] = useState('');
  const [confirming, setConfirming] = useState(false);
  const { data } = useQuery({ queryKey: ['integrations'], queryFn: api.getIntegrations });
  const connect = useMutation({
    mutationFn: () => api.connectNotion(token, parent),
    onSuccess: (d) => (qc.setQueryData(['integrations'], d), setToken(''), setParent('')),
  });
  const disconnect = useMutation({
    mutationFn: api.disconnectNotion,
    onSuccess: () => (setConfirming(false), qc.setQueryData(['integrations'], { notion: null })),
  });
  const n = data?.notion;
  useEffect(() => {
    if (data && window.location.hash === '#notion') document.getElementById('notion')?.scrollIntoView();
  }, [data]);
  const field = 'min-h-[44px] w-full rounded-ctl border border-line-2 bg-panel px-3 text-[13.5px] text-ink placeholder:text-muted focus:border-lime focus:outline-none';
  return (
    <section id="notion" aria-labelledby="notion-h" className="scroll-mt-20 space-y-4">
      <div>
        <h2 id="notion-h" className="font-serif text-[28px] text-ink">Notion</h2>
        <p className="mt-1 text-[13.5px] text-muted">
          Send an analysis to Notion as a page, with the image, text, lists and tables. Obsidian needs no setup: use Export → Obsidian note.
        </p>
      </div>
      {n ? (
        <div className="card flex flex-wrap items-center gap-4 p-5">
          <div className="min-w-0 flex-1">
            <p className="label-mono">Connected{n.workspace ? ` · ${n.workspace}` : ''}</p>
            <p className="mt-1 text-[14px] text-ink">
              New pages go under{' '}
              {n.parentUrl ? (
                <a href={n.parentUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-lime hover:underline">
                  {n.parentTitle} <ExternalLink size={12} aria-hidden />
                </a>
              ) : (
                n.parentTitle
              )}
            </p>
            <p className="mt-0.5 font-mono text-[11px] text-muted">
              connected {relativeTime(n.connectedAt)} · {n.lastUsedAt ? `last sent ${relativeTime(n.lastUsedAt)}` : 'nothing sent yet'}
            </p>
          </div>
          {confirming ? (
            <span className="flex items-center gap-2">
              <span className="text-[12.5px] text-amber">Forget the token?</span>
              <button type="button" className="btn-ghost !min-h-[40px] !border-amber/50 !px-3 !text-amber" onClick={() => disconnect.mutate()}>Disconnect</button>
              <button type="button" className="btn-quiet !min-h-[40px] !px-3" onClick={() => setConfirming(false)}>Cancel</button>
            </span>
          ) : (
            <button type="button" className="btn-quiet" onClick={() => setConfirming(true)}>Disconnect</button>
          )}
        </div>
      ) : (
        <form
          onSubmit={(e) => (e.preventDefault(), connect.mutate())}
          className="card space-y-3 p-5"
        >
          <ol className="list-decimal space-y-1 pl-5 text-[13px] text-muted">
            <li>
              Create an internal integration at{' '}
              <a href="https://www.notion.so/my-integrations" target="_blank" rel="noreferrer" className="text-lime hover:underline">notion.so/my-integrations</a>{' '}
              and copy its secret.
            </li>
            <li>Open the page new analyses should go under, choose ··· → Connections, and add the integration.</li>
            <li>Paste both here. The secret is stored encrypted and never shown again.</li>
          </ol>
          <div className="grid gap-2 sm:grid-cols-2">
            <label className="block">
              <span className="sr-only">Integration secret</span>
              <input type="password" autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)} placeholder="Integration secret" className={field} />
            </label>
            <label className="block">
              <span className="sr-only">Parent page link</span>
              <input value={parent} onChange={(e) => setParent(e.target.value)} placeholder="Parent page link" className={field} />
            </label>
          </div>
          {connect.isError && <p role="alert" className="text-[13px] text-amber">{connect.error.message}</p>}
          <button type="submit" className="btn-primary" disabled={!token.trim() || !parent.trim() || connect.isPending}>
            {connect.isPending ? 'Checking with Notion…' : 'Connect Notion'}
          </button>
        </form>
      )}
    </section>
  );
}

function StatesSection() {
  const online = useOnline();
  const [sim, setSim] = useState(isSimulatedOffline());
  const links = [
    ['Empty workspace', '/?demo=empty'],
    ['Quota reached', '/?demo=quota'],
    ['Analysis that fails mid-pipeline', '/?demo=fail'],
    ['Analysis that ends partial', '/?demo=partial'],
    ['Partial result (existing)', '/analyses/an_013'],
    ['Failed result', '/analyses/an_014?demo=failed'],
    ['Empty project', '/projects/p_thesis'],
    ['Missing analysis', '/analyses/an_999'],
  ];
  return (
    <section aria-labelledby="states-h" className="space-y-3">
      <h2 id="states-h" className="font-serif text-[28px] text-ink">Design states</h2>
      <p className="text-[13.5px] text-muted">Links to each designed state while the backend is mocked. For the fail/partial demos, pick a sample on the workspace after opening the link.</p>
      <ul className="grid gap-1 sm:grid-cols-2">
        {links.map(([label, to]) => (
          <li key={to}>
            <Link to={to} className="flex min-h-[44px] items-center justify-between rounded-ctl border border-line-1 px-3 text-[13px] text-ink hover:border-line-3 hover:bg-hover">
              {label} <span className="font-mono text-[11px] text-muted">{to}</span>
            </Link>
          </li>
        ))}
      </ul>
      <label className="flex min-h-[44px] cursor-pointer items-center gap-3 text-[13.5px] text-ink">
        <input type="checkbox" role="switch" checked={sim} onChange={(e) => (setSimulatedOffline(e.target.checked), setSim(e.target.checked))} className="h-4 w-4 accent-[#D4FF3F]" />
        Simulate offline <span className="font-mono text-[11px] text-muted">({online ? 'online' : 'offline'})</span>
      </label>
    </section>
  );
}
