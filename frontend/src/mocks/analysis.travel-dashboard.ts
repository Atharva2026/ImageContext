import type { AnalysisRecord } from '@/types';
import { minutesAgo } from './helpers';

export const travelDashboard: AnalysisRecord = {
  id: 'an_014',
  specimenNo: 14,
  status: 'succeeded',
  mode: 'ui',
  routeConfidence: 0.94,
  title: 'A travel dashboard, {mid-booking}',
  summary:
    'A travel-booking dashboard with a dark sidebar, a pill search field and one upcoming trip card. The primary action is a blue “Book flight” button beside a 30-day price trend. One destination name is cut off and was re-read.',
  elements: [
    { id: 'el_1', kind: 'nav', label: 'Sidebar navigation', layer: 'components', box_2d: [0, 0, 1000, 150], confidence: 0.97, verified: true },
    { id: 'el_2', kind: 'input', label: 'Search destinations', layer: 'components', box_2d: [40, 181, 100, 563], confidence: 0.93, verified: true },
    { id: 'el_3', kind: 'heading', label: 'Good morning, Mira', layer: 'text', box_2d: [134, 181, 188, 440], confidence: 0.98, verified: true },
    { id: 'el_4', kind: 'card', label: 'Upcoming trip card', layer: 'components', box_2d: [250, 181, 640, 563], confidence: 0.91, verified: true },
    { id: 'el_5', kind: 'text', label: 'Bali, Indon…', layer: 'unsure', box_2d: [494, 196, 532, 328], confidence: 0.42, verified: false },
    { id: 'el_6', kind: 'button', label: 'Book flight', layer: 'components', box_2d: [570, 588, 635, 738], confidence: 0.96, verified: true },
    { id: 'el_7', kind: 'card', label: 'Price trend sparkline', layer: 'components', box_2d: [250, 588, 540, 975], confidence: 0.56, verified: false },
    { id: 'el_8', kind: 'table', label: 'Recent bookings', layer: 'components', box_2d: [770, 195, 940, 920], confidence: 0.9, verified: true },
  ],
  tables: [
    {
      id: 'el_8',
      caption: 'Recent bookings',
      hasHeader: false,
      confidence: 0.9,
      rows: [
        ['Lisbon → Porto', 'Train · Feb 02', '$64'],
        ['Hotel Avenida', '3 nights · Feb 02', '$412'],
        ['SFO → DPS', 'Flight · Mar 14', '$808'],
      ],
    },
  ],
  palette: [
    { hex: '#EDEAE3', share: 0.46 },
    { hex: '#FFFFFF', share: 0.21 },
    { hex: '#1E2A3A', share: 0.17 },
    { hex: '#2F5BEA', share: 0.07 },
    { hex: '#E8894A', share: 0.05 },
    { hex: '#2A9D8F', share: 0.04 },
  ],
  stages: [
    { name: 'Ingest', detail: 'png · 1.8 MB', ms: 42 },
    { name: 'Sanitise', detail: 'EXIF stripped · 1600×1000', ms: 61 },
    { name: 'Cache', detail: 'miss', ms: 8 },
    { name: 'Route', detail: 'ui · 0.94', ms: 412 },
    { name: 'Palette', detail: '6 colours · k-means', ms: 95 },
    { name: 'Extract', detail: '7 elements', ms: 3820 },
    { name: 'Validate', detail: 'ok · 0 repairs', ms: 22 },
    { name: 'Verify', detail: '1 region re-read', ms: 940 },
    { name: 'Render', detail: '7 blocks', ms: 31 },
    { name: 'Persist', detail: 'v1 · 9 chunks', ms: 118 },
  ],
  model: 'gemini-3.8-flash',
  promptVersion: 'ui/v4',
  tokens: 3412,
  costUsd: 0.0031,
  latencyMs: 5549,
  createdAt: minutesAgo(2),
  projectId: 'p_wayfare',
  image: {
    url: '/specimens/travel-dashboard.svg',
    filename: 'wayfare-dashboard.png',
    width: 1600,
    height: 1000,
    sha256: '9f2c4e1ab07d33e5c1f0a9b24d7e8c615a3b2f9e0d4c7a1b8e6f2d3c4b5a6978',
    exifStripped: true,
  },
  version: 3,
  edits: 1,
  schemaVersion: '2.1',
  tags: ['dashboard', 'travel', 'booking', 'sidebar layout'],
  uncertain: [
    {
      refId: 'el_5',
      firstReading: 'Bali, Indon…',
      reRead: 'Bali, Indonesia',
      note: 'Text is truncated by the card width; the re-read infers the full name.',
    },
  ],
  overrides: {
    tags: '- dashboard\n- travel\n- booking\n- sidebar layout\n- wayfare v2',
  },
  chat: [
    { id: 'm1', role: 'user', content: 'What is the main call to action on this screen?', citedIds: [] },
    {
      id: 'm2',
      role: 'assistant',
      content:
        'The primary action is the blue “Book flight” button [el_6], placed under the price trend card [el_7]. The trip card [el_4] has no button of its own, so the only way to act on the Bali trip is that button.',
      citedIds: ['el_6', 'el_7', 'el_4'],
    },
  ],
};
