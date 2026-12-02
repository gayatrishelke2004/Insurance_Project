import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { ErrorAlert, Loading, PageTitle, StatusBadge, useAsync } from "../../components/ui";
import { COVERAGE_LABELS, formatDate, illustrativeMoney, statusLabel } from "../../lib/format";

const FILTERS = ["", "SUBMITTED", "UNDER_REVIEW", "INFO_REQUESTED", "APPROVED", "DECLINED", "ISSUED"];

export function StaffApplicationsPage() {
  const { user } = useAuth();
  const { data, error, loading } = useAsync(() => api.applications(), []);
  const [filter, setFilter] = useState("");
  const rows = (data ?? []).filter((a) => !filter || a.status === filter);
  return (
    <>
      <PageTitle subtitle={user?.role === "admin" ? "All regions." : `Applications in the ${user?.region} region.`}>Applications</PageTitle>
      <label htmlFor="status-filter">Filter by status </label>
      <select id="status-filter" value={filter} onChange={(e) => setFilter(e.target.value)}>
        {FILTERS.map((f) => <option key={f} value={f}>{f ? statusLabel(f) : "All statuses"}</option>)}
      </select>
      <ErrorAlert error={error} />
      {loading && <Loading />}
      {data && (
        <div className="table-scroll">
          <table>
            <caption className="sr-only">Applications you are permitted to see</caption>
            <thead>
              <tr><th scope="col">#</th><th scope="col">Applicant (synthetic)</th><th scope="col">Plan</th><th scope="col">Coverage</th><th scope="col">Monthly premium</th><th scope="col">Region</th><th scope="col">Submitted</th><th scope="col">Status</th></tr>
            </thead>
            <tbody>
              {rows.map((a) => (
                <tr key={a.id}>
                  <td><Link to={`/staff/applications/${a.id}`}>#{a.id}</Link></td>
                  <td>{a.applicant_full_name}</td>
                  <td>{a.plan_name}</td>
                  <td>{COVERAGE_LABELS[a.coverage] ?? a.coverage}</td>
                  <td>{illustrativeMoney(a.monthly_premium)}</td>
                  <td>{a.region}</td>
                  <td>{formatDate(a.created_at)}</td>
                  <td><StatusBadge status={a.status} /></td>
                </tr>
              ))}
              {rows.length === 0 && <tr><td colSpan={8} className="muted">No applications.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
