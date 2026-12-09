import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AppProvider, useApp } from "./lib/app";
import AdminPage from "./pages/Admin";
import AlignmentPage from "./pages/Alignment";
import AnalystPage from "./pages/Analyst";
import DepartmentsPage from "./pages/Departments";
import DepartmentDetailPage from "./pages/DepartmentDetail";
import EmployeesPage from "./pages/Employees";
import ImportPage from "./pages/Import";
import LoginPage from "./pages/Login";
import OverviewPage from "./pages/Overview";
import ReportsPage from "./pages/Reports";
import "./styles.css";

function Routed() {
  const { user, ready } = useApp();
  if (!ready) return <div className="boot">NEXORA</div>;
  if (!user) return <LoginPage />;
  const admin = user.role === "admin";
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<OverviewPage />} />
        <Route path="employees" element={<EmployeesPage />} />
        <Route path="departments" element={<DepartmentsPage />} />
        <Route path="departments/:id" element={<DepartmentDetailPage />} />
        <Route path="alignment" element={<AlignmentPage />} />
        <Route path="analyst" element={<AnalystPage />} />
        <Route path="reports" element={<ReportsPage />} />
        {admin ? <Route path="import" element={<ImportPage />} /> : null}
        {admin ? <Route path="admin" element={<AdminPage />} /> : null}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AppProvider>
      <BrowserRouter>
        <Routed />
      </BrowserRouter>
    </AppProvider>
  </StrictMode>,
);
