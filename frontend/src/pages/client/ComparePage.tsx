import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../api/client";
import type { Plan } from "../../api/types";
import { Alert, ErrorAlert, Loading, PageTitle, useAsync } from "../../components/ui";
import { illustrativeMoney, plainMoney } from "../../lib/format";

export const COMPARE_ROWS: { label: string; render: (p: Plan) => string }[] = [
  { label: "Tier", render: (p) => p.tier },
  { label: "Starting monthly price", render: (p) => illustrativeMoney(p.base_monthly_rate) },
  { label: "Deductible", render: (p) => plainMoney(p.deductible) },
  { label: "Out-of-pocket maximum", render: (p) => plainMoney(p.out_of_pocket_max) },
  { label: "Coinsurance (you pay)", render: (p) => `${p.coinsurance_pct}%` },
  { label: "Primary care copay", render: (p) => plainMoney(p.primary_care_copay) },
  { label: "Included benefits", render: (p) => p.benefits.join(", ") },
];

export function CompareTable({ plans }: { plans: Plan[] }) {
  return (
    <div className="table-scroll" tabIndex={0} aria-label="Plan comparison table, scrollable">
      <table className="compare">
        <caption className="sr-only">Side-by-side comparison of selected synthetic plans</caption>
        <thead>
          <tr>
            <td />
            {plans.map((p) => <th scope="col" key={p.id}>{p.name}</th>)}
          </tr>
        </thead>
        <tbody>
          {COMPARE_ROWS.map((row) => (
            <tr key={row.label}>
              <th scope="row">{row.label}</th>
              {plans.map((p) => <td key={p.id}>{row.render(p)}</td>)}
            </tr>
          ))}
          <tr>
            <th scope="row"><span className="sr-only">Actions</span></th>
            {plans.map((p) => (
              <td key={p.id}>
                <Link className="btn btn-primary" to={`/quote?plan=${p.id}`} aria-label={`Get a quote for ${p.name}`}>Get a quote</Link>
              </td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  );
}

export function ComparePage() {
  const [params] = useSearchParams();
  const ids = (params.get("ids") ?? "").split(",").map(Number).filter(Boolean);
  const { data, error, loading } = useAsync(() => api.plans(), []);
  const plans = (data ?? []).filter((p) => ids.includes(p.id));
  return (
    <>
      <PageTitle subtitle="Lower deductible usually means a higher monthly price. All numbers are illustrative.">Compare plans</PageTitle>
      <p><Link to="/">← Back to all plans</Link></p>
      <ErrorAlert error={error} />
      {loading && <Loading />}
      {data && plans.length < 2 && <Alert tone="warning">Pick at least two plans to compare.</Alert>}
      {plans.length >= 2 && <CompareTable plans={plans} />}
    </>
  );
}
