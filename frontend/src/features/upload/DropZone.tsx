import { useEffect, useRef, useState, type DragEvent } from 'react';
import { AlertTriangle, ImageUp } from 'lucide-react';
import { cn } from '@/lib/cn';

const ACCEPT = ['image/jpeg', 'image/png', 'image/webp', 'image/svg+xml'];
const MAX_MB = 10;
const MAX_PDF_MB = 40;
export const MAX_BATCH = 50;

export const isPdf = (file: File) => file.type === 'application/pdf' || /\.pdf$/i.test(file.name);

export function validateFile(file: File, { allowPdf = true } = {}): string | null {
  const pdf = isPdf(file);
  if (pdf && !allowPdf) return `“${file.name}”: PDFs need the backend (set VITE_API_URL).`;
  if (!pdf && !ACCEPT.includes(file.type)) return `“${file.name}” is not a JPEG, PNG, WEBP image or a PDF.`;
  const limit = pdf ? MAX_PDF_MB : MAX_MB;
  if (file.size > limit * 1024 * 1024) return `“${file.name}” is ${(file.size / 1024 / 1024).toFixed(1)} MB; the limit is ${limit} MB.`;
  return null;
}

function Corner({ pos, active }: { pos: 'tl' | 'tr' | 'bl' | 'br'; active: boolean }) {
  const rot = { tl: 0, tr: 90, br: 180, bl: 270 }[pos];
  const place = { tl: 'left-4 top-4', tr: 'right-4 top-4', bl: 'bottom-4 left-4', br: 'bottom-4 right-4' }[pos];
  const shift = active ? { tl: 'translate-x-2 translate-y-2', tr: '-translate-x-2 translate-y-2', bl: 'translate-x-2 -translate-y-2', br: '-translate-x-2 -translate-y-2' }[pos] : '';
  return (
    <svg aria-hidden width="34" height="34" viewBox="0 0 34 34" className={cn('pointer-events-none absolute text-lime transition-transform duration-200', place, shift)} style={{ rotate: `${rot}deg` }}>
      <path d="M2 32V2h30" fill="none" stroke="currentColor" strokeWidth="2" strokeDasharray="5 4" />
    </svg>
  );
}

/** Upload target styled as a scanner bed. Supports drop, paste and the file picker. */
export function DropZone({
  onFiles,
  disabled,
  upload,
  blockedMessage,
  allowPdf = true,
}: {
  onFiles: (files: File[]) => void;
  disabled?: boolean;
  upload?: { name: string; pct: number } | null;
  blockedMessage?: React.ReactNode;
  allowPdf?: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const busy = !!upload;

  const take = (list: FileList | File[] | undefined | null) => {
    const files = [...(list ?? [])];
    if (!files.length || disabled || busy) return;
    const err =
      files.length > MAX_BATCH
        ? `That is ${files.length} files; a batch can have at most ${MAX_BATCH}.`
        : files.map((f) => validateFile(f, { allowPdf })).find(Boolean) ?? null;
    setError(err);
    if (!err) onFiles(files);
  };

  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const file = [...(e.clipboardData?.files ?? [])].find((f) => f.type.startsWith('image/'));
      if (file) take([file]);
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  });

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    take(e.dataTransfer.files);
  };

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled && !busy) setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
      className={cn(
        'lighttable relative flex min-h-[340px] flex-col items-center justify-center rounded-card border px-6 py-12 text-center transition-colors duration-200',
        over ? 'border-lime/50 bg-lime/[0.03]' : 'border-line-1',
        disabled && 'opacity-70',
      )}
    >
      {(['tl', 'tr', 'bl', 'br'] as const).map((p) => (
        <Corner key={p} pos={p} active={over} />
      ))}

      {busy ? (
        <div className="w-full max-w-sm" role="status" aria-live="polite">
          <p className="font-mono text-[12px] text-muted">Uploading · checking type · stripping EXIF</p>
          <p className="mt-2 truncate font-serif text-[26px] text-ink">{upload.name}</p>
          <div className="mt-4 h-[3px] w-full overflow-hidden rounded-full bg-line-2" aria-hidden>
            <div className="h-full rounded-full bg-lime transition-[width] duration-200" style={{ width: `${upload.pct}%` }} />
          </div>
          <p className="mt-2 text-right font-mono text-[12px] text-lime">{Math.round(upload.pct)}%</p>
        </div>
      ) : disabled && blockedMessage ? (
        <div className="max-w-md" role="status">
          <AlertTriangle className="mx-auto mb-3 text-amber" size={26} aria-hidden />
          {blockedMessage}
        </div>
      ) : (
        <>
          <ImageUp size={30} strokeWidth={1.5} className={cn('mb-4 transition-colors', over ? 'text-lime' : 'text-muted')} aria-hidden />
          <p className="font-serif text-[30px] leading-tight text-ink">{over ? 'Let go to lay it down' : 'Drop images or a PDF on the bed'}</p>
          <p className="mt-1.5 text-[13.5px] text-muted">or paste from your clipboard</p>
          <button type="button" className="btn-primary mt-6" onClick={() => input.current?.click()} disabled={disabled}>
            Choose files
          </button>
          <p className="mt-5 font-mono text-[11px] text-muted">
            JPEG · PNG · WEBP up to 10 MB{allowPdf ? ' · PDF up to 30 pages' : ''} · several at once · location data removed on upload
          </p>
          {error && (
            <p role="alert" className="mt-4 inline-flex items-center gap-2 rounded-ctl border border-amber/40 px-3 py-2 text-[13px] text-amber">
              <AlertTriangle size={14} aria-hidden /> {error}
            </p>
          )}
        </>
      )}
      <input
        ref={input}
        type="file"
        multiple
        accept={`image/jpeg,image/png,image/webp${allowPdf ? ',application/pdf,.pdf' : ''}`}
        className="sr-only"
        tabIndex={-1}
        aria-hidden
        onChange={(e) => (take(e.target.files), (e.target.value = ''))}
      />
    </div>
  );
}
