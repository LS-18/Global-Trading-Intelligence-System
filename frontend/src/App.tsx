import React from "react";
import { useAuthStore } from "./store/auth";
import { LoginPage } from "./components/LoginPage";
import { Dashboard } from "./components/Dashboard";

export const App: React.FC = () => {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated());
  return isAuthenticated ? <Dashboard /> : <LoginPage />;
};
