import type { Box2D } from '@/types';
import { boxToStyle } from '@/lib/boxToStyle';
import { cn } from '@/lib/cn';

/** Image fitted into a small light-table frame, optionally with glowing match regions. */
export function Thumb({
  image,
  boxes = [],
  className,
  aspect = '16 / 10',
}: {
  image: { url: string; width: number; height: number };
  boxes?: Box2D[];
  className?: string;
  aspect?: string;
}) {
  return (
    <span className={cn('lighttable relative flex items-center justify-center overflow-hidden', className)} style={{ aspectRatio: aspect }}>
      <span className="relative block max-h-[86%] max-w-[88%]" style={{ aspectRatio: `${image.width} / ${image.height}`, height: '86%' }}>
        <img src={image.url} alt="" loading="lazy" draggable={false} className="block h-full w-full rounded-[3px] object-contain shadow-[0_10px_24px_-8px_rgb(0_0_0/0.8)]" />
        {boxes.map((b, i) => (
          <span
            key={i}
            aria-hidden
            className="absolute rounded-[2px] border-2 border-lime"
            style={{ ...boxToStyle(b), background: 'rgb(212 255 63 / 0.14)', boxShadow: '0 0 0 1px rgb(14 15 17 / 0.6), 0 0 16px 2px rgb(212 255 63 / 0.55)' }}
          />
        ))}
      </span>
    </span>
  );
}
