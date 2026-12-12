import { describe, expect, it } from 'vitest';
import { isPdf, validateFile } from './DropZone';

const file = (name: string, type: string, mb = 1) => new File([new Uint8Array(mb * 1024 * 1024)], name, { type });

describe('validateFile', () => {
  it('accepts images and PDFs within their limits', () => {
    expect(validateFile(file('a.png', 'image/png'))).toBeNull();
    expect(validateFile(file('notes.pdf', 'application/pdf', 30))).toBeNull();
  });

  it('uses the PDF limit for PDFs and the image limit otherwise', () => {
    expect(validateFile(file('big.png', 'image/png', 11))).toMatch(/limit is 10 MB/);
    expect(validateFile(file('big.pdf', 'application/pdf', 41))).toMatch(/limit is 40 MB/);
  });

  it('rejects other types, and PDFs when the mocks cannot take them', () => {
    expect(validateFile(file('a.gif', 'image/gif'))).toMatch(/not a JPEG, PNG, WEBP image or a PDF/);
    expect(validateFile(file('a.pdf', 'application/pdf'), { allowPdf: false })).toMatch(/PDFs need the backend/);
  });

  it('recognises a PDF by name when the browser gives no type', () => {
    expect(isPdf(file('scan.PDF', ''))).toBe(true);
  });
});
