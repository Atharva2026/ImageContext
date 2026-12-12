/** RFC 4180 CSV: quote a cell when it holds a comma, quote, or line break. */
export function toCsv(rows: string[][]): string {
  const cell = (c: string) => (/[",\r\n]/.test(c) ? `"${c.replace(/"/g, '""')}"` : c);
  return rows.map((r) => r.map(cell).join(',')).join('\n') + '\n';
}
