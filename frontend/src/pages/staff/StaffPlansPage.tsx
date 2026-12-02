import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import type { Plan, PlanInput } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Alert, ErrorAlert, Field, Loading, PageTitle, useAsync } from "../../components/ui";
import { illustrativeMoney, plainMoney } from "../../lib/format";
import { PremiumCalculator, RatingFactorsPanel } from "./PricingPanels";

const EMPTY: PlanInput = {
  code: "", name: "", tier: "SILVER", summary: "", deductible: 2000, out_of_pocket_max: 6000,
  coinsurance_pct: 25, primary_care_copay: 25, benefits: [], base_monthly_rate: "200.00",
};

function PlanForm({ initial, onSave, onCancel }: { initial: PlanInput; onSave: (p: PlanInput) => Promise<void>; onCancel?: () => void }) {
  const [p, setP] = useState<PlanInput>(initial);
  const [benefits, setBenefits] = useState(initial.benefits.join(", "));
  const [error, setError] = useState<unknown>(null);
  const num = (k: keyof PlanInput) => (e: { target: { value: string } }) => setP({ ...p, [k]: Number(e.target.value) });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await onSave({ ...p, benefits: benefits.split(",").map((b) => b.trim()).filter(Boolean) });
    } catch (err) {
      setError(err);
    }
  }

  return (
    <form onSubmit={submit} className="card">
      <ErrorAlert error={error} />
      <div className="grid-2">
        <Field label="Code" hint="Uppercase letters, digits and dashes, e.g. DEMO-PLATINUM">
          {(a) => <input {...a} required value={p.code} onChange={(e) => setP({ ...p, code: e.target.value.toUpperCase() })} />}
        </Field>
        <Field label="Name">{(a) => <input {...a} required value={p.name} onChange={(e) => setP({ ...p, name: e.target.value })} />}</Field>
        <Field label="Tier">
          {(a) => (
            <select {...a} value={p.tier} onChange={(e) => setP({ ...p, tier: e.target.value as PlanInput["tier"] })}>
              <option>BRONZE</option><option>SILVER</option><option>GOLD</option>
            </select>
          )}
        </Field>
        <Field label="Illustrative base monthly rate (test USD)">
          {(a) => <input {...a} type="number" min="1" step="0.01" required value={p.base_monthly_rate} onChange={(e) => setP({ ...p, base_monthly_rate: e.target.value })} />}
        </Field>
        <Field label="Deductible">{(a) => <input {...a} type="number" min="0" value={p.deductible} onChange={num("deductible")} />}</Field>
        <Field label="Out-of-pocket max">{(a) => <input {...a} type="number" min="0" value={p.out_of_pocket_max} onChange={num("out_of_pocket_max")} />}</Field>
        <Field label="Coinsurance %">{(a) => <input {...a} type="number" min="0" max="100" value={p.coinsurance_pct} onChange={num("coinsurance_pct")} />}</Field>
        <Field label="Primary care copay">{(a) => <input {...a} type="number" min="0" value={p.primary_care_copay} onChange={num("primary_care_copay")} />}</Field>
      </div>
      <Field label="Summary">{(a) => <textarea {...a} rows={2} value={p.summary} onChange={(e) => setP({ ...p, summary: e.target.value })} />}</Field>
      <Field label="Benefits" hint="Comma-separated">{(a) => <input {...a} value={benefits} onChange={(e) => setBenefits(e.target.value)} />}</Field>
      <div className="card-actions">
        <button className="btn btn-primary">Save synthetic plan</button>
        {onCancel && <button type="button" className="btn btn-secondary" onClick={onCancel}>Cancel</button>}
      </div>
    </form>
  );
}

export function StaffPlansPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const { data, error, loading, reload } = useAsync(() => api.plans(true), []);
  const [editing, setEditing] = useState<Plan | "new" | null>(null);
  const [actionError, setActionError] = useState<unknown>(null);
  const [factorsVersion, setFactorsVersion] = useState(0);

  const toInput = (pl: Plan): PlanInput => {
    const { id: _id, active: _a, illustrative_note: _n, ...rest } = pl;
    return rest;
  };

  return (
    <>
      <PageTitle subtitle="Synthetic plans, illustrative rating factors and a premium calculator. All prices are test values.">
        Plans &amp; pricing
      </PageTitle>
      {!isAdmin && <Alert tone="info">You can view plans and pricing. Only admins can add, edit or retire plans and change rating factors.</Alert>}

      <section aria-labelledby="plans-title">
        <h2 id="plans-title" className="h3">Plans</h2>
        <ErrorAlert error={error || actionError} />
        {loading && <Loading />}
        {isAdmin && editing === null && <button className="btn btn-primary" onClick={() => setEditing("new")}>Add synthetic plan</button>}
        {isAdmin && editing !== null && (
          <PlanForm
            key={editing === "new" ? "new" : editing.id}
            initial={editing === "new" ? EMPTY : toInput(editing)}
            onCancel={() => setEditing(null)}
            onSave={async (p) => {
              if (editing === "new") await api.createPlan(p);
              else await api.updatePlan(editing.id, p);
              setEditing(null);
              reload();
              setFactorsVersion((v) => v + 1);
            }}
          />
        )}
        <div className="table-scroll">
          <table>
            <caption className="sr-only">Plans with illustrative pricing</caption>
            <thead>
              <tr>
                <th scope="col">Plan</th><th scope="col">Tier</th><th scope="col">Base monthly rate</th><th scope="col">Deductible</th>
                <th scope="col">Out-of-pocket max</th><th scope="col">Coinsurance</th><th scope="col">Primary care copay</th>
                <th scope="col">State</th>{isAdmin && <th scope="col">Actions</th>}
              </tr>
            </thead>
            <tbody>
              {data?.map((pl) => (
                <tr key={pl.id}>
                  <th scope="row">{pl.name}<br /><span className="muted small">{pl.code}</span></th>
                  <td>{pl.tier}</td>
                  <td>{illustrativeMoney(pl.base_monthly_rate)}</td>
                  <td>{plainMoney(pl.deductible)}</td>
                  <td>{plainMoney(pl.out_of_pocket_max)}</td>
                  <td>{pl.coinsurance_pct}%</td>
                  <td>{plainMoney(pl.primary_care_copay)}</td>
                  <td>{pl.active ? "Active" : "Retired"}</td>
                  {isAdmin && (
                    <td>
                      <button className="btn btn-link" onClick={() => setEditing(pl)} aria-label={`Edit ${pl.name}`}>Edit</button>
                      {pl.active && (
                        <button
                          className="btn btn-link danger"
                          aria-label={`Retire ${pl.name}`}
                          onClick={async () => {
                            setActionError(null);
                            try {
                              await api.retirePlan(pl.id);
                              reload();
                              setFactorsVersion((v) => v + 1);
                            } catch (err) {
                              setActionError(err);
                            }
                          }}
                        >
                          Retire
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted">Retired plans stay listed here but can't be quoted.</p>
      </section>

      <RatingFactorsPanel canEdit={isAdmin} onSaved={() => setFactorsVersion((v) => v + 1)} />
      <PremiumCalculator refreshKey={factorsVersion} />
    </>
  );
}
