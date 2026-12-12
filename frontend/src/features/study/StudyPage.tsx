import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, ArrowRight, Check, RotateCw, Sparkles, X } from 'lucide-react';
import type { StudySet } from '@/types';
import * as api from '@/services/api';
import { ApiFailure } from '@/services/http';
import { cn } from '@/lib/cn';
import { relativeTime } from '@/lib/format';
import { useHotkeys } from '@/lib/keyboard';
import { TopBar } from '@/components/AppShell';
import { SerifTitle } from '@/components/SerifTitle';
import { Thumb } from '@/components/Thumb';
import { DotSkeleton, EmptyFrame } from '@/components/States';

type Tab = 'cards' | 'quiz';

/** Flashcards and a quiz made from a project's analyses. Each item shows the part of the image it came from. */
export function StudyPage() {
  const { id = '' } = useParams();
  const qc = useQueryClient();
  const [tab, setTab] = useState<Tab>('cards');
  const project = useQuery({ queryKey: ['project', id], queryFn: () => api.getProject(id) });
  const set = useQuery({
    queryKey: ['study', id],
    queryFn: () => api.getStudySet(id),
    retry: false,
  });
  const make = useMutation({
    mutationFn: () => api.makeStudySet(id),
    onSuccess: (s) => qc.setQueryData(['study', id], s),
  });
  const missing = set.error instanceof ApiFailure && set.error.error.code === 'NOT_FOUND';

  return (
    <>
      <TopBar />
      <main id="main" className="mx-auto w-full max-w-[980px] flex-1 px-4 pb-16 pt-8 md:px-8 md:pt-12">
        <p className="label-mono">
          <Link to="/projects" className="hover:text-ink">Projects</Link> /{' '}
          <Link to={`/projects/${id}`} className="hover:text-ink">{project.data?.name ?? '…'}</Link> / Study
        </p>
        <div className="mt-2 flex flex-wrap items-end justify-between gap-4">
          <SerifTitle text="Study from your {images}." className="text-[38px] md:text-[50px]" />
          {set.data && (
            <button type="button" className="btn-ghost" onClick={() => make.mutate()} disabled={make.isPending}>
              <RotateCw size={15} aria-hidden className={make.isPending ? 'animate-spin' : undefined} /> {make.isPending ? 'Writing…' : 'Make a new set'}
            </button>
          )}
        </div>
        {make.isError && (
          <p role="alert" className="mt-3 text-[13px] text-amber">
            {make.error.message}
          </p>
        )}

        <div className="mt-8">
          {set.isPending ? (
            <DotSkeleton className="h-72" />
          ) : missing || !set.data ? (
            <EmptyFrame
              title="No study set yet."
              action={
                <button type="button" className="btn-primary" onClick={() => make.mutate()} disabled={make.isPending}>
                  <Sparkles size={15} aria-hidden /> {make.isPending ? 'Writing flashcards…' : 'Make flashcards and a quiz'}
                </button>
              }
            >
              {set.isError && !missing
                ? set.error.message
                : 'Cards and questions are written only from what was read in this project’s images, and each one links back to its place on the image.'}
            </EmptyFrame>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div role="tablist" aria-label="Study mode" className="flex gap-1.5">
                  {(['cards', 'quiz'] as const).map((t) => (
                    <button
                      key={t}
                      role="tab"
                      type="button"
                      aria-selected={tab === t}
                      onClick={() => setTab(t)}
                      className={cn('min-h-[40px] rounded-ctl border px-3.5 text-[13px]', tab === t ? 'border-line-3 bg-raised text-ink' : 'border-line-1 text-muted hover:text-ink')}
                    >
                      {t === 'cards' ? `Flashcards · ${set.data.cards.length}` : `Quiz · ${set.data.questions.length}`}
                    </button>
                  ))}
                </div>
                <p className="font-mono text-[11px] text-muted">
                  made {relativeTime(set.data.createdAt)} · {set.data.model}
                </p>
              </div>
              <div className="mt-6">{tab === 'cards' ? <Cards set={set.data} /> : <Quiz key={set.data.id} set={set.data} />}</div>
            </>
          )}
        </div>
      </main>
    </>
  );
}

function Source({ set, analysisId, refIds }: { set: StudySet; analysisId: string; refIds: string[] }) {
  const src = set.sources[analysisId];
  if (!src) return null;
  const boxes = refIds.map((r) => src.boxes[r]).filter(Boolean);
  return (
    <Link to={`/analyses/${analysisId}?el=${refIds[0] ?? ''}`} className="group flex items-center gap-3 rounded-card border border-line-1 p-2 pr-3 hover:border-line-3">
      <Thumb image={src.image} boxes={boxes} className="w-[150px] shrink-0 rounded-ctl" />
      <span className="min-w-0">
        <span className="label-mono block">From</span>
        <span className="block truncate text-[13.5px] text-ink group-hover:underline">{src.title}</span>
        <span className="block font-mono text-[11px] text-muted">{refIds.join(', ')}</span>
        {src.changedSince && <span className="mt-0.5 block text-[11.5px] text-amber">Edited since this set was made</span>}
      </span>
    </Link>
  );
}

function Cards({ set }: { set: StudySet }) {
  const [i, setI] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const n = set.cards.length;
  const go = (d: number) => {
    setI((v) => (v + d + n) % n);
    setFlipped(false);
  };
  useHotkeys([
    { combo: 'arrowright', handler: () => go(1) },
    { combo: 'arrowleft', handler: () => go(-1) },
    { combo: ' ', handler: (e) => (e.preventDefault(), setFlipped((f) => !f)) },
  ]);
  if (!n) return <EmptyFrame title="No flashcards in this set." />;
  const c = set.cards[i];
  return (
    <div className="space-y-4">
      <button
        type="button"
        onClick={() => setFlipped((f) => !f)}
        aria-label={flipped ? 'Show the question' : 'Show the answer'}
        className="lighttable flex min-h-[260px] w-full flex-col items-center justify-center rounded-card border border-line-2 px-8 py-10 text-center transition-colors hover:border-line-3"
      >
        <span className="label-mono mb-4">{flipped ? 'Answer' : `Card ${i + 1} of ${n}`}</span>
        <span className={cn('max-w-2xl leading-snug', flipped ? 'font-serif text-[28px] text-lime' : 'font-serif text-[30px] text-ink')} aria-live="polite">
          {flipped ? c.back : c.front}
        </span>
        <span className="mt-6 font-mono text-[11px] text-muted">{flipped ? 'click to see the question' : 'click or press space to turn over'}</span>
      </button>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Source set={set} analysisId={c.analysisId} refIds={c.refIds} />
        <div className="flex items-center gap-2">
          <button type="button" className="btn-ghost" onClick={() => go(-1)} aria-label="Previous card (←)">
            <ArrowLeft size={15} aria-hidden />
          </button>
          <span className="font-mono text-[12px] tabular-nums text-muted">
            {i + 1} / {n}
          </span>
          <button type="button" className="btn-ghost" onClick={() => go(1)} aria-label="Next card (→)">
            <ArrowRight size={15} aria-hidden />
          </button>
        </div>
      </div>
    </div>
  );
}

function Quiz({ set }: { set: StudySet }) {
  const [i, setI] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [score, setScore] = useState(0);
  const n = set.questions.length;
  useEffect(() => setPicked(null), [i]);
  if (!n) return <EmptyFrame title="No quiz questions in this set." />;
  if (i >= n)
    return (
      <EmptyFrame
        title={`${score} of ${n} right.`}
        action={
          <button type="button" className="btn-primary" onClick={() => (setI(0), setScore(0))}>
            <RotateCw size={15} aria-hidden /> Try again
          </button>
        }
      >
        {score === n ? 'Every one. The cards are there if you want to keep it that way.' : 'The flashcards cover the same material; each question links to where its answer is on the image.'}
      </EmptyFrame>
    );
  const q = set.questions[i];
  const answered = picked !== null;
  return (
    <div className="space-y-5">
      <p className="label-mono">
        Question {i + 1} of {n} · {score} right so far
      </p>
      <p className="font-serif text-[27px] leading-snug text-ink">{q.question}</p>
      <ul className="grid gap-2 sm:grid-cols-2">
        {q.options.map((o, k) => {
          const right = k === q.answer;
          return (
            <li key={o}>
              <button
                type="button"
                disabled={answered}
                onClick={() => {
                  setPicked(k);
                  if (right) setScore((s) => s + 1);
                }}
                className={cn(
                  'flex min-h-[52px] w-full items-center gap-3 rounded-ctl border px-4 text-left text-[14px] transition-colors',
                  !answered && 'border-line-2 text-ink hover:border-line-3 hover:bg-raised',
                  answered && right && 'border-lime/60 bg-lime/[0.07] text-ink',
                  answered && !right && picked === k && 'border-amber/60 bg-amber/[0.07] text-ink',
                  answered && !right && picked !== k && 'border-line-1 text-muted',
                )}
              >
                <span className="font-mono text-[11px] text-muted">{'ABCDE'[k]}</span>
                <span className="flex-1">{o}</span>
                {answered && right && <Check size={16} className="text-lime" aria-label="correct answer" />}
                {answered && !right && picked === k && <X size={16} className="text-amber" aria-label="your answer" />}
              </button>
            </li>
          );
        })}
      </ul>
      {answered && (
        <div className="space-y-4" aria-live="polite">
          <p className="text-[14.5px] text-ink/90">
            <span className={picked === q.answer ? 'text-lime' : 'text-amber'}>{picked === q.answer ? 'Right. ' : 'Not quite. '}</span>
            {q.explanation}
          </p>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Source set={set} analysisId={q.analysisId} refIds={q.refIds} />
            <button type="button" className="btn-primary" onClick={() => setI((v) => v + 1)}>
              {i + 1 < n ? 'Next question' : 'See your score'} <ArrowRight size={15} aria-hidden />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
