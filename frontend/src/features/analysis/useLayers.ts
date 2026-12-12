import { useState } from 'react';
import type { LayerKey } from '@/lib/layers';
import { useHotkeys } from '@/lib/keyboard';

export type LayerState = Record<LayerKey, boolean>;

/** Layer visibility, toggled by buttons or the 1–4 keys (ignored while typing). */
export function useLayers() {
  const [layers, setLayers] = useState<LayerState>({ components: true, text: true, colours: true, unsure: true });
  const toggle = (key: LayerKey) => setLayers((l) => ({ ...l, [key]: !l[key] }));
  useHotkeys([
    { combo: '1', handler: () => toggle('components') },
    { combo: '2', handler: () => toggle('text') },
    { combo: '3', handler: () => toggle('colours') },
    { combo: '4', handler: () => toggle('unsure') },
  ]);
  return { layers, toggle };
}
