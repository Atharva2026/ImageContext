import type { Element, Mode } from '@/types';

export type LayerKey = 'components' | 'text' | 'colours' | 'unsure';

export const LAYERS: { key: LayerKey; label: string; hotkey: string; color: string }[] = [
  { key: 'components', label: 'Components', hotkey: '1', color: '#D4FF3F' },
  { key: 'text', label: 'Text', hotkey: '2', color: '#7DD3FC' },
  { key: 'colours', label: 'Colours', hotkey: '3', color: '#C084FC' },
  { key: 'unsure', label: 'Unsure', hotkey: '4', color: '#FFB020' },
];

export const LAYER_COLOR: Record<LayerKey, string> = Object.fromEntries(
  LAYERS.map((l) => [l.key, l.color]),
) as Record<LayerKey, string>;

export const LOW_CONFIDENCE = 0.6;
export const isLowConfidence = (el: Pick<Element, 'confidence'>) => el.confidence < LOW_CONFIDENCE;
export const elementColor = (el: Pick<Element, 'layer'>) => LAYER_COLOR[el.layer];

export const MODES: { id: Mode; label: string; short: string }[] = [
  { id: 'auto', label: 'Auto', short: 'Auto' },
  { id: 'ui', label: 'UI Screenshot', short: 'UI' },
  { id: 'diagram', label: 'Diagram / Study', short: 'Diagram' },
  { id: 'document', label: 'Document & Handwriting', short: 'Document' },
  { id: 'chart', label: 'Chart', short: 'Chart' },
  { id: 'general', label: 'General', short: 'General' },
];

export const modeLabel = (mode: string) => MODES.find((m) => m.id === mode)?.label ?? mode;
export const modeShort = (mode: string) => MODES.find((m) => m.id === mode)?.short ?? mode;
