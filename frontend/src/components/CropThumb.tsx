import type { CSSProperties } from 'react';
import type { Box2D } from '@/types';
import { cropToFit } from '@/lib/boxToStyle';
import { cn } from '@/lib/cn';

/** Shows just the region of an image inside a fixed frame. */
export function CropThumb({
  src,
  image,
  box,
  width,
  height,
  pad = 0.15,
  className,
  imgStyle,
}: {
  src: string;
  image: { width: number; height: number };
  box: Box2D;
  width: number;
  height: number;
  pad?: number;
  className?: string;
  imgStyle?: CSSProperties;
}) {
  const r = cropToFit(box, image, { width, height }, pad);
  return (
    <span className={cn('relative block shrink-0 overflow-hidden rounded-img bg-raised', className)} style={{ width, height }}>
      <img
        src={src}
        alt=""
        draggable={false}
        className="absolute max-w-none select-none"
        style={{ width: r.width, height: r.height, left: r.left, top: r.top, ...imgStyle }}
      />
    </span>
  );
}
