# ImageContext — frontend

The light-table UI for ImageContext AI (blueprint v2). Vite + React + TypeScript + Tailwind,
React Router, TanStack Query, Framer Motion, lucide-react. Runs entirely on mock data until
`VITE_API_URL` points at the FastAPI backend.

```bash
npm install
npm run dev        # http://localhost:5173
npm test           # boxToStyle / cropToFit unit tests
npm run typecheck
npm run build
```

## Where things are

```
src/
  index.css                 design tokens (CSS variables), light-table dot grid, scan line
  types/                    API types (Evidence, Element, Analysis, …) matching the backend
  services/api.ts           the only module that talks to the backend; mocked today
  mocks/                    analysis.travel-dashboard.ts, analysis.network-diagram.ts,
                            analysis.handwritten-notes.ts, analysis.extra.ts, projects.ts
  lib/
    boxToStyle.ts (+ test)  box_2d [ymin,xmin,ymax,xmax] 0–1000 → percentage CSS; cropToFit
    sse.ts                  EventSource wrapper for /analyses/{id}/events + timer replay for mocks
    keyboard.ts             useHotkeys (1–4 layers, ⌘/Ctrl K), ignores keys while typing
  components/               BoxOverlay, Pin, LayerToggle, PipelineLog, ColourStrip, ElementRow,
                            UnsureCard, ExportCard, CommandPalette, Chip, Menu, Thumb, States…
  features/
    analysis/               Results screen, Analysing state, hover-sync context, panel tabs
    editor/                 block renderer (JSON path → Markdown), block editor, line diff
    chat/ upload/ library/ projects/ settings/ search/
public/specimens/           SVG specimen images the mock boxes line up with
```

## Swapping in the real backend

Set `VITE_API_URL`. `streamAnalysis` already switches to `openEventStream` (SSE); the other
functions in `services/api.ts` keep their signatures and need their bodies replaced with
`fetch` calls to the endpoints in blueprint §12. Types should then be generated from the
OpenAPI spec (`openapi-typescript`) and replace `src/types`.

## Designed states

Settings → "Design states" links to each one: empty workspace (`/?demo=empty`), quota reached
(`/?demo=quota`), failure mid-pipeline (`/?demo=fail`, then pick a sample), partial
(`/analyses/an_013`), empty project (`/projects/p_thesis`), missing analysis, and an
offline switch.
