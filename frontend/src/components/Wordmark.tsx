import { Link } from 'react-router-dom';

export function Wordmark() {
  return (
    <Link to="/" className="flex min-h-[44px] shrink-0 items-center gap-2" aria-label="ImageContext home">
      <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden className="text-lime">
        <path d="M1 6V1h5M16 1h5v5M21 16v5h-5M6 21H1v-5" fill="none" stroke="currentColor" strokeWidth="1.6" />
        <circle cx="11" cy="11" r="3" fill="currentColor" />
      </svg>
      <span className="text-[17px] font-semibold tracking-tight text-ink">
        Image<span className="font-serif text-[21px] font-normal italic text-lime">Context</span>
      </span>
    </Link>
  );
}
