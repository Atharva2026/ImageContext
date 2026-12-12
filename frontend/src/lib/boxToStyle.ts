import type { Box2D } from '@/types';

export type PercentRect = { left: string; top: string; width: string; height: string };

const clamp = (n: number) => Math.min(1000, Math.max(0, Number.isFinite(n) ? n : 0));
const pct = (n: number) => `${+(n / 10).toFixed(3)}%`;

/** Put the box in order: clamp to 0–1000 and swap min/max if they arrived inverted. */
export function normaliseBox(box: Box2D): Box2D {
  const [a, b, c, d] = box.map(clamp) as Box2D;
  return [Math.min(a, c), Math.min(b, d), Math.max(a, c), Math.max(b, d)];
}

/**
 * Convert an API box (`[ymin, xmin, ymax, xmax]`, 0–1000, y first) to percentage
 * CSS for an absolutely positioned overlay that sits exactly over the displayed image.
 */
export function boxToStyle(box: Box2D): PercentRect {
  const [ymin, xmin, ymax, xmax] = normaliseBox(box);
  return { left: pct(xmin), top: pct(ymin), width: pct(xmax - xmin), height: pct(ymax - ymin) };
}

export type PxRect = { left: number; top: number; width: number; height: number };

/**
 * Size and offset an <img> inside a fixed frame (overflow hidden) so that `box`
 * (plus padding) is centred and fits the frame. Used for thumbnail crops.
 */
export function cropToFit(
  box: Box2D,
  image: { width: number; height: number },
  frame: { width: number; height: number },
  pad = 0.1,
): PxRect {
  const [ymin, xmin, ymax, xmax] = normaliseBox(box);
  let bx = (xmin / 1000) * image.width;
  let by = (ymin / 1000) * image.height;
  let bw = Math.max(1, ((xmax - xmin) / 1000) * image.width);
  let bh = Math.max(1, ((ymax - ymin) / 1000) * image.height);
  const px = bw * pad;
  const py = bh * pad;
  bx = Math.max(0, bx - px);
  by = Math.max(0, by - py);
  bw = Math.min(image.width - bx, bw + px * 2);
  bh = Math.min(image.height - by, bh + py * 2);
  const scale = Math.min(frame.width / bw, frame.height / bh);
  return {
    width: image.width * scale,
    height: image.height * scale,
    left: -bx * scale + (frame.width - bw * scale) / 2,
    top: -by * scale + (frame.height - bh * scale) / 2,
  };
}
