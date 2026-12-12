import { Link, Route, Routes } from 'react-router-dom';
import { AppShell, TopBar } from '@/components/AppShell';
import { EmptyFrame } from '@/components/States';
import { WorkspacePage } from '@/features/upload/WorkspacePage';
import { AnalysisPage } from '@/features/analysis/AnalysisPage';
import { LibraryPage } from '@/features/library/LibraryPage';
import { ProjectDetailPage, ProjectsPage } from '@/features/projects/ProjectsPage';
import { SettingsPage } from '@/features/settings/SettingsPage';
import { BatchPage } from '@/features/batches/BatchPage';

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<WorkspacePage />} />
        <Route path="analyses/:id" element={<AnalysisPage />} />
        <Route path="batches/:id" element={<BatchPage />} />
        <Route path="library" element={<LibraryPage />} />
        <Route path="projects" element={<ProjectsPage />} />
        <Route path="projects/:id" element={<ProjectDetailPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route
          path="*"
          element={
            <>
              <TopBar />
              <main id="main" className="mx-auto w-full max-w-xl flex-1 px-4 py-16">
                <EmptyFrame title="Nothing on this part of the table." action={<Link to="/" className="btn-ghost">Back to workspace</Link>} />
              </main>
            </>
          }
        />
      </Route>
    </Routes>
  );
}
