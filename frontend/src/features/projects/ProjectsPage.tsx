import { useState, type FormEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import * as api from '@/services/api';
import { relativeTime } from '@/lib/format';
import { TopBar } from '@/components/AppShell';
import { SerifTitle } from '@/components/SerifTitle';
import { Thumb } from '@/components/Thumb';
import { DotSkeleton, EmptyFrame } from '@/components/States';
import { ContactSheet } from '@/features/library/ContactSheet';

export function ProjectsPage() {
  const qc = useQueryClient();
  const [name, setName] = useState('');
  const { data, isPending } = useQuery({ queryKey: ['projects'], queryFn: api.listProjects });
  const create = useMutation({
    mutationFn: api.createProject,
    onSuccess: () => (setName(''), qc.invalidateQueries({ queryKey: ['projects'] })),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (name.trim()) create.mutate(name.trim());
  };

  return (
    <>
      <TopBar />
      <main id="main" className="mx-auto w-full max-w-[1240px] flex-1 px-4 pb-16 pt-8 md:px-8 md:pt-12">
        <p className="label-mono">Projects</p>
        <div className="mt-2 flex flex-wrap items-end justify-between gap-4">
          <SerifTitle text="Images, {grouped}." className="text-[38px] md:text-[50px]" />
          <form onSubmit={submit} className="flex gap-2">
            <label className="sr-only" htmlFor="new-project">New project name</label>
            <input id="new-project" value={name} onChange={(e) => setName(e.target.value)} placeholder="New project name" className="min-h-[44px] w-56 rounded-ctl border border-line-2 bg-panel px-3 text-[13.5px] text-ink placeholder:text-muted focus:border-lime focus:outline-none" />
            <button type="submit" className="btn-primary" disabled={!name.trim() || create.isPending}>
              <Plus size={15} aria-hidden /> Create
            </button>
          </form>
        </div>
        <ul className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {isPending
            ? [0, 1, 2].map((i) => <li key={i}><DotSkeleton className="aspect-[16/12]" /></li>)
            : data!.map((p) => (
                <li key={p.id}>
                  <Link to={`/projects/${p.id}`} className="group block rounded-card border border-line-1 bg-panel transition-colors duration-150 hover:border-line-3">
                    {p.cover ? (
                      <Thumb image={{ url: p.cover, width: 1600, height: 1000 }} className="rounded-t-card" />
                    ) : (
                      <span className="lighttable flex aspect-[16/10] items-center justify-center rounded-t-card font-mono text-[11px] text-muted">empty</span>
                    )}
                    <span className="block border-t border-line-1 p-4">
                      <span className="block font-serif text-[24px] leading-tight text-ink group-hover:text-lime">{p.name}</span>
                      <span className="mt-1 block text-[13px] text-muted">{p.description || 'No description.'}</span>
                      <span className="mt-3 block font-mono text-[11px] text-muted">
                        {p.count} {p.count === 1 ? 'image' : 'images'} · updated {relativeTime(p.updatedAt)}
                      </span>
                    </span>
                  </Link>
                </li>
              ))}
        </ul>
      </main>
    </>
  );
}

export function ProjectDetailPage() {
  const { id = '' } = useParams();
  const project = useQuery({ queryKey: ['project', id], queryFn: () => api.getProject(id) });
  const items = useQuery({ queryKey: ['analyses', 'project', id], queryFn: () => api.listAnalyses({ projectId: id }) });
  return (
    <>
      <TopBar />
      <main id="main" className="mx-auto w-full max-w-[1240px] flex-1 px-4 pb-16 pt-8 md:px-8 md:pt-12">
        <p className="label-mono">
          <Link to="/projects" className="hover:text-ink">Projects</Link> / {project.data?.name ?? '…'}
        </p>
        {project.data && (
          <>
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <SerifTitle text={project.data.name} className="mt-2 text-[38px] md:text-[50px]" />
                <p className="mt-2 max-w-xl text-[14px] text-muted">{project.data.description}</p>
              </div>
              {!!items.data?.length && !api.USE_MOCKS && (
                <Link to={`/projects/${id}/study`} className="btn-ghost">
                  Study: flashcards and quiz
                </Link>
              )}
            </div>
          </>
        )}
        <div className="mt-8">
          {items.isPending ? (
            <DotSkeleton className="h-40" />
          ) : items.data?.length ? (
            <ContactSheet items={items.data} />
          ) : (
            <EmptyFrame title="This project is empty." action={<Link to={`/?project=${id}`} className="btn-primary">Add an image</Link>}>
              Images you analyse into this project will show up here, and project chat will search across them.
            </EmptyFrame>
          )}
        </div>
      </main>
    </>
  );
}
