import type { StreamEvent } from '@/types';

export type StreamHandlers = {
  onEvent: (event: StreamEvent) => void;
  onError?: (error: Event) => void;
};

/**
 * Subscribe to the backend's SSE progress stream (`GET /api/v1/analyses/{id}/events`).
 * The server sends named events: `stage`, `element`, `done`, `error`.
 * Returns an unsubscribe function.
 */
export function openEventStream(url: string, handlers: StreamHandlers): () => void {
  const source = new EventSource(url, { withCredentials: true });
  const forward = (type: StreamEvent['type']) => (msg: MessageEvent<string>) => {
    const data = JSON.parse(msg.data);
    if (type === 'stage') handlers.onEvent({ type, stage: { name: data.stage, detail: data.detail, ms: data.ms ?? 0 } });
    else if (type === 'element') handlers.onEvent({ type, element: data });
    else if (type === 'done') {
      handlers.onEvent({ type, status: data.status });
      source.close();
    } else handlers.onEvent({ type: 'error', error: data.error });
  };
  (['stage', 'element', 'done', 'error'] as const).forEach((t) =>
    source.addEventListener(t, forward(t) as EventListener),
  );
  source.onerror = (e) => handlers.onError?.(e);
  return () => source.close();
}

/** Replay a list of events on timers — the stand-in for SSE while the backend is mocked. */
export function playTimedEvents(
  events: { at: number; event: StreamEvent }[],
  handlers: StreamHandlers,
): () => void {
  const timers = events.map(({ at, event }) => window.setTimeout(() => handlers.onEvent(event), at));
  return () => timers.forEach((t) => window.clearTimeout(t));
}
