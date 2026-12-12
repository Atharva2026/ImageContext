import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';
import { useHotkeys } from '@/lib/keyboard';

type PaletteState = { open: boolean; setOpen: (v: boolean) => void };
const Ctx = createContext<PaletteState | null>(null);

export function PaletteProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  useHotkeys([{ combo: 'mod+k', allowInInputs: true, handler: (e) => (e.preventDefault(), setOpen((o) => !o)) }]);
  const value = useMemo(() => ({ open, setOpen }), [open]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function usePalette() {
  const v = useContext(Ctx);
  if (!v) throw new Error('usePalette must be used inside <PaletteProvider>');
  return v;
}
