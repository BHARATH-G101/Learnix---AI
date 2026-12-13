import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout } from "./components/Layout";
import { LogoMark } from "./components/Logo";
import { Spinner } from "./components/ui";
import { useAuth } from "./lib/auth";
import Login from "./pages/Login";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Assistant = lazy(() => import("./pages/Assistant"));
const Acquisition = lazy(() => import("./pages/Acquisition"));
const KnowledgeBase = lazy(() => import("./pages/KnowledgeBase"));
const NLPAnalysis = lazy(() => import("./pages/NLPAnalysis"));
const MachineLearning = lazy(() => import("./pages/MachineLearning"));
const Predictive = lazy(() => import("./pages/Predictive"));
const ActivityPage = lazy(() => import("./pages/Activity"));
const Reports = lazy(() => import("./pages/Reports"));
const SettingsPage = lazy(() => import("./pages/Settings"));
const NotFound = lazy(() => import("./pages/NotFound"));
const Privacy = lazy(() => import("./pages/Legal").then((m) => ({ default: m.Privacy })));
const Terms = lazy(() => import("./pages/Legal").then((m) => ({ default: m.Terms })));

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) {
    return (
      <div className="grid min-h-screen place-items-center">
        <div className="flex flex-col items-center gap-4">
          <div className="animate-pulse"><LogoMark size={56} /></div>
          <Spinner label="Loading Learnix AI..." className="py-0" />
        </div>
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Suspense fallback={<Spinner label="Loading..." />}>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/terms" element={<Terms />} />
        <Route element={<Protected><Layout /></Protected>}>
          <Route index element={<Dashboard />} />
          <Route path="assistant" element={<Assistant />} />
          <Route path="assistant/:conversationId" element={<Assistant />} />
          <Route path="acquisition" element={<Acquisition />} />
          <Route path="knowledge" element={<KnowledgeBase />} />
          <Route path="nlp" element={<NLPAnalysis />} />
          <Route path="ml" element={<MachineLearning />} />
          <Route path="predictive" element={<Predictive />} />
          <Route path="activity" element={<ActivityPage />} />
          <Route path="reports" element={<Reports />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
