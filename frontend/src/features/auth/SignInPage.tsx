import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Mail } from 'lucide-react';
import { sendMagicLink, signInWithPassword, signUp, useAuth } from '@/lib/auth';
import { Wordmark } from '@/components/Wordmark';
import { SerifTitle } from '@/components/SerifTitle';
import { DotSkeleton } from '@/components/States';
import { SampleResult } from '@/components/SampleResult';

/** Shows the sign-in screen until there is a session. Does nothing when sign-in isn't configured. */
export function AuthGate({ children }: { children: ReactNode }) {
  const { ready, kind, session } = useAuth();
  const qc = useQueryClient();
  // A different person signing in must never see the previous person's cached data.
  const who = useRef<string | null | undefined>(undefined);
  const email = session?.user.email ?? null;
  useEffect(() => {
    if (who.current !== undefined && who.current !== email) qc.clear();
    who.current = email;
  }, [email, qc]);
  // Share links open without an account.
  if (window.location.pathname.startsWith('/s/')) return <>{children}</>;
  if (!ready) return <DotSkeleton className="m-8 h-40" />;
  if (!kind) return <>{children}</>;
  return session ? <>{children}</> : <SignInPage />;
}

type Mode = 'signin' | 'signup';

const field =
  'min-h-[44px] w-full rounded-ctl border border-line-2 bg-panel px-3 text-[14px] text-ink placeholder:text-muted focus:border-lime focus:outline-none';

export function SignInPage() {
  const { kind, signup } = useAuth();
  const [mode, setMode] = useState<Mode>('signin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong.');
    } finally {
      setBusy(false);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      if (mode === 'signin') await signInWithPassword(email, password);
      else if (await signUp(email, password)) setNotice(`Check ${email} for a link to confirm your account.`);
    });
  };

  const magic = () =>
    run(async () => {
      if (!email) throw new Error('Enter your email first.');
      await sendMagicLink(email);
      setNotice(`We sent a sign-in link to ${email}.`);
    });

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="px-4 py-3 md:px-8">
        <Wordmark />
      </header>
      <main
        id="main"
        className="mx-auto grid w-full max-w-[1180px] flex-1 items-center gap-x-16 gap-y-12 px-4 pb-24 pt-6 md:px-8 lg:grid-cols-[380px_minmax(0,1fr)]"
      >
        <div className="mx-auto w-full max-w-[420px] lg:mx-0">
          <p className="label-mono">{mode === 'signin' ? 'Sign in' : 'Create account'}</p>
          <SerifTitle
            text={mode === 'signin' ? 'Back to the {table}.' : 'Pull up a {chair}.'}
            className="mt-2 text-[40px] md:text-[48px]"
          />
          <form onSubmit={submit} className="mt-8 space-y-3" aria-describedby={error ? 'auth-error' : undefined}>
            <label className="block">
              <span className="mb-1 block text-[13px] text-muted">Email</span>
              <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} className={field} />
            </label>
            <label className="block">
              <span className="mb-1 block text-[13px] text-muted">Password</span>
              <input
                type="password"
                required
                minLength={8}
                autoComplete={mode === 'signin' ? 'current-password' : 'new-password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={field}
              />
            </label>
            {error && (
              <p id="auth-error" role="alert" className="text-[13px] text-amber">
                {error}
              </p>
            )}
            {notice && (
              <p role="status" className="text-[13px] text-lime">
                {notice}
              </p>
            )}
            <button type="submit" disabled={busy} className="btn-primary w-full">
              {mode === 'signin' ? 'Sign in' : 'Create account'}
            </button>
          </form>
          {kind === 'supabase' && (
            <>
              <div className="my-5 flex items-center gap-3 font-mono text-[11px] text-muted">
                <span className="h-px flex-1 bg-line-1" /> or <span className="h-px flex-1 bg-line-1" />
              </div>
              <button type="button" disabled={busy} onClick={magic} className="btn-ghost w-full">
                <Mail size={15} aria-hidden /> Email me a sign-in link
              </button>
            </>
          )}
          {(signup || mode === 'signup') && (
          <p className="mt-6 text-center text-[13px] text-muted">
            {mode === 'signin' ? 'New here?' : 'Have an account?'}{' '}
            <button
              type="button"
              className="text-ink underline decoration-line-3 underline-offset-4 hover:decoration-lime"
              onClick={() => (setMode(mode === 'signin' ? 'signup' : 'signin'), setError(null), setNotice(null))}
            >
              {mode === 'signin' ? 'Create an account' : 'Sign in'}
            </button>
          </p>
          )}
          {!signup && mode === 'signin' && (
            <p className="mt-6 text-center text-[13px] text-muted">New accounts are turned off on this server.</p>
          )}
        </div>
        <section aria-labelledby="about-h" className="mx-auto w-full max-w-[600px] lg:mx-0">
          <h2 id="about-h" className="label-mono">What ImageContext does</h2>
          <p className="mt-3 max-w-[56ch] text-[15px] leading-relaxed text-ink/90">
            Drop in a screenshot, chart, diagram or page of handwritten notes. You get structured notes back: every finding is pinned
            to the spot in the image it came from, tables come out as CSV, and anything unclear is flagged instead of guessed.
          </p>
          <div className="mt-5">
            <SampleResult compact />
          </div>
        </section>
      </main>
    </div>
  );
}
