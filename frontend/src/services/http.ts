/**
 * Real backend (FastAPI, blueprint §12). Used by services/api.ts when VITE_API_URL is set.
 * Same function signatures as the mock layer, so no component knows which one it talks to.
 */
import type { AnalysisRecord, AnalysisSummary, ApiError, AdminOverview, ApiToken, Batch, Box2D, CompareResult, Integrations, StudySet, ShareLink, SharedAnalysis, RegionAnswer, RegionKind, ChatMessage, Element, Mode, Project, SearchHit, StreamEvent, Usage } from '@/types';
import type { StreamHandlers } from '@/lib/sse';

const API_URL = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? '';
const BASE = `${API_URL}/api/v1`;

/** Shared with the mock layer: every API error, mock or real, is one of these. */
export class ApiFailure extends Error {
  constructor(public error: ApiError) {
    super(error.message);
  }
}

/** Supabase (or any) auth plugs in here: return the current access token, or null in dev mode. */
let tokenProvider: () => Promise<string | null> = async () => null;
export function setAuthTokenProvider(fn: () => Promise<string | null>) {
  tokenProvider = fn;
}

let onUnauthorized: () => void = () => {};
/** Called on any 401, so an expired or revoked session sends the user back to the sign-in screen. */
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

async function headers(extra: Record<string, string> = {}): Promise<Record<string, string>> {
  const token = await tokenProvider();
  return { ...(token ? { Authorization: `Bearer ${token}` } : {}), ...extra };
}

async function fail(res: Response): Promise<never> {
  if (res.status === 401) onUnauthorized();
  let error: ApiError = { code: `HTTP_${res.status}`, message: `Request failed (${res.status}).`, retryable: res.status >= 500 };
  try {
    const body = await res.json();
    if (body?.error) error = body.error;
  } catch {
    /* not JSON */
  }
  throw new ApiFailure(error);
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      headers: await headers(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiFailure({ code: 'NETWORK', message: 'Could not reach the server.', retryable: true });
  }
  if (!res.ok) return fail(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

// ---------------------------------------------------------------------------
// Server-sent events over fetch (EventSource cannot send an Authorization header)
// ---------------------------------------------------------------------------
type RawEvent = { event: string; data: Record<string, unknown>; id?: number };

async function readSSE(res: Response, onEvent: (e: RawEvent) => void, signal: AbortSignal) {
  const reader = res.body!.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  while (!signal.aborted) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let cut: number;
    while ((cut = buf.indexOf('\n\n')) >= 0) {
      const chunk = buf.slice(0, cut);
      buf = buf.slice(cut + 2);
      let event = 'message';
      let id: number | undefined;
      const data: string[] = [];
      for (const line of chunk.split('\n')) {
        if (line.startsWith('event: ')) event = line.slice(7);
        else if (line.startsWith('data: ')) data.push(line.slice(6));
        else if (line.startsWith('id: ')) id = Number(line.slice(4));
      }
      if (data.length) onEvent({ event, data: JSON.parse(data.join('\n')), id });
    }
  }
}

async function postSSE(path: string, body: unknown, onEvent: (e: RawEvent) => void) {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: await headers({ 'Content-Type': 'application/json', Accept: 'text/event-stream' }),
    body: JSON.stringify(body),
  });
  if (!res.ok) return fail(res);
  await readSSE(res, onEvent, new AbortController().signal);
}

export function streamAnalysis(id: string, handlers: StreamHandlers): () => void {
  const ctrl = new AbortController();
  let finished = false;
  (async () => {
    // Reconnect with Last-Event-ID if the connection drops before "done".
    let lastId = 0;
    for (let attempt = 0; attempt < 5 && !finished && !ctrl.signal.aborted; attempt++) {
      try {
        const res = await fetch(`${BASE}/analyses/${id}/events`, {
          headers: await headers(lastId ? { 'Last-Event-ID': String(lastId) } : {}),
          signal: ctrl.signal,
        });
        if (!res.ok) return fail(res);
        await readSSE(
          res,
          ({ event, data, id: eventId }) => {
            if (eventId) lastId = eventId;
            const ev = toStreamEvent(event, data);
            if (!ev) return;
            if (ev.type === 'done') finished = true;
            handlers.onEvent(ev);
          },
          ctrl.signal,
        );
      } catch (e) {
        if (ctrl.signal.aborted) return;
        if (e instanceof ApiFailure) {
          handlers.onEvent({ type: 'error', error: e.error });
          return;
        }
        await new Promise((r) => setTimeout(r, 800 * (attempt + 1)));
      }
    }
  })();
  return () => ctrl.abort();
}

function toStreamEvent(event: string, data: Record<string, unknown>): StreamEvent | null {
  switch (event) {
    case 'stage':
      return { type: 'stage', stage: { name: String(data.name ?? data.stage), detail: String(data.detail ?? ''), ms: Number(data.ms ?? 0) } };
    case 'element':
      return { type: 'element', element: data as unknown as Element };
    case 'error':
      return { type: 'error', error: data as unknown as ApiError };
    case 'done':
      return { type: 'done', status: data.status as AnalysisRecord['status'] };
    default:
      return null;
  }
}

// ---------------------------------------------------------------------------
// Analyses
// ---------------------------------------------------------------------------
export async function listAnalyses(params: { projectId?: string; mode?: string } = {}): Promise<AnalysisSummary[]> {
  const q = new URLSearchParams({ limit: '100' });
  if (params.projectId) q.set('project_id', params.projectId);
  if (params.mode && params.mode !== 'all') q.set('mode', params.mode);
  return (await request<{ items: AnalysisSummary[] }>('GET', `/analyses?${q}`)).items;
}

export const getAnalysis = (id: string) => request<AnalysisRecord>('GET', `/analyses/${id}`);

const SAMPLE_FILES: Record<string, string> = {
  ui: 'travel-dashboard',
  diagram: 'network-diagram',
  document: 'handwritten-notes',
  chart: 'revenue-chart',
};

async function uploadImage(file: Blob, filename: string, projectId?: string | null): Promise<{ id: string }> {
  const form = new FormData();
  form.append('file', file, filename);
  if (projectId) form.append('project_id', projectId);
  const res = await fetch(`${BASE}/images`, { method: 'POST', headers: await headers(), body: form });
  if (!res.ok) return fail(res);
  return res.json();
}

export async function createAnalysis(input: {
  file?: File;
  sample?: string;
  url?: string;
  rerunOf?: string;
  mode: Mode;
  projectId?: string | null;
}): Promise<{ analysisId: string }> {
  let imageId: string;
  let projectId = input.projectId ?? null;
  if (input.rerunOf) {
    const prev = await getAnalysis(input.rerunOf);
    imageId = (prev as AnalysisRecord & { imageId: string }).imageId;
    projectId = input.projectId !== undefined ? input.projectId : prev.projectId;
  } else if (input.file) {
    imageId = (await uploadImage(input.file, input.file.name, projectId)).id;
  } else if (input.url) {
    imageId = (await request<{ id: string }>('POST', '/images/from-url', { url: input.url, project_id: projectId ?? undefined })).id;
  } else {
    const name = SAMPLE_FILES[input.sample ?? 'ui'] ?? SAMPLE_FILES.ui;
    const blob = await (await fetch(`/samples/${name}.png`)).blob();
    imageId = (await uploadImage(blob, `${name}.png`, projectId)).id;
  }
  const res = await request<{ analysis_id: string }>('POST', '/analyses', {
    image_id: imageId,
    mode: input.mode,
    project_id: projectId ?? undefined,
  });
  return { analysisId: res.analysis_id };
}

export async function createBatch(input: { files: File[]; mode: Mode; projectId?: string | null }): Promise<{ batchId: string }> {
  const form = new FormData();
  for (const f of input.files) form.append('files', f, f.name);
  form.append('mode', input.mode);
  if (input.projectId) form.append('project_id', input.projectId);
  const res = await fetch(`${BASE}/batches`, { method: 'POST', headers: await headers(), body: form });
  if (!res.ok) return fail(res);
  return { batchId: (await res.json()).batch_id };
}

export const getBatch = (id: string) => request<Batch>('GET', `/batches/${id}`);

export async function retryAnalysis(id: string): Promise<{ analysisId: string }> {
  const res = await request<{ analysis_id: string }>('POST', `/analyses/${id}/retry`);
  return { analysisId: res.analysis_id };
}

export async function resolveUncertain(id: string, refId: string, resolution: 'accepted' | 'kept' | 'unreadable') {
  await request('POST', `/analyses/${id}/uncertain/${refId}`, { resolution });
  return getAnalysis(id);
}

export const askRegion = (id: string, box: Box2D, question?: string) =>
  request<RegionAnswer>('POST', `/analyses/${id}/regions/ask`, { box_2d: box, question: question || null });

export async function addElement(id: string, el: { box_2d: Box2D; label: string; kind: RegionKind; text?: string | null; confidence?: number }) {
  await request('POST', `/analyses/${id}/elements`, el);
  return getAnalysis(id);
}

export const compareAnalyses = (before: string, after: string) =>
  request<CompareResult>('GET', `/compare?before=${encodeURIComponent(before)}&after=${encodeURIComponent(after)}`);

export const createShare = (id: string) => request<ShareLink>('POST', `/analyses/${id}/shares`);
export const listShares = (id: string) => request<ShareLink[]>('GET', `/analyses/${id}/shares`);
export const revokeShare = (shareId: string) => request<void>('DELETE', `/shares/${shareId}`);
export const getShared = (token: string) => request<SharedAnalysis>('GET', `/public/shares/${encodeURIComponent(token)}`);

export type AuthConfig = { mode: 'local' | 'supabase' | 'dev'; signup: boolean };
export type LocalSession = { token: string; user: { id: string; email: string } };
export const getAuthConfig = () => request<AuthConfig>('GET', '/auth/config');
export const localSignUp = (email: string, password: string) => request<LocalSession>('POST', '/auth/signup', { email, password });
export const localSignIn = (email: string, password: string) => request<LocalSession>('POST', '/auth/login', { email, password });
export const localSignOutEverywhere = () => request<void>('POST', '/auth/logout-all');

export const getAdminOverview = (days: number) => request<AdminOverview>('GET', `/admin/overview?days=${days}`);
export const getIntegrations = () => request<Integrations>('GET', '/integrations');
export const connectNotion = (token: string, parent: string) => request<Integrations>('PUT', '/integrations/notion', { token, parent });
export const disconnectNotion = () => request<void>('DELETE', '/integrations/notion');
export const sendToNotion = (id: string) => request<{ url: string; pageId: string; blocks: number; image: boolean }>('POST', `/analyses/${id}/notion`);

export const getStudySet = (projectId: string) => request<StudySet>('GET', `/projects/${projectId}/study`);
export const makeStudySet = (projectId: string) => request<StudySet>('POST', `/projects/${projectId}/study`);

export async function updateBlock(id: string, path: string, content: string) {
  await request('PATCH', `/analyses/${id}/blocks/${encodeURIComponent(path)}`, { content });
  return getAnalysis(id);
}

/** The backend applies a regenerated block at once unless the user edited it; then it returns a proposal. */
const lastRegen = new Map<string, { value: unknown; applied: boolean }>();

export async function regenerateBlock(id: string, path: string): Promise<string> {
  const res = await request<{ proposal: string; value: unknown; applied: boolean }>(
    'POST',
    `/analyses/${id}/blocks/${encodeURIComponent(path)}/regenerate`,
  );
  lastRegen.set(`${id}:${path}`, { value: res.value, applied: res.applied });
  return res.proposal;
}

export async function acceptRegenerated(id: string, path: string, _proposal: string) {
  const regen = lastRegen.get(`${id}:${path}`);
  if (regen && !regen.applied) {
    await request('POST', `/analyses/${id}/blocks/${encodeURIComponent(path)}/accept`, { value: regen.value });
  }
  lastRegen.delete(`${id}:${path}`);
  return getAnalysis(id);
}

export async function sendChat(id: string, text: string): Promise<ChatMessage[]> {
  const out: ChatMessage[] = [];
  let failure: ApiError | null = null;
  await postSSE(`/analyses/${id}/chat`, { message: text }, ({ event, data }) => {
    if (event === 'message') out.push(data as unknown as ChatMessage);
    if (event === 'done') out.push(data.message as ChatMessage);
    if (event === 'error') failure = data as unknown as ApiError;
  });
  if (failure) throw new ApiFailure(failure);
  return out;
}

export async function exportAnalysis(id: string, format: 'md' | 'json' | 'pack' | 'tokens' | 'csv' | 'obsidian') {
  const res = await fetch(`${BASE}/analyses/${id}/export?format=${format}`, { headers: await headers() });
  if (!res.ok) return fail(res);
  const filename = /filename="([^"]+)"/.exec(res.headers.get('content-disposition') ?? '')?.[1] ?? `context.${format}`;
  const mime = (res.headers.get('content-type') ?? 'text/plain').split(';')[0];
  return { filename, mime, content: format === 'obsidian' ? await res.blob() : await res.text() };
}

// ---------------------------------------------------------------------------
// Search, projects, usage, tokens
// ---------------------------------------------------------------------------
export async function search(q: string): Promise<SearchHit[]> {
  if (!q.trim()) return [];
  return request<SearchHit[]>('GET', `/search?${new URLSearchParams({ q, limit: '30' })}`);
}

export type ProjectWithCount = Project & { count: number; cover?: string };
export const listProjects = () => request<ProjectWithCount[]>('GET', '/projects');
export const getProject = (id: string) => request<Project>('GET', `/projects/${id}`);
export const createProject = (name: string) => request<Project>('POST', '/projects', { name });
export const getUsage = () => request<Usage>('GET', '/usage');
export const listTokens = () => request<ApiToken[]>('GET', '/tokens');
export const createToken = (label: string) => request<{ token: ApiToken; secret: string }>('POST', '/tokens', { label });
export const revokeToken = (id: string) => request<void>('DELETE', `/tokens/${id}`);
