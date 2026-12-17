import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import AppLayout from "./components/layout/AppLayout";
import ProtectedRoute, { GuestOnly } from "./components/layout/ProtectedRoute";
import PublicLayout from "./components/layout/PublicLayout";
import { AuthProvider } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";
import AcceptInvitePage from "./pages/auth/AcceptInvitePage";
import ForgotPasswordPage from "./pages/auth/ForgotPasswordPage";
import LoginPage from "./pages/auth/LoginPage";
import RegisterPage from "./pages/auth/RegisterPage";
import ResetPasswordPage from "./pages/auth/ResetPasswordPage";
import VerifyEmailPage from "./pages/auth/VerifyEmailPage";
import NotFoundPage from "./pages/NotFoundPage";
import FeaturesPage from "./pages/public/FeaturesPage";
import LandingPage from "./pages/public/LandingPage";
import PricingPage from "./pages/public/PricingPage";
import { LoadingBlock } from "./components/ui";

// Dashboard pages load on demand, so the public site never downloads the chart library.
const AgentEditorPage = lazy(() => import("./pages/app/agent/AgentEditorPage"));
const AgentsPage = lazy(() => import("./pages/app/AgentsPage"));
const AnalyticsPage = lazy(() => import("./pages/app/AnalyticsPage"));
const BillingPage = lazy(() => import("./pages/app/BillingPage"));
const ConversationDetailPage = lazy(() => import("./pages/app/ConversationDetailPage"));
const ConversationsPage = lazy(() => import("./pages/app/ConversationsPage"));
const KnowledgePage = lazy(() => import("./pages/app/KnowledgePage"));
const LeadDetailPage = lazy(() => import("./pages/app/LeadDetailPage"));
const LeadsPage = lazy(() => import("./pages/app/LeadsPage"));
const OverviewPage = lazy(() => import("./pages/app/OverviewPage"));
const SettingsPage = lazy(() => import("./pages/app/SettingsPage"));
const TeamPage = lazy(() => import("./pages/app/TeamPage"));
const TestCheckoutPage = lazy(() => import("./pages/app/TestCheckoutPage"));

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <Suspense fallback={<LoadingBlock />}>
        <Routes>
          <Route element={<PublicLayout />}>
            <Route path="/" element={<LandingPage />} />
            <Route path="/features" element={<FeaturesPage />} />
            <Route path="/pricing" element={<PricingPage />} />
          </Route>
          <Route element={<GuestOnly />}>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          </Route>
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/verify-email" element={<VerifyEmailPage />} />
          <Route path="/accept-invite" element={<AcceptInvitePage />} />
          <Route path="/app" element={<ProtectedRoute />}>
            <Route element={<AppLayout />}>
              <Route index element={<OverviewPage />} />
              <Route path="agents" element={<AgentsPage />} />
              <Route path="agents/:id" element={<AgentEditorPage />} />
              <Route path="knowledge" element={<KnowledgePage />} />
              <Route path="conversations" element={<ConversationsPage />} />
              <Route path="conversations/:id" element={<ConversationDetailPage />} />
              <Route path="leads" element={<LeadsPage />} />
              <Route path="leads/:id" element={<LeadDetailPage />} />
              <Route path="analytics" element={<AnalyticsPage />} />
              <Route path="team" element={<TeamPage />} />
              <Route path="billing" element={<BillingPage />} />
              <Route path="billing/test-checkout" element={<TestCheckoutPage />} />
              <Route path="settings" element={<SettingsPage />} />
            </Route>
          </Route>
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
        </Suspense>
      </AuthProvider>
    </ToastProvider>
  );
}
