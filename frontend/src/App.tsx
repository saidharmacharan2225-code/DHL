import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import { useAuth } from "./lib/auth";
import { StreamProvider } from "./lib/stream";
import type { Role } from "./lib/types";
import Login from "./pages/Login";

const Overview = lazy(() => import("./pages/Overview"));
const Shipments = lazy(() => import("./pages/Shipments"));
const ShipmentDetail = lazy(() => import("./pages/ShipmentDetail"));
const Exceptions = lazy(() => import("./pages/Exceptions"));
const ExceptionDetail = lazy(() => import("./pages/ExceptionDetail"));
const Disruptions = lazy(() => import("./pages/Disruptions"));
const Analytics = lazy(() => import("./pages/Analytics"));
const Models = lazy(() => import("./pages/Models"));
const Admin = lazy(() => import("./pages/Admin"));
const NotFound = lazy(() => import("./pages/NotFound"));

function RequireAuth({ children, roles }: { children: ReactNode; roles?: Role[] }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Spinner label="Checking session" />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route
          element={
            <RequireAuth>
              <StreamProvider>
                <Layout />
              </StreamProvider>
            </RequireAuth>
          }
        >
          <Route index element={<Overview />} />
          <Route path="shipments" element={<Shipments />} />
          <Route path="shipments/:ref" element={<ShipmentDetail />} />
          <Route path="exceptions" element={<Exceptions />} />
          <Route path="exceptions/:id" element={<ExceptionDetail />} />
          <Route path="disruptions" element={<Disruptions />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="models" element={<Models />} />
          <Route path="admin" element={<RequireAuth roles={["admin"]}><Admin /></RequireAuth>} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
