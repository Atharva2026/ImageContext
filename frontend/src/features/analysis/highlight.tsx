import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';

export type HoverSource = 'list' | 'image' | 'chat' | null;

type HighlightState = {
  hoveredId: string | null;
  source: HoverSource;
  selectedId: string | null;
  setHover: (id: string | null, source?: HoverSource) => void;
  select: (id: string | null) => void;
};

const Ctx = createContext<HighlightState | null>(null);

/** Shared hover/selection state that keeps the image overlay, element list and chat citations in sync. */
export function HighlightProvider({ children }: { children: ReactNode }) {
  const [hover, setHoverState] = useState<{ id: string | null; source: HoverSource }>({ id: null, source: null });
  const [selectedId, setSelected] = useState<string | null>(null);
  const setHover = useCallback((id: string | null, source: HoverSource = null) => setHoverState({ id, source: id ? source : null }), []);
  const value = useMemo(
    () => ({ hoveredId: hover.id, source: hover.source, selectedId, setHover, select: setSelected }),
    [hover, selectedId, setHover],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useHighlight(): HighlightState {
  const v = useContext(Ctx);
  if (!v) throw new Error('useHighlight must be used inside <HighlightProvider>');
  return v;
}
