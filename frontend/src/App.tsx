import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import BasicLayout from '@/layouts/BasicLayout';

const Dashboard = lazy(() => import('@/pages/Dashboard'));
const Alerts = lazy(() => import('@/pages/Alerts'));
const Diagnosis = lazy(() => import('@/pages/Diagnosis'));
const Decisions = lazy(() => import('@/pages/Decisions'));

const LoadingFallback = () => (
  <div style={{ textAlign: 'center', padding: '80px 0' }}>加载中...</div>
);

const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<BasicLayout />}>
          <Route
            index
            element={
              <Suspense fallback={<LoadingFallback />}>
                <Dashboard />
              </Suspense>
            }
          />
          <Route
            path="alerts"
            element={
              <Suspense fallback={<LoadingFallback />}>
                <Alerts />
              </Suspense>
            }
          />
          <Route
            path="diagnosis/:id"
            element={
              <Suspense fallback={<LoadingFallback />}>
                <Diagnosis />
              </Suspense>
            }
          />
          <Route
            path="decisions"
            element={
              <Suspense fallback={<LoadingFallback />}>
                <Decisions />
              </Suspense>
            }
          />
        </Route>
      </Routes>
    </BrowserRouter>
  );
};

export default App;
