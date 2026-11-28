import { Route, Routes } from "react-router";
import { RequireAuth } from "./auth/RequireAuth";
import { ForgotPasswordPage } from "./pages/ForgotPasswordPage";
import { HomeRedirect } from "./pages/HomeRedirect";
import { InvitePlaceholder } from "./pages/InvitePlaceholder";
import { LoginPage } from "./pages/LoginPage";
import { OrgPlaceholder } from "./pages/OrgPlaceholder";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password/:uid/:token" element={<ResetPasswordPage />} />
      <Route path="/invite/:token" element={<InvitePlaceholder />} />
      <Route element={<RequireAuth />}>
        <Route path="/" element={<HomeRedirect />} />
        <Route path="/o/:orgId/*" element={<OrgPlaceholder />} />
      </Route>
    </Routes>
  );
}
