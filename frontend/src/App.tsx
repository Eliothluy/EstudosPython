import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { ToastProvider } from './components/ToastHost';
import { AchievementsPage } from './pages/AchievementsPage';
import { DashboardPage } from './pages/DashboardPage';
import { ExerciseWorkspacePage } from './pages/ExerciseWorkspacePage';
import { HistoryBackupPage } from './pages/HistoryBackupPage';
import { ModuleDetailPage } from './pages/ModuleDetailPage';
import { PlaygroundPage } from './pages/PlaygroundPage';
import { RoadmapPage } from './pages/RoadmapPage';

export function App() {
  return (
    <ToastProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<DashboardPage />} />
            <Route path="roadmap" element={<RoadmapPage />} />
            <Route path="modules/:moduleId" element={<ModuleDetailPage />} />
            <Route path="exercises/:exerciseId" element={<ExerciseWorkspacePage />} />
            <Route path="playground" element={<PlaygroundPage />} />
            <Route path="achievements" element={<AchievementsPage />} />
            <Route path="gamification" element={<Navigate to="/achievements" replace />} />
            <Route path="history" element={<HistoryBackupPage />} />
            <Route path="backups" element={<Navigate to="/history" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ToastProvider>
  );
}
export default App;
