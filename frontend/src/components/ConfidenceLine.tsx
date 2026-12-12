/** Tiny confidence gauge: solid when trusted, dashed when below 0.6. */
export function ConfidenceLine({ value, color, dashed }: { value: number; color: string; dashed: boolean }) {
  const w = 44;
  return (
    <svg width={w} height="6" aria-hidden className="shrink-0">
      <line x1="0" y1="3" x2={w} y2="3" stroke="#34383F" strokeWidth="2" />
      <line x1="0" y1="3" x2={Math.max(2, value * w)} y2="3" stroke={color} strokeWidth="2" strokeDasharray={dashed ? '3 3' : undefined} />
    </svg>
  );
}
