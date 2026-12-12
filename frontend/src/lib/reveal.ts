/**
 * Bring a row into view inside its own scrolling panel without moving the page.
 * Returns false when the panel doesn't scroll by itself (stacked layouts), so callers
 * can decide whether moving the whole page is acceptable.
 */
export function revealInPanel(node: HTMLElement, { center = false, smooth = true } = {}): boolean {
  const scroller = node.closest<HTMLElement>('[data-scroller]');
  if (!scroller) return false;
  const overflow = getComputedStyle(scroller).overflowY;
  if (!(overflow === 'auto' || overflow === 'scroll') || scroller.scrollHeight <= scroller.clientHeight) return false;
  const r = node.getBoundingClientRect();
  const s = scroller.getBoundingClientRect();
  let delta: number | null = null;
  if (center) delta = r.top - s.top - (s.height - r.height) / 2;
  else if (r.top < s.top + 8) delta = r.top - s.top - 8;
  else if (r.bottom > s.bottom - 8) delta = r.bottom - s.bottom + 8;
  if (delta !== null) scroller.scrollTo({ top: scroller.scrollTop + delta, behavior: smooth ? 'smooth' : 'auto' });
  return true;
}
