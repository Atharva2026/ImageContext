/**
 * Sign-in through Supabase Auth. On only when VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY are set;
 * otherwise the app runs as the backend's dev user (or on mocks) and no sign-in screen is shown.
 */
import { useSyncExternalStore } from 'react';
import { createClient, type Session, type SupabaseClient } from '@supabase/supabase-js';
import { setAuthTokenProvider } from '@/services/http';

const url = import.meta.env.VITE_SUPABASE_URL as string | undefined;
const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined;

export const authEnabled = Boolean(url && anonKey);
const supabase: SupabaseClient | null = authEnabled ? createClient(url!, anonKey!) : null;

type AuthState = { ready: boolean; session: Session | null };
let state: AuthState = { ready: !authEnabled, session: null };
const listeners = new Set<() => void>();
const set = (next: AuthState) => {
  state = next;
  listeners.forEach((l) => l());
};

if (supabase) {
  // Every API call asks for the current access token; supabase-js refreshes it before it expires.
  setAuthTokenProvider(async () => (await supabase.auth.getSession()).data.session?.access_token ?? null);
  supabase.auth.getSession().then(({ data }) => set({ ready: true, session: data.session }));
  supabase.auth.onAuthStateChange((_event, session) => set({ ready: true, session }));
}

export function useAuth(): AuthState {
  return useSyncExternalStore(
    (cb) => (listeners.add(cb), () => listeners.delete(cb)),
    () => state,
  );
}

const need = () => supabase ?? (() => {
  throw new Error('Sign-in is not configured.');
})();

export async function signInWithPassword(email: string, password: string) {
  const { error } = await need().auth.signInWithPassword({ email, password });
  if (error) throw error;
}

/** Returns true when the project requires email confirmation before the first sign-in. */
export async function signUp(email: string, password: string): Promise<boolean> {
  const { data, error } = await need().auth.signUp({ email, password, options: { emailRedirectTo: window.location.origin } });
  if (error) throw error;
  return !data.session;
}

export async function sendMagicLink(email: string) {
  const { error } = await need().auth.signInWithOtp({ email, options: { emailRedirectTo: window.location.origin } });
  if (error) throw error;
}

export async function signOut() {
  await need().auth.signOut();
}
