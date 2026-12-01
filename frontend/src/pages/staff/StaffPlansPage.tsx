import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import type { Plan, PlanInput } from "../../api/types";
import { Alert, ErrorAlert, Field, Loading, PageTitle, useAsync } from "../../components/ui";
import { illustrativeMoney } from "../../lib/format";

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
  const { data, error, loading, reload } = useAsync(() => api.plans(true), []);
  const [editing, setEditing] = useState<Plan | "new" | null>(null);
  const [actionError, setActionError] = useState<unknown>(null);

  const toInput = (pl: Plan): PlanInput => {
    const { id: _id, active: _a, illustrative_note: _n, ...rest } = pl;
    return rest;
  };

  return (
    <>
      <PageTitle subtitle="Synthetic plans only. Rates are illustrative test values.">Manage plans</PageTitle>
      <ErrorAlert error={error || actionError} />
      {loading && <Loading />}
      {editing === null && <button className="btn btn-primary" onClick={() => setEditing("new")}>Add synthetic plan</button>}
      {editing !== null && (
        <PlanForm
          key={editing === "new" ? "new" : editing.id}
          initial={editing === "new" ? EMPTY : toInput(editing)}
          onCancel={() => setEditing(null)}
          onSave={async (p) => {
            if (editing === "new") await api.createPlan(p);
            else await api.updatePlan(editing.id, p);
            setEditing(null);
            reload();
          }}
        />
      )}
      <Alert tone="info">Retired plans stay visible here but can't be quoted.</Alert>
      <div className="table-scroll">
        <table>
          <caption className="sr-only">Plans</caption>
          <thead><tr><th scope="col">Code</th><th scope="col">Name</th><th scope="col">Tier</th><th scope="col">Base rate</th><th scope="col">State</th><th scope="col">Actions</th></tr></thead>
          <tbody>
            {data?.map((pl) => (
              <tr key={pl.id}>
                <td>{pl.code}</td><td>{pl.name}</td><td>{pl.tier}</td><td>{illustrativeMoney(pl.base_monthly_rate)}</td>
                <td>{pl.active ? "Active" : "Retired"}</td>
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
                        } catch (err) {
                          setActionError(err);
                        }
                      }}
                    >
                      Retire
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
