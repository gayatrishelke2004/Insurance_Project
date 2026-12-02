import { Navigate, Route, Routes } from "react-router-dom";
import { ClientLayout, RequireRole, StaffLayout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { ApplicationDetailPage, ApplicationsPage } from "./pages/client/ApplicationsPage";
import { ApplyPage } from "./pages/client/ApplyPage";
import { ClaimsPage } from "./pages/client/ClaimsPage";
import { ComparePage } from "./pages/client/ComparePage";
import { PaymentPage } from "./pages/client/PaymentPage";
import { PlansPage } from "./pages/client/PlansPage";
import { PoliciesPage } from "./pages/client/PoliciesPage";
import { QuotePage } from "./pages/client/QuotePage";
import { RegisterPage } from "./pages/client/RegisterPage";
import { StaffApplicationsPage } from "./pages/staff/StaffApplicationsPage";
import { StaffClaimsPage } from "./pages/staff/StaffClaimsPage";
import { StaffPlansPage } from "./pages/staff/StaffPlansPage";
import { StaffPoliciesPage } from "./pages/staff/StaffPoliciesPage";
import { StaffReviewPage } from "./pages/staff/StaffReviewPage";

const client = (el: JSX.Element) => <RequireRole roles={["client"]} loginPath="/login">{el}</RequireRole>;
const staff = (el: JSX.Element) => <RequireRole roles={["agent", "admin"]} loginPath="/staff/login">{el}</RequireRole>;

export default function App() {
  return (
    <Routes>
      <Route element={<ClientLayout />}>
        <Route index element={<PlansPage />} />
        <Route path="compare" element={<ComparePage />} />
        <Route path="quote" element={<QuotePage />} />
        <Route path="login" element={<LoginPage mode="client" />} />
        <Route path="register" element={<RegisterPage />} />
        <Route path="apply/:quoteId" element={client(<ApplyPage />)} />
        <Route path="applications" element={client(<ApplicationsPage />)} />
        <Route path="applications/:id" element={client(<ApplicationDetailPage />)} />
        <Route path="applications/:id/pay" element={client(<PaymentPage />)} />
        <Route path="policies" element={client(<PoliciesPage />)} />
        <Route path="claims" element={client(<ClaimsPage />)} />
      </Route>
      <Route path="staff" element={<StaffLayout />}>
        <Route path="login" element={<LoginPage mode="staff" />} />
        <Route index element={staff(<StaffApplicationsPage />)} />
        <Route path="applications/:id" element={staff(<StaffReviewPage />)} />
        <Route path="policies" element={staff(<StaffPoliciesPage />)} />
        <Route path="claims" element={staff(<StaffClaimsPage />)} />
        <Route path="plans" element={staff(<StaffPlansPage />)} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
