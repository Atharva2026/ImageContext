import type { AnalysisRecord, Element } from '@/types';
import { isLowConfidence, modeLabel } from '@/lib/layers';
import { formatConfidence, formatShare } from '@/lib/format';

/** One section of the rendered document, bound to a JSON path in the ContextDoc. */
export type Block = {
  path: string;
  title: string;
  /** What the renderer produces from the current JSON. */
  generated: string;
  /** What the user sees: their override if they edited it, else `generated`. */
  content: string;
  edited: boolean;
  /** False for blocks computed by code (palette) or written by the user (notes). */
  regenerable?: boolean;
};

export const plainTitle = (title: string) => title.replace(/[{}]/g, '');

const textItems = (els: Element[]) => els.filter((e) => e.layer !== 'components');

function structureFor(a: AnalysisRecord): string {
  const comps = a.elements.filter((e) => e.layer === 'components');
  if (a.mode === 'diagram') {
    const name = (id: string) => a.elements.find((e) => e.id === id)?.label ?? id;
    return [
      `- ${name('el_1')} → ${name('el_2')} (HTTPS :443)`,
      `- ${name('el_2')} → ${name('el_3')}`,
      `- ${name('el_2')} → ${name('el_4')}`,
      `- ${name('el_3')} → ${name('el_5')}`,
      `- ${name('el_4')} → ${name('el_5')}`,
    ].join('\n');
  }
  if (!comps.length) return '_No structural elements._';
  return comps.map((e) => `- ${e.kind}: ${e.label} (${e.id})`).join('\n');
}

function tableMarkdown(t: NonNullable<AnalysisRecord['tables']>[number], i: number): string {
  const cell = (c: string) => c.replace(/\|/g, '\\|');
  const head = t.hasHeader ? t.rows[0] : (t.rows[0] ?? []).map(() => '');
  const body = t.hasHeader ? t.rows.slice(1) : t.rows;
  return [
    `**${t.caption ?? `Table ${i + 1}`}** (${t.id})`,
    '',
    `| ${head.map(cell).join(' | ')} |`,
    `|${head.map(() => '---|').join('')}`,
    ...body.map((r) => `| ${r.map(cell).join(' | ')} |`),
  ].join('\n');
}

export function renderBlocks(a: AnalysisRecord): Block[] {
  if (a.blocks) return a.blocks; // rendered by the backend's templates
  const raw: Omit<Block, 'content' | 'edited'>[] = [
    { path: 'summary', title: 'Summary', generated: a.summary },
    {
      path: 'elements',
      title: 'Key elements',
      generated: [
        '| id | kind | label | confidence |',
        '|---|---|---|---|',
        ...a.elements.map((e) => `| ${e.id} | ${e.kind} | ${e.label} | ${formatConfidence(e.confidence)} |`),
      ].join('\n'),
    },
    {
      path: 'text',
      title: 'Extracted text',
      generated:
        textItems(a.elements)
          .map((e) => `- ${!e.verified && isLowConfidence(e) ? '⚠ ' : ''}“${e.label}” (${e.id})`)
          .join('\n') || '_No text found._',
    },
    ...(a.tables?.length ? [{ path: 'tables', title: 'Tables', generated: a.tables.map(tableMarkdown).join('\n\n') }] : []),
    { path: 'payload', title: 'Structure', generated: structureFor(a) },
    { path: 'palette', title: 'Colours', generated: a.palette.map((p) => `- ${p.hex} · ${formatShare(p.share)}`).join('\n') },
    {
      path: 'uncertain',
      title: 'Uncertain or unreadable',
      generated:
        a.uncertain.map((u) => `- ${u.refId}: first read “${u.firstReading}”, re-read “${u.reRead}”. ${u.note}`).join('\n') ||
        '_Nothing flagged._',
    },
    { path: 'tags', title: 'Tags', generated: a.tags.map((t) => `- ${t}`).join('\n') },
  ];
  return raw.map((b) => {
    const override = a.overrides[b.path];
    return { ...b, content: override ?? b.generated, edited: override !== undefined && override !== b.generated };
  });
}

export function renderMarkdown(a: AnalysisRecord): string {
  const head = [
    `# ${plainTitle(a.title)}`,
    '',
    `> ${a.overrides.summary ?? a.summary}`,
    '',
    `**Type:** ${modeLabel(a.mode)} · **Mode:** ${a.mode} · **Analysed:** ${new Date(a.createdAt).toISOString().slice(0, 10)} · **Model:** ${a.model}`,
  ];
  const body = renderBlocks(a)
    .filter((b) => b.path !== 'summary')
    .flatMap((b) => ['', `## ${b.title}`, '', b.content]);
  return [...head, ...body, ''].join('\n');
}

export function renderContextPack(a: AnalysisRecord): string {
  const els = a.elements
    .map((e) => `  <el id="${e.id}" kind="${e.kind}" conf="${formatConfidence(e.confidence)}"${e.verified ? ' verified' : ''} box="${e.box_2d?.join(',') ?? ''}">${e.label}</el>`)
    .join('\n');
  const unsure = a.uncertain.map((u) => `  <item ref="${u.refId}">${u.note}</item>`).join('\n');
  return [
    `<image_context id="${a.id}" type="${a.mode}" schema="${a.schemaVersion}">`,
    `<summary>${a.overrides.summary ?? a.summary}</summary>`,
    '<elements note="box = [ymin,xmin,ymax,xmax] normalised 0-1000">',
    els,
    '</elements>',
    `<palette>${a.palette.map((p) => `${p.hex}:${formatShare(p.share)}`).join(' ')}</palette>`,
    '<uncertain>',
    unsure,
    '</uncertain>',
    '</image_context>',
  ].join('\n');
}

export function renderDesignTokens(a: AnalysisRecord): string {
  const tree = a.elements
    .filter((e) => e.layer === 'components')
    .map((e) => ({ id: e.id, kind: e.kind, label: e.label, box_2d: e.box_2d }));
  return JSON.stringify(
    {
      source: a.id,
      color: Object.fromEntries(a.palette.map((p, i) => [`palette-${i + 1}`, { value: p.hex, share: p.share }])),
      typography: { heading: 'sans-serif, bold, ~44px (estimate)', body: 'sans-serif, regular, ~18px (estimate)' },
      spacing: { unit: '8px (estimate)' },
      components: tree,
    },
    null,
    2,
  );
}

export type DiffLine = { type: 'same' | 'add' | 'del'; text: string };

/** Line-level diff (LCS) between the user's text and a regenerated proposal. */
export function lineDiff(before: string, after: string): DiffLine[] {
  const a = before.split('\n');
  const b = after.split('\n');
  const dp = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const out: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      out.push({ type: 'same', text: a[i] });
      i++;
      j++;
    } else if (dp[i + 1][j] >= dp[i][j + 1]) out.push({ type: 'del', text: a[i++] });
    else out.push({ type: 'add', text: b[j++] });
  }
  while (i < a.length) out.push({ type: 'del', text: a[i++] });
  while (j < b.length) out.push({ type: 'add', text: b[j++] });
  return out;
}
