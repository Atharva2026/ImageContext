import { useEffect, useRef } from 'react';

/** True when keystrokes belong to a text field and global shortcuts must stay out of the way. */
export function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  const tag = target.tagName;
  if (tag === 'TEXTAREA' || tag === 'SELECT') return true;
  if (tag === 'INPUT') {
    const type = (target as HTMLInputElement).type;
    return !['checkbox', 'radio', 'button', 'submit', 'range', 'color'].includes(type);
  }
  return false;
}

export const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform);
export const modKeyLabel = isMac ? '⌘' : 'Ctrl';

type Binding = {
  /** e.g. "1", "Escape", "mod+k" (mod = ⌘ on macOS, Ctrl elsewhere) */
  combo: string;
  handler: (e: KeyboardEvent) => void;
  /** Fire even while typing in an input. Defaults to false. */
  allowInInputs?: boolean;
};

function matches(e: KeyboardEvent, combo: string): boolean {
  const parts = combo.toLowerCase().split('+');
  const key = parts.pop()!;
  const wantMod = parts.includes('mod');
  const hasMod = e.metaKey || e.ctrlKey;
  if (wantMod !== hasMod) return false;
  if (!wantMod && (e.altKey || e.metaKey || e.ctrlKey)) return false;
  return e.key.toLowerCase() === key;
}

/** Register global keyboard shortcuts for as long as the component is mounted. */
export function useHotkeys(bindings: Binding[], enabled = true): void {
  const ref = useRef(bindings);
  ref.current = bindings;
  useEffect(() => {
    if (!enabled) return;
    const onKey = (e: KeyboardEvent) => {
      for (const b of ref.current) {
        if (!matches(e, b.combo)) continue;
        if (!b.allowInInputs && isTypingTarget(e.target)) continue;
        b.handler(e);
        return;
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [enabled]);
}
