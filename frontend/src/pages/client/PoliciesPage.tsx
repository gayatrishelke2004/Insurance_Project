import { Link } from "react-router-dom";
import { api } from "../../api/client";
import { Alert, ErrorAlert, Loading, PageTitle, StatusBadge, useAsync } from "../../components/ui";
import { COVERAGE_LABELS, formatDate, illustrativeMoney } from "../../lib/format";

export function PoliciesPage() {
  const { data, error, loading } = useAsync(() => api.policies(), []);
  return (
    <>
      <PageTitle>My policies</PageTitle>
      <ErrorAlert error={error} />
      {loading && <Loading />}
      {data && data.length === 0 && <p>No policies yet. A demo policy is issued after approval and a successful sandbox payment.</p>}
      {data?.map((p) => (
        <article key={p.id} className="card" aria-labelledby={`pol-${p.id}`}>
          <h2 id={`pol-${p.id}`} className="h3">{p.plan_name} — {p.policy_number}</h2>
          <p><StatusBadge status={p.status} /></p>
          <dl className="facts">
            <div><dt>Insured (synthetic)</dt><dd>{p.insured_name}</dd></div>
            <div><dt>Coverage</dt><dd>{COVERAGE_LABELS[p.coverage]}</dd></div>
            <div><dt>Monthly price</dt><dd>{illustrativeMoney(p.monthly_premium)}</dd></div>
            <div><dt>Period</dt><dd>{formatDate(p.effective_date)} – {formatDate(p.end_date)}</dd></div>
          </dl>
          <Alert tone="warning">{p.notice}</Alert>
          <Link className="btn btn-primary" to={`/claims?policy=${p.id}`}>Submit a claim</Link>
        </article>
      ))}
    </>
  );
}
