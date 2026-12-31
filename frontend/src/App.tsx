import { useEffect } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AppShell } from '@/components/Layout';
import { useAuth } from '@/store/auth';
import { wsManager } from '@/api/useWebSocket';
import { LoginPage } from '@/pages/Login';
import { OverviewPage } from '@/pages/Overview';
import { LivePage } from '@/pages/Live';
import { HistoryPage } from '@/pages/History';
import { AnalyticsPage } from '@/pages/Analytics';
import { ProductsPage } from '@/pages/Products';
import { ModelsPage } from '@/pages/Models';
import { LinesPage } from '@/pages/Lines';
import { SettingsPage } from '@/pages/Settings';

function RequireAuth(): JSX.Element | null {
  const { auth } = useAuth();
  const location = useLocation();

  useEffect(() => {
    if (auth !== null) wsManager.start();
    return () => wsManager.stop();
  }, [auth]);

  if (auth === null) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return <AppShell />;
}

export function App(): JSX.Element {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireAuth />}>
        <Route index element={<OverviewPage />} />
        <Route path="/live" element={<LivePage />} />
        <Route path="/history" element={<HistoryPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/products" element={<ProductsPage />} />
        <Route path="/models" element={<ModelsPage />} />
        <Route path="/lines" element={<LinesPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
