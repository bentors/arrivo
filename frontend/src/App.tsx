import { Navigate, Route, Routes } from "react-router";
import { OrgLayout } from "./layout/OrgLayout";
import { RequireAuth } from "./auth/RequireAuth";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { HomeRedirect } from "./pages/HomeRedirect";
import { AcceptInvitePage } from "./pages/AcceptInvitePage";
import { AlertSettingsPage } from "./pages/AlertSettingsPage";
import { ApiKeysPage } from "./pages/ApiKeysPage";
import { OverviewPage } from "./pages/OverviewPage";
import { OrderPage } from "./pages/OrderPage";
import { OrdersPage } from "./pages/OrdersPage";
import { RejectedEventsPage } from "./pages/RejectedEventsPage";
import { InvitesPage } from "./pages/InvitesPage";
import { SlaSettingsPage } from "./pages/SlaSettingsPage";
import { StoresPage } from "./pages/StoresPage";
import { LoginPage } from "./pages/LoginPage";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password/:uid/:token" element={<ResetPasswordPage />} />
      <Route path="/invite/:token" element={<AcceptInvitePage />} />
      <Route element={<RequireAuth />}>
        <Route path="/" element={<HomeRedirect />} />
        <Route path="/o/:orgId" element={<OrgLayout />}>
          <Route index element={<Navigate to="stores" replace />} />
          <Route path="stores" element={<StoresPage />} />
          <Route path="stores/:storeId" element={<OverviewPage />} />
          <Route path="stores/:storeId/orders" element={<OrdersPage />} />
          <Route path="stores/:storeId/orders/:orderId" element={<OrderPage />} />
          <Route path="stores/:storeId/api-keys" element={<ApiKeysPage />} />
          <Route path="stores/:storeId/sla" element={<SlaSettingsPage />} />
          <Route path="stores/:storeId/alerts" element={<AlertSettingsPage />} />
          <Route path="stores/:storeId/rejected-events" element={<RejectedEventsPage />} />
          <Route path="invites" element={<InvitesPage />} />
        </Route>
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
