import type { Config } from 'tailwindcss';

// Every colour points at a CSS variable in src/index.css, so tokens live in one place
// and Tailwind opacity modifiers (bg-lime/10) still work.
const v = (name: string) => `rgb(var(--c-${name}) / <alpha-value>)`;

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        bg: v('bg'),
        panel: v('panel'),
        raised: v('raised'),
        hover: v('hover'),
        line: { 1: v('line-1'), 2: v('line-2'), 3: v('line-3') },
        ink: v('ink'),
        muted: v('muted'),
        lime: v('lime'),
        sky: v('sky'),
        violet: v('violet'),
        amber: v('amber'),
        dot: v('dot'),
      },
      fontFamily: {
        serif: ['"Instrument Serif"', 'Georgia', 'serif'],
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      borderRadius: { img: '6px', ctl: '10px', card: '12px', chip: '99px' },
      letterSpacing: { label: '1.4px' },
      transitionDuration: { DEFAULT: '160ms' },
      boxShadow: {
        specimen: '0 30px 60px -20px rgb(0 0 0 / 0.75), 0 12px 24px -12px rgb(0 0 0 / 0.6)',
      },
      screens: { md: '768px', lg: '1200px' },
    },
  },
  plugins: [],
} satisfies Config;
