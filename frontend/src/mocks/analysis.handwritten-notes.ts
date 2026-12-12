import type { AnalysisRecord } from '@/types';
import { minutesAgo } from './helpers';

export const handwrittenNotes: AnalysisRecord = {
  id: 'an_012',
  specimenNo: 12,
  status: 'succeeded',
  mode: 'document',
  routeConfidence: 0.89,
  title: 'Notes on the {handshake}',
  summary:
    'Lecture notes on the TCP three-way handshake: a client–server sequence sketch with SYN, SYN-ACK and ACK arrows, the sequence-number rule, and a smudged note about round-trip time.',
  elements: [
    { id: 'el_1', kind: 'heading', label: 'TCP 3-way handshake', layer: 'text', box_2d: [54, 120, 104, 660], confidence: 0.96, verified: true },
    { id: 'el_2', kind: 'diagram', label: 'Client–server sequence sketch', layer: 'components', box_2d: [192, 180, 615, 780], confidence: 0.9, verified: true },
    { id: 'el_3', kind: 'label', label: 'SYN →', layer: 'text', box_2d: [277, 375, 318, 510], confidence: 0.93, verified: true },
    { id: 'el_4', kind: 'label', label: '← SYN-ACK', layer: 'text', box_2d: [381, 395, 431, 600], confidence: 0.91, verified: true },
    { id: 'el_5', kind: 'label', label: 'ACK →', layer: 'text', box_2d: [500, 395, 542, 515], confidence: 0.92, verified: true },
    { id: 'el_6', kind: 'equation', label: 'seq = x+1, ack = y+1', layer: 'text', box_2d: [669, 120, 704, 500], confidence: 0.86, verified: true },
    { id: 'el_7', kind: 'body', label: 'RTT ≈ 1.5?', layer: 'unsure', box_2d: [854, 110, 915, 490], confidence: 0.37, verified: false },
  ],
  palette: [
    { hex: '#FBF7EC', share: 0.78 },
    { hex: '#CFDCEB', share: 0.08 },
    { hex: '#1F2A6B', share: 0.09 },
    { hex: '#E7A9A9', share: 0.03 },
    { hex: '#C9B88F', share: 0.02 },
  ],
  stages: [
    { name: 'Ingest', detail: 'jpeg · 3.1 MB', ms: 63 },
    { name: 'Sanitise', detail: 'rotated 90° · EXIF stripped', ms: 92 },
    { name: 'Cache', detail: 'miss', ms: 9 },
    { name: 'Route', detail: 'document · 0.89', ms: 401 },
    { name: 'Palette', detail: '5 colours · k-means', ms: 81 },
    { name: 'Extract', detail: '7 blocks · reading order', ms: 4120 },
    { name: 'Validate', detail: 'ok · 0 repairs', ms: 21 },
    { name: 'Verify', detail: '2 regions re-read', ms: 1530 },
    { name: 'Render', detail: '7 blocks', ms: 30 },
    { name: 'Persist', detail: 'v1 · 8 chunks', ms: 97 },
  ],
  model: 'gemini-3.8-flash',
  promptVersion: 'document/v4',
  tokens: 2876,
  costUsd: 0.0026,
  latencyMs: 6444,
  createdAt: minutesAgo(60 * 50),
  projectId: 'p_cn',
  image: {
    url: '/specimens/handwritten-notes.svg',
    filename: 'cn-lecture-09.jpg',
    width: 1000,
    height: 1300,
    sha256: 'c7d1e0f9a8b2c3d4e5f60718293a4b5c6d7e8f9012a3b4c5d6e7f8091a2b3c4d',
    exifStripped: true,
  },
  version: 2,
  edits: 1,
  schemaVersion: '2.1',
  tags: ['TCP', 'networking', 'lecture notes', 'handwriting'],
  uncertain: [
    { refId: 'el_7', firstReading: 'RTT ≈ 1.5?', reRead: 'RTT ≈ 1.5', note: 'Coffee stain over the line; the question mark may be a smudge.' },
  ],
  overrides: {
    summary:
      'My notes on the TCP three-way handshake (SYN → SYN-ACK → ACK) with the sequence-number rule. Revise RTT before the quiz.',
  },
  chat: [],
};
