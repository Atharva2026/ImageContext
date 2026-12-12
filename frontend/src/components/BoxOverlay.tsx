import { motion, useReducedMotion } from 'framer-motion';
import type { Element } from '@/types';
import { boxToStyle } from '@/lib/boxToStyle';
import { elementColor, isLowConfidence } from '@/lib/layers';
import { withAlpha } from '@/lib/format';
import { useHighlight } from '@/features/analysis/highlight';
import { Pin } from './Pin';

const area = (el: Element) => (el.box_2d ? (el.box_2d[2] - el.box_2d[0]) * (el.box_2d[3] - el.box_2d[1]) : 0);

/**
 * Draws each element's box and numbered pin over the displayed image. Positions are
 * percentages, so the overlay scales with the image. Hidden from assistive tech: the
 * elements list in the panel is the text alternative.
 */
export function BoxOverlay({
  elements,
  numbers,
  isVisible = () => true,
  stagger = false,
  onBoxClick,
}: {
  elements: Element[];
  numbers: Map<string, number>;
  isVisible?: (el: Element) => boolean;
  stagger?: boolean;
  onBoxClick?: (id: string) => void;
}) {
  const reduce = useReducedMotion();
  const { hoveredId, selectedId, setHover } = useHighlight();
  // Large boxes first so smaller, nested ones sit on top and stay hoverable.
  const ordered = [...elements].filter((e) => e.box_2d && isVisible(e)).sort((a, b) => area(b) - area(a));

  return (
    <div className="absolute inset-0" aria-hidden>
      {ordered.map((el) => {
        const color = elementColor(el);
        const low = isLowConfidence(el);
        const active = hoveredId === el.id || selectedId === el.id;
        const dimmed = hoveredId !== null && hoveredId !== el.id;
        const n = numbers.get(el.id) ?? 0;
        return (
          <motion.div
            key={el.id}
            data-box={el.id}
            className="absolute cursor-pointer rounded-[3px] transition-[opacity,background-color,box-shadow,border-width] duration-150"
            style={{
              ...boxToStyle(el.box_2d!),
              borderStyle: low ? 'dashed' : 'solid',
              borderWidth: active ? 2.5 : 1.5,
              borderColor: color,
              backgroundColor: active ? withAlpha(color, 0.12) : 'transparent',
              boxShadow: active
                ? `0 0 0 1px rgb(14 15 17 / 0.6), 0 0 24px 2px ${withAlpha(color, 0.45)}`
                : '0 0 0 1px rgb(14 15 17 / 0.45)',
              opacity: dimmed ? 0.3 : 1,
            }}
            initial={reduce ? false : { opacity: 0 }}
            animate={{ opacity: dimmed ? 0.3 : 1 }}
            transition={{ duration: 0.18, delay: stagger && !reduce ? n * 0.06 : 0 }}
            onMouseEnter={() => setHover(el.id, 'image')}
            onMouseLeave={() => setHover(null)}
            onClick={() => onBoxClick?.(el.id)}
          >
            <motion.span
              className="absolute -left-[11px] -top-[11px]"
              initial={reduce ? false : { scale: 0, opacity: 0 }}
              animate={{ scale: active ? 1.15 : 1, opacity: 1 }}
              transition={
                reduce
                  ? { duration: 0 }
                  : { type: 'spring', stiffness: 520, damping: 26, delay: stagger ? 0.12 + n * 0.07 : 0 }
              }
            >
              <Pin n={n} color={color} dashed={low} />
            </motion.span>
          </motion.div>
        );
      })}
    </div>
  );
}
