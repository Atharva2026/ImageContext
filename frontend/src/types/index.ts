/** Types that mirror the FastAPI backend (blueprint §6, §11, §12). */

/** [ymin, xmin, ymax, xmax], normalised 0–1000. Y comes first. */
export type Box2D = [number, number, number, number];

export type Evidence = {
  id: string;
  box_2d: Box2D | null;
  confidence: number;
  verified: boolean;
};

export type Layer = 'components' | 'text' | 'unsure';

export type Element = Evidence & { kind: string; label: string; layer: Layer };

export type AnalysisStatus = 'queued' | 'running' | 'succeeded' | 'partial' | 'failed';

export type Mode = 'auto' | 'ui' | 'diagram' | 'document' | 'chart' | 'general';

export type PaletteEntry = { hex: string; share: number };

export type Stage = { name: string; detail: string; ms: number };

export type Analysis = {
  id: string;
  status: AnalysisStatus;
  mode: string;
  routeConfidence: number;
  summary: string;
  elements: Element[];
  palette: PaletteEntry[];
  stages: Stage[];
  model: string;
  promptVersion: string;
  tokens: number;
  costUsd: number;
  latencyMs: number;
};

/** Second-look result from the zoom-in verification pass (pipeline stage 8). */
export type UncertainReading = {
  refId: string;
  firstReading: string;
  reRead: string;
  note: string;
  resolution?: 'accepted' | 'kept' | 'unreadable';
};

export type ChatMessage = {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  citedIds: string[];
};

export type ApiError = { code: string; message: string; retryable: boolean };

/** Analysis plus the image, version and provenance fields the analyses endpoint returns with it. */
export type AnalysisRecord = Analysis & {
  title: string; // one word in {braces} is set in italic
  specimenNo: number;
  createdAt: string;
  projectId: string | null;
  image: {
    url: string;
    filename: string;
    width: number;
    height: number;
    sha256: string;
    exifStripped: boolean;
  };
  version: number;
  edits: number;
  schemaVersion: string;
  tags: string[];
  uncertain: UncertainReading[];
  /** User overrides for markdown blocks, keyed by JSON path. */
  overrides: Record<string, string>;
  chat: ChatMessage[];
  error?: ApiError;
  /** Server-rendered blocks (Jinja, blueprint §8). The mock layer renders them client-side instead. */
  blocks?: { path: string; title: string; generated: string; content: string; edited: boolean; regenerable?: boolean }[];
  imageId?: string;
  /** Set when the analysis is one page/file of a batch. */
  batch?: { id: string; label: string; index: number; total: number; prevId: string | null; nextId: string | null } | null;
};

export type RegionKind = 'text' | 'button' | 'input' | 'icon' | 'image' | 'chart' | 'diagram' | 'other';

/** The model's answer about a box the user drew. Nothing is saved until it is added as an element. */
export type RegionAnswer = {
  box_2d: Box2D;
  label: string;
  kind: RegionKind;
  text: string | null;
  unreadable: boolean;
  answer: string;
  confidence: number;
};

export type BatchItem = {
  id: string;
  index: number;
  status: AnalysisStatus;
  mode: string;
  title: string | null;
  errorCode: string | null;
  image: { url: string; width: number; height: number; filename: string };
};

export type Batch = {
  id: string;
  label: string;
  projectId: string | null;
  createdAt: string;
  total: number;
  done: number;
  counts: Partial<Record<AnalysisStatus, number>>;
  items: BatchItem[];
};

export type AnalysisSummary = Pick<
  AnalysisRecord,
  'id' | 'title' | 'mode' | 'status' | 'createdAt' | 'projectId' | 'image' | 'elements' | 'specimenNo'
>;

export type StreamEvent =
  | { type: 'stage'; stage: Stage }
  | { type: 'element'; element: Element }
  | { type: 'done'; status: AnalysisStatus }
  | { type: 'error'; error: ApiError };

export type Project = { id: string; name: string; description: string; createdAt: string; updatedAt: string };

export type Usage = {
  analysesToday: number;
  dailyQuota: number;
  tokensToday: number;
  costTodayUsd: number;
  resetsAt: string;
};

export type ApiToken = { id: string; label: string; prefix: string; createdAt: string; lastUsedAt: string | null };

export type SearchHit = {
  analysisId: string;
  elementId: string | null;
  label: string;
  kind: string;
  box: Box2D | null;
  /** Character range of the match inside `label`; null when only the element kind matched. */
  match: [number, number] | null;
  /** Present on server results, so a hit can draw its crop without loading the analysis. */
  image?: { url: string; width: number; height: number; filename: string };
  mode?: string;
};
