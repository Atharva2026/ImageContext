import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';

const Corner = ({ className }: { className: string }) => (
  <span aria-hidden className={cn('pointer-events-none absolute h-4 w-4 border-line-3', className)} />
);

/** The image laid on the light table: crop marks, deep shadow, overlay slot. */
export function Specimen({
  image,
  alt,
  describedBy,
  scanning = false,
  maxHeight = '68vh',
  children,
}: {
  image: { url: string; width: number; height: number };
  alt: string;
  describedBy?: string;
  scanning?: boolean;
  maxHeight?: string;
  children?: ReactNode;
}) {
  const ratio = image.width / image.height;
  return (
    <div className="relative mx-auto" style={{ width: `min(100%, calc(${maxHeight} * ${ratio}))` }}>
      <Corner className="-left-3 -top-3 border-l border-t" />
      <Corner className="-right-3 -top-3 border-r border-t" />
      <Corner className="-bottom-3 -left-3 border-b border-l" />
      <Corner className="-bottom-3 -right-3 border-b border-r" />
      <div className="relative" style={{ aspectRatio: `${image.width} / ${image.height}` }}>
        <img
          src={image.url}
          alt={alt}
          aria-describedby={describedBy}
          draggable={false}
          className="block h-full w-full select-none rounded-img object-contain shadow-specimen"
        />
        {scanning && (
          <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden rounded-img">
            <div className="absolute inset-0 bg-bg/25" />
            <div className="scanline" />
          </div>
        )}
        {children}
      </div>
    </div>
  );
}
