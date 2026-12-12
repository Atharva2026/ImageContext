/**
 * The one place the UI talks to the backend. With VITE_API_URL set, every call goes to FastAPI
 * (services/http.ts); without it, calls are served from in-memory mocks so the UI runs on its own.
 */
import type {
  AnalysisRecord,
  AnalysisSummary,
  ApiToken,
  AdminOverview,
  Batch,
  Integrations,
  StudySet,
  ShareLink,
  SharedAnalysis,
  CompareResult,
  Box2D,
  RegionAnswer,
  RegionKind,
  ChatMessage,
  Element,
  Mode,
  Project,
  SearchHit,
  StreamEvent,
  Usage,
} from '@/types';
import { apiTokens, projects as seedProjects, samples, seedAnalyses, usage as seedUsage } from '@/mocks';
import { playTimedEvents, type StreamHandlers } from '@/lib/sse';
import * as http from './http';
import { ApiFailure } from './http';
import { renderBlocks, renderContextPack, renderDesignTokens, renderMarkdown, plainTitle } from '@/features/editor/blocks';

const API_URL = import.meta.env.VITE_API_URL as string | undefined;
export const USE_MOCKS = !API_URL;

export { ApiFailure };

// ---------------------------------------------------------------------------
// In-memory mock state
// ---------------------------------------------------------------------------
const store = new Map<string, AnalysisRecord>(seedAnalyses.map((a) => [a.id, structuredClone(a)]));
const projects: Project[] = structuredClone(seedProjects);
const tokens: ApiToken[] = structuredClone(apiTokens);
const usage: Usage = structuredClone(seedUsage);
const pendingRuns = new Map<string, { template: AnalysisRecord; demo?: RunDemo }>();
let nextSpecimen = Math.max(...seedAnalyses.map((a) => a.specimenNo)) + 1;

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const fail = (code: string, message: string, retryable = false): never => {
  throw new ApiFailure({ code, message, retryable });
};
const getOr404 = (id: string) => store.get(id) ?? fail('NOT_FOUND', `No analysis with id ${id}.`);
const bump = (a: AnalysisRecord) => {
  a.version += 1;
  a.edits += 1;
};

const toSummary = (a: AnalysisRecord): AnalysisSummary => ({
  id: a.id,
  title: a.title,
  mode: a.mode,
  status: a.status,
  createdAt: a.createdAt,
  projectId: a.projectId,
  image: a.image,
  elements: a.elements,
  specimenNo: a.specimenNo,
});

function imageSize(url: string): Promise<{ width: number; height: number }> {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve({ width: img.naturalWidth || 1600, height: img.naturalHeight || 1000 });
    img.onerror = () => resolve({ width: 1600, height: 1000 });
    img.src = url;
  });
}

export type RunDemo = 'failed' | 'partial';

// ---------------------------------------------------------------------------
// Analyses
// ---------------------------------------------------------------------------
export async function listAnalyses(params: { projectId?: string; mode?: string } = {}): Promise<AnalysisSummary[]> {
  if (!USE_MOCKS) return http.listAnalyses(params);
  await wait(220);
  return [...store.values()]
    .filter((a) => (params.projectId ? a.projectId === params.projectId : true))
    .filter((a) => (params.mode && params.mode !== 'all' ? a.mode === params.mode : true))
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
    .map(toSummary);
}

export async function getAnalysis(id: string): Promise<AnalysisRecord> {
  if (!USE_MOCKS) return http.getAnalysis(id);
  await wait(200);
  return structuredClone(getOr404(id));
}

export async function createAnalysis(input: {
  file?: File;
  sample?: keyof typeof samples;
  url?: string;
  rerunOf?: string;
  mode: Mode;
  projectId?: string | null;
  demo?: RunDemo;
}): Promise<{ analysisId: string }> {
  if (!USE_MOCKS) return http.createAnalysis(input);
  if (input.url) return fail('NOT_AVAILABLE', 'Analysing a web page needs the backend (set VITE_API_URL).');
  await wait(350);
  if (usage.analysesToday >= usage.dailyQuota)
    fail('QUOTA_EXCEEDED', `You have used all ${usage.dailyQuota} analyses for today.`);

  const source = input.rerunOf ? getOr404(input.rerunOf) : undefined;
  const templateKey = input.sample ?? (input.mode in samples ? (input.mode as keyof typeof samples) : 'ui');
  const template = source ?? samples[templateKey];

  let image = template.image;
  let title = template.title;
  if (input.file) {
    const url = URL.createObjectURL(input.file);
    image = { ...template.image, url, filename: input.file.name, ...(await imageSize(url)), sha256: crypto.randomUUID().replace(/-/g, '') };
    title = 'A new {specimen}';
  }

  const id = `an_${String(nextSpecimen).padStart(3, '0')}`;
  const record: AnalysisRecord = {
    ...structuredClone(template),
    id,
    specimenNo: nextSpecimen++,
    title,
    image,
    status: 'running',
    mode: input.mode === 'auto' ? template.mode : input.mode,
    elements: [],
    stages: [],
    createdAt: new Date().toISOString(),
    projectId: input.projectId !== undefined ? input.projectId : template.projectId,
    version: 1,
    edits: 0,
    overrides: {},
    chat: [],
    error: undefined,
    uncertain: [],
  };
  store.set(id, record);
  pendingRuns.set(id, { template, demo: input.demo });
  usage.analysesToday += 1;
  return { analysisId: id };
}

/** Live progress for a running analysis. Real backend: SSE. Mock: timers. */
export function streamAnalysis(id: string, handlers: StreamHandlers): () => void {
  if (!USE_MOCKS) return http.streamAnalysis(id, handlers);

  const record = store.get(id);
  const run = pendingRuns.get(id);
  if (!record || !run || record.status !== 'running') {
    const t = window.setTimeout(() => handlers.onEvent({ type: 'done', status: record?.status ?? 'failed' }), 0);
    return () => clearTimeout(t);
  }
  const { template, demo } = run;
  const events: { at: number; event: StreamEvent }[] = [];
  let t = 300;
  for (const stage of template.stages) {
    if (demo === 'failed' && stage.name === 'Extract') {
      t += 1600;
      events.push({
        at: t,
        event: {
          type: 'error',
          error: { code: 'PROVIDER_TIMEOUT', message: 'The vision provider did not answer within 60 s, and the retry also timed out.', retryable: true },
        },
      });
      break;
    }
    t += Math.min(1100, Math.max(260, stage.ms * 0.3));
    const detail = stage.name === 'Route' && record.mode !== template.mode ? `${record.mode} · picked by you` : stage.detail;
    events.push({ at: t, event: { type: 'stage', stage: { ...stage, detail } } });
    if (stage.name === 'Extract') {
      for (const el of template.elements) {
        t += 240;
        events.push({ at: t, event: { type: 'element', element: el } });
      }
    }
  }
  if (demo !== 'failed') events.push({ at: t + 500, event: { type: 'done', status: demo === 'partial' ? 'partial' : 'succeeded' } });

  return playTimedEvents(events, {
    onEvent(event) {
      if (event.type === 'stage') record.stages.push(event.stage);
      if (event.type === 'element') record.elements.push(event.element);
      if (event.type === 'error') {
        record.status = 'failed';
        record.error = event.error;
        pendingRuns.delete(id);
        usage.analysesToday = Math.max(0, usage.analysesToday - 1); // failed runs are not charged
      }
      if (event.type === 'done') {
        Object.assign(record, {
          status: event.status,
          summary: template.summary,
          palette: template.palette,
          uncertain: structuredClone(template.uncertain),
          tags: template.tags,
          routeConfidence: template.routeConfidence,
          error:
            event.status === 'partial'
              ? { code: 'SECTION_INVALID', message: 'One section did not validate after a retry and was left out.', retryable: true }
              : undefined,
        });
        pendingRuns.delete(id);
      }
      handlers.onEvent(event);
    },
  });
}

// ---------------------------------------------------------------------------
// Batches (several images or PDF pages). The mock handles images only and finishes them at once.
// ---------------------------------------------------------------------------
const batches = new Map<string, { label: string; projectId: string | null; createdAt: string; ids: string[] }>();

export async function createBatch(input: { files: File[]; mode: Mode; projectId?: string | null }): Promise<{ batchId: string }> {
  if (!USE_MOCKS) return http.createBatch(input);
  if (usage.analysesToday + input.files.length > usage.dailyQuota)
    fail('QUOTA_EXCEEDED', `This batch has ${input.files.length} pages, but you have ${usage.dailyQuota - usage.analysesToday} of ${usage.dailyQuota} analyses left today.`);
  const ids: string[] = [];
  for (const file of input.files) {
    const { analysisId } = await createAnalysis({ file, mode: input.mode, projectId: input.projectId });
    const rec = store.get(analysisId)!;
    const { template } = pendingRuns.get(analysisId)!;
    Object.assign(rec, { ...structuredClone(template), id: rec.id, specimenNo: rec.specimenNo, image: rec.image, title: rec.title, createdAt: rec.createdAt, projectId: rec.projectId, status: 'succeeded', chat: [], overrides: {}, version: 1, edits: 0 });
    pendingRuns.delete(analysisId);
    ids.push(analysisId);
  }
  const batchId = `b_${crypto.randomUUID().slice(0, 8)}`;
  batches.set(batchId, { label: input.files.length === 1 ? input.files[0].name : `${input.files.length} files`, projectId: input.projectId ?? null, createdAt: new Date().toISOString(), ids });
  ids.forEach((id, index) => (store.get(id)!.batch = { id: batchId, label: batches.get(batchId)!.label, index, total: ids.length, prevId: ids[index - 1] ?? null, nextId: ids[index + 1] ?? null }));
  return { batchId };
}

export async function getBatch(id: string): Promise<Batch> {
  if (!USE_MOCKS) return http.getBatch(id);
  await wait(150);
  const b = batches.get(id) ?? fail('NOT_FOUND', 'Batch not found.');
  const items = b.ids.map((aid, index) => {
    const a = getOr404(aid);
    return { id: a.id, index, status: a.status, mode: a.mode, title: a.title, errorCode: a.error?.code ?? null, image: a.image };
  });
  const counts: Batch['counts'] = {};
  items.forEach((i) => (counts[i.status] = (counts[i.status] ?? 0) + 1));
  return { id, label: b.label, projectId: b.projectId, createdAt: b.createdAt, total: items.length, done: items.filter((i) => ['succeeded', 'partial', 'failed'].includes(i.status)).length, counts, items };
}

export async function retryAnalysis(id: string): Promise<{ analysisId: string }> {
  if (!USE_MOCKS) return http.retryAnalysis(id);
  const a = getOr404(id);
  return createAnalysis({ rerunOf: id, mode: a.mode as Mode, projectId: a.projectId });
}

export async function resolveUncertain(id: string, refId: string, resolution: 'accepted' | 'kept' | 'unreadable') {
  if (!USE_MOCKS) return http.resolveUncertain(id, refId, resolution);
  await wait(250);
  const a = getOr404(id);
  const u = a.uncertain.find((x) => x.refId === refId) ?? fail('NOT_FOUND', 'Unknown uncertain item.');
  const el = a.elements.find((e) => e.id === refId) as Element;
  u.resolution = resolution;
  if (resolution === 'accepted') Object.assign(el, { label: u.reRead, confidence: 0.9, verified: true, layer: 'text' });
  if (resolution === 'kept') Object.assign(el, { label: u.firstReading, verified: true, layer: 'text' });
  if (resolution === 'unreadable') Object.assign(el, { label: '[unreadable]', confidence: 0, verified: true });
  bump(a);
  return structuredClone(a);
}

// ---------------------------------------------------------------------------
// Ask about a region. The mock answers from the recorded element that best overlaps the box.
// ---------------------------------------------------------------------------
const iou = (a: Box2D, b: Box2D) => {
  const h = Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0]));
  const w = Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
  const inter = h * w;
  const union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter;
  return union > 0 ? inter / union : 0;
};

export async function askRegion(id: string, box: Box2D, question?: string): Promise<RegionAnswer> {
  if (!USE_MOCKS) return http.askRegion(id, box, question);
  await wait(700);
  const a = getOr404(id);
  const best = a.elements.filter((e) => e.box_2d).map((e) => ({ e, s: iou(e.box_2d!, box) })).sort((x, y) => y.s - x.s)[0];
  if (!best || best.s < 0.15)
    return { box_2d: box, label: 'Unidentified region', kind: 'other', text: null, unreadable: false, answer: '(demo data) Nothing recorded sits in this region. With the backend and a vision model, the crop is read for real.', confidence: 0 };
  const kind: RegionKind = best.e.kind === 'button' ? 'button' : best.e.layer === 'text' ? 'text' : 'other';
  return { box_2d: box, label: best.e.label, kind, text: kind === 'other' ? null : best.e.label, unreadable: false, answer: `(demo data) This region holds “${best.e.label}” [${best.e.id}].`, confidence: best.e.confidence };
}

export async function addElement(id: string, el: { box_2d: Box2D; label: string; kind: RegionKind; text?: string | null; confidence?: number }) {
  if (!USE_MOCKS) return http.addElement(id, el);
  await wait(200);
  const a = getOr404(id);
  const n = Math.max(0, ...a.elements.map((e) => Number(e.id.replace('el_', '')) || 0)) + 1;
  a.elements.push({ id: `el_${n}`, box_2d: el.box_2d, confidence: el.confidence ?? 0.9, verified: true, kind: el.kind, label: el.text || el.label, layer: el.kind === 'text' ? 'text' : 'components' });
  bump(a);
  return structuredClone(a);
}

export async function compareAnalyses(before: string, after: string): Promise<CompareResult> {
  if (!USE_MOCKS) return http.compareAnalyses(before, after);
  return fail('NOT_AVAILABLE', 'Comparing two versions needs the backend (set VITE_API_URL).');
}

// ---------------------------------------------------------------------------
// Share links. The mock keeps them in memory, so they only open in this tab.
// ---------------------------------------------------------------------------
const shareLinks = new Map<string, ShareLink & { analysisId: string }>();

export async function createShare(id: string): Promise<ShareLink> {
  if (!USE_MOCKS) return http.createShare(id);
  getOr404(id);
  const token = crypto.randomUUID().replace(/-/g, '');
  const link = { id: `sh_${token.slice(0, 8)}`, token, url: `${location.origin}/s/${token}`, createdAt: new Date().toISOString(), views: 0, lastViewedAt: null, analysisId: id };
  shareLinks.set(token, link);
  return link;
}

export async function listShares(id: string): Promise<ShareLink[]> {
  if (!USE_MOCKS) return http.listShares(id);
  return [...shareLinks.values()].filter((s) => s.analysisId === id).reverse();
}

export async function revokeShare(shareId: string): Promise<void> {
  if (!USE_MOCKS) return http.revokeShare(shareId);
  for (const [t, s] of shareLinks) if (s.id === shareId) shareLinks.delete(t);
}

export async function getShared(token: string): Promise<SharedAnalysis> {
  if (!USE_MOCKS) return http.getShared(token);
  const link = shareLinks.get(token) ?? fail('NOT_FOUND', 'This link does not exist or was turned off.');
  const a = getOr404(link.analysisId);
  link.views += 1;
  return {
    title: a.title, imageType: null, summary: a.overrides.summary ?? a.summary, mode: a.mode, elements: a.elements, palette: a.palette,
    tables: a.tables ?? [], tags: a.tags, version: a.version, image: a.image,
    blocks: renderBlocks(a).map((b) => ({ path: b.path, title: b.title, content: b.content })),
    sharedAt: link.createdAt, analysedAt: a.createdAt,
  };
}

export async function getStudySet(projectId: string): Promise<StudySet> {
  if (!USE_MOCKS) return http.getStudySet(projectId);
  return fail('NOT_FOUND', 'Study sets need the backend (set VITE_API_URL).');
}

export async function makeStudySet(projectId: string): Promise<StudySet> {
  if (!USE_MOCKS) return http.makeStudySet(projectId);
  return fail('NOT_AVAILABLE', 'Study sets need the backend (set VITE_API_URL).');
}

export async function updateBlock(id: string, path: string, content: string) {
  if (!USE_MOCKS) return http.updateBlock(id, path, content);
  await wait(200);
  const a = getOr404(id);
  const block = renderBlocks(a).find((b) => b.path === path);
  if (block && content === block.generated) delete a.overrides[path];
  else a.overrides[path] = content;
  bump(a);
  return structuredClone(a);
}

const REGENERATED: Record<string, string> = {
  summary:
    'A light travel-booking dashboard. A navy sidebar sits left of a search bar and a greeting; below them, a trip card for Bali and a price-trend card. “Book flight” is the only primary button. One destination name is truncated.',
};

/** Ask the model to redo one section. Returns a proposal; nothing is saved yet. */
export async function regenerateBlock(id: string, path: string): Promise<string> {
  if (!USE_MOCKS) return http.regenerateBlock(id, path);
  await wait(1100);
  const a = getOr404(id);
  if (path === 'summary') return a.id === 'an_014' ? REGENERATED.summary : `${a.summary} (Regenerated.)`;
  return renderBlocks(a).find((b) => b.path === path)?.generated ?? '';
}

export async function acceptRegenerated(id: string, path: string, proposal: string) {
  if (!USE_MOCKS) return http.acceptRegenerated(id, path, proposal);
  await wait(150);
  const a = getOr404(id);
  if (path === 'summary') a.summary = proposal;
  delete a.overrides[path];
  a.version += 1;
  return structuredClone(a);
}

export async function sendChat(id: string, text: string): Promise<ChatMessage[]> {
  if (!USE_MOCKS) return http.sendChat(id, text);
  await wait(900);
  const a = getOr404(id);
  const words = text.toLowerCase().split(/\W+/).filter((w) => w.length > 2);
  const hits = a.elements.filter((e) => words.some((w) => `${e.label} ${e.kind}`.toLowerCase().includes(w)));
  const cited = (hits.length ? hits : a.elements.filter((e) => e.verified)).slice(0, 2);
  const answer = cited.length
    ? `From the image: ${cited.map((e) => `the ${e.kind} “${e.label}” [${e.id}]`).join(' and ')}. ${
        cited.some((e) => !e.verified) ? 'One of these is low-confidence, so check it on the image.' : 'Both were verified.'
      }`
    : 'I could not find anything in this image that answers that.';
  const msgs: ChatMessage[] = [
    { id: crypto.randomUUID(), role: 'user', content: text, citedIds: [] },
    { id: crypto.randomUUID(), role: 'assistant', content: answer, citedIds: cited.map((e) => e.id) },
  ];
  a.chat.push(...msgs);
  return msgs;
}

export type ExportFormat = 'md' | 'json' | 'pack' | 'tokens' | 'csv' | 'obsidian';

export async function exportAnalysis(id: string, format: ExportFormat) {
  if (!USE_MOCKS) return http.exportAnalysis(id, format);
  const a = getOr404(id);
  const base = plainTitle(a.image.filename).replace(/\.\w+$/, '');
  switch (format) {
    case 'md':
      return { filename: `${base}.context.md`, mime: 'text/markdown', content: renderMarkdown(a) };
    case 'json': {
      const { overrides: _o, chat: _c, ...doc } = a;
      return { filename: `${base}.context.json`, mime: 'application/json', content: JSON.stringify(doc, null, 2) };
    }
    case 'pack':
      return { filename: `${base}.context-pack.txt`, mime: 'text/plain', content: renderContextPack(a) };
    case 'tokens':
      return { filename: `${base}.design-tokens.json`, mime: 'application/json', content: renderDesignTokens(a) };
    default:
      return fail('NOT_AVAILABLE', 'This export needs the backend (set VITE_API_URL).');
  }
}

export async function getAdminOverview(days: number): Promise<AdminOverview> {
  if (!USE_MOCKS) return http.getAdminOverview(days);
  return fail('NOT_FOUND', 'The admin view needs the backend.');
}

export async function getIntegrations(): Promise<Integrations> {
  if (!USE_MOCKS) return http.getIntegrations();
  return { notion: null };
}

export async function connectNotion(token: string, parent: string): Promise<Integrations> {
  if (!USE_MOCKS) return http.connectNotion(token, parent);
  return fail('NOT_AVAILABLE', 'Connecting Notion needs the backend (set VITE_API_URL).');
}

export async function disconnectNotion(): Promise<void> {
  if (!USE_MOCKS) return http.disconnectNotion();
}

export async function sendToNotion(id: string) {
  if (!USE_MOCKS) return http.sendToNotion(id);
  return fail('NOT_AVAILABLE', 'Sending to Notion needs the backend (set VITE_API_URL).');
}

// ---------------------------------------------------------------------------
// Search
// ---------------------------------------------------------------------------
export function searchSync(q: string): SearchHit[] {
  const needle = q.trim().toLowerCase();
  if (!needle) return [];
  const hits: SearchHit[] = [];
  for (const a of store.values()) {
    if (a.status === 'running' || a.status === 'failed') continue;
    for (const e of a.elements) {
      const i = e.label.toLowerCase().indexOf(needle);
      const kindHit = e.kind.toLowerCase().includes(needle);
      if (i >= 0 || kindHit)
        hits.push({ analysisId: a.id, elementId: e.id, label: e.label, kind: e.kind, box: e.box_2d, match: i >= 0 ? [i, i + needle.length] : null });
    }
  }
  return hits;
}

export async function search(q: string): Promise<SearchHit[]> {
  if (!USE_MOCKS) return http.search(q);
  await wait(120);
  return searchSync(q);
}

/** Lookup used by search UI to draw thumbnails without another round trip. */
export const peekAnalysis = (id: string) => store.get(id);

// ---------------------------------------------------------------------------
// Projects, usage, tokens
// ---------------------------------------------------------------------------
export type ProjectWithCount = Project & { count: number; cover?: string };

export async function listProjects(): Promise<ProjectWithCount[]> {
  if (!USE_MOCKS) return http.listProjects();
  await wait(180);
  return projects.map((p) => {
    const items = [...store.values()].filter((a) => a.projectId === p.id);
    return { ...p, count: items.length, cover: items[0]?.image.url };
  });
}

export async function getProject(id: string): Promise<Project> {
  if (!USE_MOCKS) return http.getProject(id);
  await wait(150);
  return structuredClone(projects.find((p) => p.id === id) ?? fail('NOT_FOUND', 'No such project.'));
}

export async function createProject(name: string): Promise<Project> {
  if (!USE_MOCKS) return http.createProject(name);
  await wait(200);
  const now = new Date().toISOString();
  const p = { id: `p_${crypto.randomUUID().slice(0, 6)}`, name, description: '', createdAt: now, updatedAt: now };
  projects.unshift(p);
  return p;
}

export async function getUsage(): Promise<Usage> {
  if (!USE_MOCKS) return http.getUsage();
  await wait(150);
  return { ...usage };
}

/** Demo helper: pretend today's quota is used up. */
export function exhaustQuota() {
  if (!USE_MOCKS) return; // real quotas are enforced by the server
  usage.analysesToday = usage.dailyQuota;
}

export async function listTokens(): Promise<ApiToken[]> {
  if (!USE_MOCKS) return http.listTokens();
  await wait(150);
  return structuredClone(tokens);
}

export async function createToken(label: string): Promise<{ token: ApiToken; secret: string }> {
  if (!USE_MOCKS) return http.createToken(label);
  await wait(300);
  const secret = `ick_${crypto.randomUUID().replace(/-/g, '')}`;
  const token = { id: `tok_${tokens.length + 1}`, label, prefix: secret.slice(0, 10), createdAt: new Date().toISOString(), lastUsedAt: null };
  tokens.unshift(token);
  return { token, secret };
}

export async function revokeToken(id: string) {
  if (!USE_MOCKS) return http.revokeToken(id);
  await wait(200);
  const i = tokens.findIndex((t) => t.id === id);
  if (i >= 0) tokens.splice(i, 1);
}
