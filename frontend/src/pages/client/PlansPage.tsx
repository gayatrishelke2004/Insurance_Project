import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../../api/client";
import type { Plan } from "../../api/types";
import { Alert, ErrorAlert, Loading, PageTitle, useAsync } from "../../components/ui";
import { illustrativeMoney, plainMoney } from "../../lib/format";

export function PlansPage() {
  const { data: plans, error, loading } = useAsync(() => api.plans(), []);
  const [selected, setSelected] = useState<number[]>([]);
  const navigate = useNavigate();

  const toggle = (id: number) =>
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : s.length < 3 ? [...s, id] : s));

  return (
    <>
      <PageTitle subtitle="Synthetic plans with illustrative prices, for demonstration only.">Browse health plans</PageTitle>
      <ErrorAlert error={error} />
      {loading && <Loading label="Loading plans…" />}
      {plans && (
        <>
          <div className="compare-bar" role="region" aria-label="Compare plans">
            <p aria-live="polite">
              {selected.length === 0 ? "Select 2 or 3 plans to compare side by side." : `${selected.length} selected for comparison.`}
            </p>
            <button
              className="btn btn-secondary"
              disabled={selected.length < 2}
              onClick={() => navigate(`/compare?ids=${selected.join(",")}`)}
            >
              Compare selected
            </button>
          </div>
          <ul className="plan-grid">
            {plans.map((p) => (
              <PlanCard key={p.id} plan={p} checked={selected.includes(p.id)} onToggle={() => toggle(p.id)} disableCheck={!selected.includes(p.id) && selected.length >= 3} />
            ))}
          </ul>
          <Alert tone="info">{plans[0]?.illustrative_note}</Alert>
        </>
      )}
    </>
  );
}

function PlanCard({ plan, checked, onToggle, disableCheck }: { plan: Plan; checked: boolean; onToggle: () => void; disableCheck: boolean }) {
  const titleId = `plan-${plan.id}-title`;
  return (
    <li className={`card plan-card tier-${plan.tier.toLowerCase()}`} aria-labelledby={titleId}>
      <p className="tier-label">{plan.tier}</p>
      <h2 id={titleId} className="h3">{plan.name}</h2>
      <p>{plan.summary}</p>
      <dl className="facts">
        <div><dt>From</dt><dd>{illustrativeMoney(plan.base_monthly_rate)} / month</dd></div>
        <div><dt>Deductible</dt><dd>{plainMoney(plan.deductible)}</dd></div>
        <div><dt>Out-of-pocket max</dt><dd>{plainMoney(plan.out_of_pocket_max)}</dd></div>
        <div><dt>Primary care visit</dt><dd>{plainMoney(plan.primary_care_copay)} copay</dd></div>
      </dl>
      <div className="card-actions">
        <label className="checkbox">
          <input type="checkbox" checked={checked} onChange={onToggle} disabled={disableCheck} /> Compare
        </label>
        <Link className="btn btn-primary" to={`/quote?plan=${plan.id}`} aria-label={`Get an illustrative quote for ${plan.name}`}>
          Get a quote
        </Link>
      </div>
    </li>
  );
}
