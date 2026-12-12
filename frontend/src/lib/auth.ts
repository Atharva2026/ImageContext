/**
 * Sign-in. Two kinds, picked at startup:
 * - Supabase Auth, when VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY are set.
 * - Built-in accounts, when the backend says AUTH_MODE=local (GET /auth/config).
 * With neither (backend in dev mode, or the UI on mocks) no sign-in screen is shown.
 */
import { useSyncExternalStore } from 'react';
import { createClient, type SupabaseClient } from '@supabase/supabase-js';
import * as http from '@/services/http';

const url = import.meta.env.VITE_SUPABASE_URL as string | undefined;
const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined;
const hasApi = Boolean(import.meta.env.VITE_API_URL);
const supabase: SupabaseClient | null = url && anonKey ? createClient(url, anonKey) : null;

export type AuthKind = 'supabase' | 'local' | null;
export type AppSession = { user: { email: string | null } };
type AuthState = { ready: boolean; kind: AuthKind; signup: boolean; session: AppSession | null };

let state: AuthState = { ready: !supabase && !hasApi, kind: supabase ? 'supabase' : null, signup: true, session: null };
const listeners = new Set<() => void>();
const set = (next: Partial<AuthState>) => {
  state = { ...state, ...next };
  listeners.forEach((l) => l());
};

// ── Built-in accounts: the session token lives in localStorage, like supabase-js keeps its own. ──
const KEY = 'imagecontext.session';
const readLocal = (): http.LocalSession | null => {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? 'null');
  } catch {
    return null;
  }
};
const saveLocal = (s: http.LocalSession | null) => {
  if (s) localStorage.setItem(KEY, JSON.stringify(s));
  else localStorage.removeItem(KEY);
  set({ session: s ? { user: { email: s.user.email } } : null });
};

if (supabase) {
  // Every API call asks for the current access token; supabase-js refreshes it before it expires.
  http.setAuthTokenProvider(async () => (await supabase.auth.getSession()).data.session?.access_token ?? null);
  const toApp = (email?: string | null) => ({ user: { email: email ?? null } });
  supabase.auth.getSession().then(({ data }) => set({ ready: true, session: data.session ? toApp(data.session.user.email) : null }));
  supabase.auth.onAuthStateChange((_e, s) => set({ ready: true, session: s ? toApp(s.user.email) : null }));
} else if (hasApi) {
  http
    .getAuthConfig()
    .then((cfg) => {
      if (cfg.mode !== 'local') return set({ ready: true, kind: null });
      http.setAuthTokenProvider(async () => readLocal()?.token ?? null);
      http.setUnauthorizedHandler(() => readLocal() && saveLocal(null));
      const saved = readLocal();
      set({ ready: true, kind: 'local', signup: cfg.signup, session: saved ? { user: { email: saved.user.email } } : null });
    })
    // Backend unreachable: let the app load and show its own offline and error states.
    .catch(() => set({ ready: true, kind: null }));
}

export function useAuth(): AuthState {
  return useSyncExternalStore(
    (cb) => (listeners.add(cb), () => listeners.delete(cb)),
    () => state,
  );
}

const sb = () =>
  supabase ??
  (() => {
    throw new Error('Sign-in is not configured.');
  })();

export async function signInWithPassword(email: string, password: string) {
  if (state.kind === 'local') return saveLocal(await http.localSignIn(email, password));
  const { error } = await sb().auth.signInWithPassword({ email, password });
  if (error) throw error;
}

/** Returns true when the account must be confirmed by email before the first sign-in (Supabase only). */
export async function signUp(email: string, password: string): Promise<boolean> {
  if (state.kind === 'local') {
    saveLocal(await http.localSignUp(email, password));
    return false;
  }
  const { data, error } = await sb().auth.signUp({ email, password, options: { emailRedirectTo: window.location.origin } });
  if (error) throw error;
  return !data.session;
}

export async function sendMagicLink(email: string) {
  const { error } = await sb().auth.signInWithOtp({ email, options: { emailRedirectTo: window.location.origin } });
  if (error) throw error;
}

export async function signOut() {
  if (state.kind === 'local') return saveLocal(null);
  await sb().auth.signOut();
}

/** Built-in accounts only: ends the session on every device. */
export async function signOutEverywhere() {
  await http.localSignOutEverywhere();
  saveLocal(null);
}
