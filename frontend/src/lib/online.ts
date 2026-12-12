import { useSyncExternalStore } from 'react';

let simulatedOffline = false;
const listeners = new Set<() => void>();
const notify = () => listeners.forEach((l) => l());

/** Demo switch so the offline state can be reviewed without pulling the network. */
export function setSimulatedOffline(v: boolean) {
  simulatedOffline = v;
  notify();
}

function subscribe(cb: () => void) {
  listeners.add(cb);
  window.addEventListener('online', cb);
  window.addEventListener('offline', cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener('online', cb);
    window.removeEventListener('offline', cb);
  };
}

export function useOnline(): boolean {
  return useSyncExternalStore(subscribe, () => navigator.onLine && !simulatedOffline);
}

export const isSimulatedOffline = () => simulatedOffline;
