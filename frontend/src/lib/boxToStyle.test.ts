import { describe, expect, it } from 'vitest';
import { boxToStyle, cropToFit, normaliseBox } from './boxToStyle';

describe('boxToStyle', () => {
  it('reads the box y-first and converts 0–1000 to percentages', () => {
    // [ymin, xmin, ymax, xmax]
    expect(boxToStyle([100, 200, 400, 900])).toEqual({
      left: '20%',
      top: '10%',
      width: '70%',
      height: '30%',
    });
  });

  it('covers the whole image for [0,0,1000,1000]', () => {
    expect(boxToStyle([0, 0, 1000, 1000])).toEqual({ left: '0%', top: '0%', width: '100%', height: '100%' });
  });

  it('keeps fractional precision without float noise', () => {
    expect(boxToStyle([494, 196, 532, 328])).toEqual({
      left: '19.6%',
      top: '49.4%',
      width: '13.2%',
      height: '3.8%',
    });
  });

  it('clamps values outside 0–1000', () => {
    expect(boxToStyle([-50, -10, 1200, 1100])).toEqual({ left: '0%', top: '0%', width: '100%', height: '100%' });
  });

  it('repairs an inverted box', () => {
    expect(normaliseBox([400, 900, 100, 200])).toEqual([100, 200, 400, 900]);
    expect(boxToStyle([400, 900, 100, 200]).width).toBe('70%');
  });

  it('gives a zero-size rect for a degenerate box', () => {
    expect(boxToStyle([500, 500, 500, 500])).toEqual({ left: '50%', top: '50%', width: '0%', height: '0%' });
  });
});

describe('cropToFit', () => {
  it('fills the frame when the box is the whole image and aspects match', () => {
    const r = cropToFit([0, 0, 1000, 1000], { width: 1600, height: 1000 }, { width: 160, height: 100 }, 0);
    expect(r).toEqual({ width: 160, height: 100, left: 0, top: 0 });
  });

  it('centres and scales a small region', () => {
    // Region: x 400–800, y 250–500 on a 1600×1000 image → 400×250 px
    const r = cropToFit([250, 250, 500, 500], { width: 1600, height: 1000 }, { width: 80, height: 50 }, 0);
    expect(r.width).toBeCloseTo(320); // scale 0.2
    expect(r.left).toBeCloseTo(-80);
    expect(r.top).toBeCloseTo(-50);
  });
});
