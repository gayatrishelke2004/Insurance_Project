import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../../api/client";
import type { Plan } from "../../api/types";
import { Alert, ErrorAlert, Loading, PageTitle, useAsync } from "../../components/ui";
import { illustrativeMoney, plainMoney } from "../../lib/format";

export function PlansPage() {
  const { data: plans, error, loading } = useAsync(() => api.plans(), []);
  const [selected, setSelected] = useState<number[]>([]);
  const [search, setSearch] = useState("");
  const [tier, setTier] = useState("ALL");
  const [sort, setSort] = useState("featured");
  const navigate = useNavigate();

  const toggle = (id: number) =>
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : s.length < 3 ? [...s, id] : s));

  const visiblePlans = (plans ?? [])
    .filter((plan) => {
      const matchesTier = tier === "ALL" || plan.tier === tier;
      const searchable = [plan.name, plan.summary, plan.tier, ...plan.benefits].join(" ").toLowerCase();
      return matchesTier && searchable.includes(search.trim().toLowerCase());
    })
    .sort((a, b) => {
      if (sort === "price-low") return Number(a.base_monthly_rate) - Number(b.base_monthly_rate);
      if (sort === "price-high") return Number(b.base_monthly_rate) - Number(a.base_monthly_rate);
      return 0;
    });

  const clearFilters = () => {
    setSearch("");
    setTier("ALL");
    setSort("featured");
  };

  return (
    <>
      <section className="hero">
        <div className="hero-copy">
          <span className="eyebrow">HEALTH COVERAGE, MADE CLEAR</span>
          <h1>Find a plan that fits your life.</h1>
          <p>Compare benefits, estimated costs and coverage options—all in one simple place.</p>
          <a className="btn btn-primary hero-action" href="#plan-list">Explore plans</a>
        </div>
        <div className="hero-visual" aria-hidden="true">
          <div className="hero-orbit orbit-one"></div>
          <div className="hero-orbit orbit-two"></div>
          <div className="hero-shield">
            <svg viewBox="0 0 48 48"><path d="M24 5 38 10v10c0 10-5.8 17.2-14 21-8.2-3.8-14-11-14-21V10l14-5Zm0 8v18m-9-9h18"/></svg>
          </div>
        </div>
      </section>
      <section className="trust-strip" aria-label="Plan benefits">
        <div><span className="trust-icon">✓</span><span><strong>Clear plan details</strong><small>Know what you are comparing</small></span></div>
        <div><span className="trust-icon">✓</span><span><strong>Easy comparison</strong><small>Select up to three plans</small></span></div>
        <div><span className="trust-icon">✓</span><span><strong>Guided experience</strong><small>From quote to coverage</small></span></div>
      </section>
      <div id="plan-list">
      <PageTitle subtitle="Synthetic plans with illustrative prices, for demonstration only.">Explore our plans</PageTitle>
      <ErrorAlert error={error} />
      {loading && <Loading label="Loading plans…" />}
      {plans && (
        <>
          <section className="plan-controls" aria-label="Find a plan">
            <div className="field">
              <label htmlFor="plan-search">Search plans</label>
              <input
                id="plan-search"
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Try a benefit or plan name"
              />
            </div>
            <div className="field">
              <label htmlFor="plan-tier">Coverage tier</label>
              <select id="plan-tier" value={tier} onChange={(event) => setTier(event.target.value)}>
                <option value="ALL">All tiers</option>
                <option value="BRONZE">Bronze</option>
                <option value="SILVER">Silver</option>
                <option value="GOLD">Gold</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="plan-sort">Sort by</label>
              <select id="plan-sort" value={sort} onChange={(event) => setSort(event.target.value)}>
                <option value="featured">Featured</option>
                <option value="price-low">Price: low to high</option>
                <option value="price-high">Price: high to low</option>
              </select>
            </div>
          </section>
          <p className="muted" role="status" aria-live="polite">
            Showing {visiblePlans.length} of {plans.length} plans
          </p>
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
          {visiblePlans.length > 0 ? (
            <ul className="plan-grid">
              {visiblePlans.map((p) => (
                <PlanCard key={p.id} plan={p} checked={selected.includes(p.id)} onToggle={() => toggle(p.id)} disableCheck={!selected.includes(p.id) && selected.length >= 3} />
              ))}
            </ul>
          ) : (
            <div className="card plan-empty">
              <h2 className="h3">No plans match those filters</h2>
              <p>Try a different search or choose another tier.</p>
              <button className="btn btn-secondary" onClick={clearFilters}>Clear filters</button>
            </div>
          )}
          {plans.length > 0 && <Alert tone="info">{plans[0].illustrative_note}</Alert>}
        </>
      )}
      </div>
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
      <details className="plan-benefits">
        <summary>Included benefits ({plan.benefits.length})</summary>
        <ul>
          {plan.benefits.map((benefit) => <li key={benefit}>{benefit}</li>)}
        </ul>
      </details>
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
