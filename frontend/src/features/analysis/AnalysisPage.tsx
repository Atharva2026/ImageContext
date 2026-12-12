import { useParams, useSearchParams, Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import * as api from '@/services/api';
import { TopBar } from '@/components/AppShell';
import { DotSkeleton, EmptyFrame } from '@/components/States';
import { HighlightProvider } from './highlight';
import { ResultsView } from './ResultsView';
import { AnalysingView, FailedCard } from './AnalysingView';
import { Specimen } from './Specimen';

export function AnalysisPage() {
  const { id = '' } = useParams();
  const [params] = useSearchParams();
  const demo = params.get('demo');
  const qc = useQueryClient();
  const query = useQuery({ queryKey: ['analysis', id], queryFn: () => api.getAnalysis(id) });

  if (query.isPending) return <ResultsSkeleton />;
  if (query.isError)
    return (
      <>
        <TopBar />
        <main id="main" className="mx-auto w-full max-w-xl flex-1 px-4 py-16">
          <EmptyFrame title="No specimen here." action={<Link to="/library" className="btn-ghost">Open the library</Link>}>
            {query.error.message}
          </EmptyFrame>
        </main>
      </>
    );

  const a = query.data;
  return (
    <HighlightProvider key={a.id}>
      {a.status === 'running' || a.status === 'queued' ? (
        <AnalysingView
          analysis={a}
          onSettled={() => {
            qc.invalidateQueries({ queryKey: ['analysis', id] });
            qc.invalidateQueries({ queryKey: ['analyses'] });
          }}
        />
      ) : a.status === 'failed' || demo === 'failed' ? (
        <>
          <TopBar />
          <main id="main" className="grid flex-1 lg:grid-cols-[minmax(0,65fr)_minmax(360px,35fr)]">
            <section className="lighttable px-4 py-10 md:px-8">
              <Specimen image={a.image} alt={a.image.filename} />
            </section>
            <aside className="border-line-1 bg-panel p-5 lg:border-l">
              <FailedCard analysis={a} error={a.error ?? { code: 'PROVIDER_TIMEOUT', message: 'The vision provider did not answer within 60 s, and the retry also timed out.', retryable: true }} />
            </aside>
          </main>
        </>
      ) : (
        <ResultsView analysis={a} forcePartial={demo === 'partial'} />
      )}
    </HighlightProvider>
  );
}

function ResultsSkeleton() {
  return (
    <>
      <TopBar />
      <main id="main" aria-busy="true" className="grid flex-1 lg:grid-cols-[minmax(0,65fr)_minmax(360px,35fr)]">
        <section className="lighttable space-y-5 px-4 py-6 md:px-8">
          <DotSkeleton className="h-4 w-48" />
          <DotSkeleton className="h-10 w-80 max-w-full" />
          <DotSkeleton className="aspect-[16/10] w-full" />
        </section>
        <aside className="space-y-3 bg-panel p-5 lg:border-l lg:border-line-1">
          <DotSkeleton className="h-24" />
          {[0, 1, 2, 3, 4].map((i) => (
            <DotSkeleton key={i} className="h-11" />
          ))}
        </aside>
      </main>
    </>
  );
}
