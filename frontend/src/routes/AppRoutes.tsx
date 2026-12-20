import { Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { lazy, Suspense } from "react";
import { useAuth } from "../hooks/useAuth";
import { Loading, LinkButton } from "../components/Common";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { LandingPage, LoginPage, RegisterPage } from "../pages/Public";
const DashboardPage = lazy(() =>
  import("../pages/Dashboard").then((module) => ({
    default: module.DashboardPage,
  })),
);
const ResearchPage = lazy(() =>
  import("../pages/Research").then((module) => ({
    default: module.ResearchPage,
  })),
);
const CompaniesPage = lazy(() =>
  import("../pages/Companies").then((module) => ({
    default: module.CompaniesPage,
  })),
);
const CompanyDetailsPage = lazy(() =>
  import("../pages/Companies").then((module) => ({
    default: module.CompanyDetailsPage,
  })),
);
const ComparePage = lazy(() =>
  import("../pages/Compare").then((module) => ({
    default: module.ComparePage,
  })),
);
const HistoryPage = lazy(() =>
  import("../pages/History").then((module) => ({
    default: module.HistoryPage,
  })),
);
const SavedReportsPage = lazy(() =>
  import("../pages/History").then((module) => ({
    default: module.SavedReportsPage,
  })),
);
const ReportDetailsPage = lazy(() =>
  import("../pages/History").then((module) => ({
    default: module.ReportDetailsPage,
  })),
);
const SettingsPage = lazy(() =>
  import("../pages/SettingsAdmin").then((module) => ({
    default: module.SettingsPage,
  })),
);
const AdminPage = lazy(() =>
  import("../pages/SettingsAdmin").then((module) => ({
    default: module.AdminPage,
  })),
);
export function ProtectedRoute() {
  const { session, loading } = useAuth();
  const location = useLocation();
  return loading ? (
    <Loading label="Restoring your session" />
  ) : session ? (
    <Outlet />
  ) : (
    <Navigate
      to="/login"
      state={{ from: location.pathname + location.search }}
      replace
    />
  );
}
export function AdminRoute() {
  const { session } = useAuth();
  return session?.user.role === "ADMIN" ? (
    <Outlet />
  ) : (
    <Navigate to="/dashboard" replace />
  );
}
export function NotFoundPage() {
  return (
    <div className="not-found">
      <span className="eyebrow">404</span>
      <h1>Page not found</h1>
      <p>The requested workspace page is unavailable.</p>
      <LinkButton to="/dashboard">Back to dashboard</LinkButton>
    </div>
  );
}
export function AppRoutes() {
  return (
    <Suspense fallback={<Loading label="Loading workspace…" />}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route element={<ProtectedRoute />}>
          <Route element={<DashboardLayout />}>
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route
              path="/research/:conversationId?"
              element={<ResearchPage />}
            />
            <Route path="/companies" element={<CompaniesPage />} />
            <Route path="/companies/:ticker" element={<CompanyDetailsPage />} />
            <Route path="/compare" element={<ComparePage />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/saved-reports" element={<SavedReportsPage />} />
            <Route
              path="/reports/:researchId"
              element={<ReportDetailsPage />}
            />
            <Route path="/settings" element={<SettingsPage />} />
            <Route element={<AdminRoute />}>
              <Route path="/admin" element={<AdminPage />} />
            </Route>
          </Route>
        </Route>
        <Route path="/404" element={<NotFoundPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Suspense>
  );
}
