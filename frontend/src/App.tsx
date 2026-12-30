import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./stores/authStore";
import { AppLayout } from "./components/Layout";
import { LoadingSpinner } from "./components/UI";
import { LoginPage, RegisterPage } from "./pages/AuthPages";
import { DashboardPage } from "./pages/DashboardPage";
import { KnowledgeBasePage } from "./pages/KnowledgeBasePage";
import { DocumentLibraryPage, DocumentUploadPage } from "./pages/DocumentsPage";
import { IngestionMonitorPage } from "./pages/IngestionMonitorPage";
import { ChatPage } from "./pages/ChatPage";
import { SearchExplorerPage } from "./pages/SearchExplorerPage";
import { CitationViewerPage, DocumentViewerPage } from "./pages/DocumentDetailPages";
import { CollectionsPage, ConversationsPage } from "./pages/CollectionsAndHistoryPages";
import { PlaygroundPage } from "./pages/PlaygroundPage";
import { AnalyticsPage, EvaluationsPage } from "./pages/EvaluationsAndAnalyticsPages";
import {
  AuditLogsPage,
  ModelsConfigPage,
  MonitoringPage,
  OrganizationPage,
  UsersAdminPage,
} from "./pages/AdminPages";

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="min-h-screen bg-canvas flex items-center justify-center"><LoadingSpinner label="Verifying session..." /></div>;
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/knowledge-base" element={<KnowledgeBasePage />} />
            <Route path="/documents" element={<DocumentLibraryPage />} />
            <Route path="/documents/upload" element={<DocumentUploadPage />} />
            <Route path="/documents/:id" element={<DocumentViewerPage />} />
            <Route path="/citations/:id" element={<CitationViewerPage />} />
            <Route path="/ingestion" element={<IngestionMonitorPage />} />
            <Route path="/chat" element={<ChatPage />} />
            <Route path="/search" element={<SearchExplorerPage />} />
            <Route path="/collections" element={<CollectionsPage />} />
            <Route path="/conversations" element={<ConversationsPage />} />
            <Route path="/playground" element={<PlaygroundPage />} />
            <Route path="/evaluations" element={<EvaluationsPage />} />
            <Route path="/analytics" element={<AnalyticsPage />} />
            <Route path="/admin/users" element={<UsersAdminPage />} />
            <Route path="/admin/organization" element={<OrganizationPage />} />
            <Route path="/admin/models" element={<ModelsConfigPage />} />
            <Route path="/admin/monitoring" element={<MonitoringPage />} />
            <Route path="/admin/audit" element={<AuditLogsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
