import { useState } from "react";
import { api } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import { Alert, ErrorAlert, Loading, PageTitle, StatusBadge, useAsync } from "../../components/ui";
import { COVERAGE_LABELS, formatDate, illustrativeMoney } from "../../lib/format";

export function StaffPoliciesPage() {
  const { user } = useAuth();
  const { data, error, loading } = useAsync(() => api.policies(), []);
  const [search, setSearch] = useState("");
  const [plan, setPlan] = useState("");
  const plans = Array.from(new Set((data ?? []).map((p) => p.plan_name))).sort();
  const q = search.trim().toLowerCase();
  const rows = (data ?? []).filter(
    (p) => (!plan || p.plan_name === plan) && (!q || p.policy_number.toLowerCase().includes(q) || p.insured_name.toLowerCase().includes(q)),
  );
  const monthlyTotal = rows.reduce((sum, p) => sum + Number(p.monthly_premium), 0);

  return (
    <>
      <PageTitle subtitle={user?.role === "admin" ? "Issued demo policies in all regions." : `Issued demo policies in the ${user?.region} region.`}>
        Policies
      </PageTitle>
      <Alert tone="warning">Demo policies are synthetic and provide no real coverage. Premiums are illustrative test values.</Alert>
      <div className="filters">
        <div>
          <label htmlFor="pol-search">Search policy number or insured name</label>
          <input id="pol-search" type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div>
          <label htmlFor="pol-plan">Plan</label>
          <select id="pol-plan" value={plan} onChange={(e) => setPlan(e.target.value)}>
            <option value="">All plans</option>
            {plans.map((p) => <option key={p}>{p}</option>)}
          </select>
        </div>
      </div>
      <ErrorAlert error={error} />
      {loading && <Loading />}
      {data && (
        <>
          <p aria-live="polite">
            {rows.length} {rows.length === 1 ? "policy" : "policies"} · total monthly premium {illustrativeMoney(monthlyTotal)}
          </p>
          <div className="table-scroll">
            <table>
              <caption className="sr-only">Policies you are permitted to see</caption>
              <thead>
                <tr>
                  <th scope="col">Policy number</th>
                  <th scope="col">Insured (synthetic)</th>
                  <th scope="col">Plan</th>
                  <th scope="col">Coverage</th>
                  <th scope="col">Region</th>
                  <th scope="col">Monthly premium</th>
                  <th scope="col">Period</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((p) => (
                  <tr key={p.id}>
                    <td>{p.policy_number}</td>
                    <td>{p.insured_name}</td>
                    <td>{p.plan_name}</td>
                    <td>{COVERAGE_LABELS[p.coverage] ?? p.coverage}</td>
                    <td>{p.region}</td>
                    <td>{illustrativeMoney(p.monthly_premium)}</td>
                    <td>{formatDate(p.effective_date)} – {formatDate(p.end_date)}</td>
                    <td><StatusBadge status={p.status} /></td>
                  </tr>
                ))}
                {rows.length === 0 && <tr><td colSpan={8} className="muted">No policies.</td></tr>}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
