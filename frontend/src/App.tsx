import { Link, Route, Routes } from 'react-router-dom';
import { AppShell, TopBar } from '@/components/AppShell';
import { EmptyFrame } from '@/components/States';
import { WorkspacePage } from '@/features/upload/WorkspacePage';
import { AnalysisPage } from '@/features/analysis/AnalysisPage';
import { LibraryPage } from '@/features/library/LibraryPage';
import { ProjectDetailPage, ProjectsPage } from '@/features/projects/ProjectsPage';
import { SettingsPage } from '@/features/settings/SettingsPage';
import { BatchPage } from '@/features/batches/BatchPage';
import { ComparePage } from '@/features/compare/ComparePage';
import { SharedPage } from '@/features/share/SharedPage';
import { StudyPage } from '@/features/study/StudyPage';
import { AdminPage } from '@/features/admin/AdminPage';

export default function App() {
  return (
    <Routes>
      <Route path="s/:token" element={<SharedPage />} />
      <Route element={<AppShell />}>
        <Route index element={<WorkspacePage />} />
        <Route path="analyses/:id" element={<AnalysisPage />} />
        <Route path="batches/:id" element={<BatchPage />} />
        <Route path="compare" element={<ComparePage />} />
        <Route path="library" element={<LibraryPage />} />
        <Route path="projects" element={<ProjectsPage />} />
        <Route path="projects/:id" element={<ProjectDetailPage />} />
        <Route path="projects/:id/study" element={<StudyPage />} />
        <Route path="admin" element={<AdminPage />} />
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
