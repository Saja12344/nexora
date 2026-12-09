import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AppProvider, useApp } from "./lib/app";
import AssistantPage from "./pages/Assistant";
import GoalPage from "./pages/Goal";
import HomePage from "./pages/Home";
import LoginPage from "./pages/Login";
import TasksPage from "./pages/Tasks";
import TeamPage from "./pages/Team";
import "./styles.css";

function Routed() {
  const { user, ready } = useApp();
  if (!ready) return <div className="boot">NEXORA</div>;
  if (!user) return <LoginPage />;
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<HomePage />} />
        <Route path="goal" element={<GoalPage />} />
        <Route path="tasks" element={<TasksPage />} />
        <Route path="team" element={<TeamPage />} />
        <Route path="assistant" element={<AssistantPage />} />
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
