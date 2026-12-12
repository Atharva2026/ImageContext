import { describe, expect, it } from 'vitest';
import { toCsv } from './csv';

describe('toCsv', () => {
  it('quotes only cells that need it', () => {
    expect(toCsv([['Name', 'Price'], ['Tea, green', '$4'], ['Say "hi"', '']])).toBe('Name,Price\n"Tea, green",$4\n"Say ""hi""",\n');
  });
});
