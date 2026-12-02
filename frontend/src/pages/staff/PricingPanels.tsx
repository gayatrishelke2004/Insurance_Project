import { useEffect, useState, type FormEvent } from "react";
import { api } from "../../api/client";
import type { PremiumPreview, RatingFactor } from "../../api/types";
import { Alert, ErrorAlert, Field, Loading, useAsync } from "../../components/ui";
import { COVERAGE_LABELS, formatDateTime, illustrativeMoney, REGIONS } from "../../lib/format";

const CATEGORY_TITLES: Record<RatingFactor["category"], string> = {
  AGE_BAND: "Age band factors",
  COVERAGE: "Coverage factors",
  REGION: "Region factors",
};
const CATEGORIES: RatingFactor["category"][] = ["AGE_BAND", "COVERAGE", "REGION"];
const MIN_FACTOR = 0.1;
const MAX_FACTOR = 5;

export function validateFactor(value: string): string | undefined {
  if (value.trim() === "") return "Enter a factor";
  const n = Number(value);
  if (Number.isNaN(n)) return "Must be a number";
  if (n < MIN_FACTOR || n > MAX_FACTOR) return `Must be between ${MIN_FACTOR} and ${MAX_FACTOR}`;
  if (!/^\d+(\.\d{1,3})?$/.test(value.trim())) return "Up to 3 decimal places";
  return undefined;
}

/** Admins edit factor values; everyone else sees them read-only. */
export function RatingFactorsPanel({ canEdit, onSaved }: { canEdit: boolean; onSaved?: () => void }) {
  const { data, error, loading, setData } = useAsync(() => api.ratingFactors(), []);
  const [draft, setDraft] = useState<Record<number, string>>({});
  const [ack, setAck] = useState(false);
  const [saveError, setSaveError] = useState<unknown>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (data) setDraft(Object.fromEntries(data.map((f) => [f.id, Number(f.factor).toString()])));
  }, [data]);

  const changed = (data ?? []).filter((f) => draft[f.id] !== undefined && Number(draft[f.id]) !== Number(f.factor));
  const errors = Object.fromEntries((data ?? []).map((f) => [f.id, draft[f.id] !== undefined ? validateFactor(draft[f.id]) : undefined]));
  const hasErrors = Object.values(errors).some(Boolean);

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!changed.length || hasErrors || !ack) return;
    setBusy(true);
    setSaveError(null);
    setSaved(false);
    try {
      setData(await api.updateRatingFactors(changed.map((f) => ({ id: f.id, factor: draft[f.id].trim() }))));
      setSaved(true);
      setAck(false);
      onSaved?.();
    } catch (err) {
      setSaveError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" aria-labelledby="factors-title">
      <h2 id="factors-title" className="h3">Premium rating factors (illustrative)</h2>
      <p className="muted">
        Monthly premium = plan base rate × age factor × coverage factor × region factor. These are invented test values, not actuarial rates.
        {!canEdit && " Only admins can change them."}
      </p>
      <ErrorAlert error={error || saveError} />
      {loading && <Loading />}
      {saved && <Alert tone="success" title="Factors saved">New quotes use the updated factors. Existing quotes and policies keep their price.</Alert>}
      {data && (
        <form onSubmit={save}>
          <div className="factor-grid">
            {CATEGORIES.map((cat) => (
              <fieldset key={cat} className="factor-group">
                <legend>{CATEGORY_TITLES[cat]}</legend>
                <table>
                  <thead>
                    <tr><th scope="col">{cat === "AGE_BAND" ? "Ages" : "Option"}</th><th scope="col">Factor</th></tr>
                  </thead>
                  <tbody>
                    {data.filter((f) => f.category === cat).map((f) => (
                      <tr key={f.id}>
                        <th scope="row">
                          {f.label}
                          {f.updated_at && <span className="muted small"> · changed {formatDateTime(f.updated_at)}</span>}
                        </th>
                        <td>
                          {canEdit ? (
                            <>
                              <input
                                aria-label={`${CATEGORY_TITLES[cat]}: ${f.label}`}
                                className="factor-input"
                                inputMode="decimal"
                                value={draft[f.id] ?? ""}
                                aria-invalid={errors[f.id] ? true : undefined}
                                aria-describedby={errors[f.id] ? `ferr-${f.id}` : undefined}
                                onChange={(e) => setDraft({ ...draft, [f.id]: e.target.value })}
                              />
                              {errors[f.id] && <p id={`ferr-${f.id}`} className="field-error">{errors[f.id]}</p>}
                            </>
                          ) : (
                            <span>× {Number(f.factor).toFixed(2)}</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </fieldset>
            ))}
          </div>
          {canEdit && (
            <>
              <label className="checkbox">
                <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} /> I understand these are illustrative test
                values, not real insurance pricing.
              </label>
              <div className="card-actions">
                <button className="btn btn-primary" disabled={busy || !changed.length || hasErrors || !ack}>
                  {busy ? "Saving…" : changed.length ? `Save ${changed.length} change${changed.length === 1 ? "" : "s"}` : "No changes to save"}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={!changed.length}
                  onClick={() => setDraft(Object.fromEntries(data.map((f) => [f.id, Number(f.factor).toString()])))}
                >
                  Discard changes
                </button>
              </div>
            </>
          )}
        </form>
      )}
    </section>
  );
}

/** Staff calculator: illustrative premium of every active plan for one applicant profile. Nothing is saved. */
export function PremiumCalculator({ refreshKey = 0 }: { refreshKey?: number }) {
  const [form, setForm] = useState({ age: "35", coverage: "INDIVIDUAL", region: "NORTH" });
  const [rows, setRows] = useState<PremiumPreview[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function calculate(e?: FormEvent) {
    e?.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setRows(await api.premiumPreview({ age: Number(form.age), coverage: form.coverage, region: form.region }));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  // Recalculate after factors change so the table never shows stale numbers.
  useEffect(() => {
    if (rows) calculate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshKey]);

  return (
    <section className="card" aria-labelledby="calc-title">
      <h2 id="calc-title" className="h3">Premium calculator (illustrative)</h2>
      <p className="muted">Compare what each active plan would cost for one profile. Nothing is saved and no quote is created.</p>
      <form className="calc-form" onSubmit={calculate}>
        <Field label="Age">
          {(p) => <input {...p} type="number" min={18} max={64} required value={form.age} onChange={(e) => setForm({ ...form, age: e.target.value })} />}
        </Field>
        <Field label="Coverage">
          {(p) => (
            <select {...p} value={form.coverage} onChange={(e) => setForm({ ...form, coverage: e.target.value })}>
              {Object.entries(COVERAGE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          )}
        </Field>
        <Field label="Region">
          {(p) => (
            <select {...p} value={form.region} onChange={(e) => setForm({ ...form, region: e.target.value })}>
              {REGIONS.map((r) => <option key={r}>{r}</option>)}
            </select>
          )}
        </Field>
        <button className="btn btn-primary" disabled={busy}>{busy ? "Calculating…" : "Calculate"}</button>
      </form>
      <ErrorAlert error={error} />
      {rows && (
        <div className="table-scroll" aria-live="polite">
          <table>
            <caption className="sr-only">Illustrative premiums per plan</caption>
            <thead>
              <tr>
                <th scope="col">Plan</th><th scope="col">Base rate</th><th scope="col">Age ×</th><th scope="col">Coverage ×</th>
                <th scope="col">Region ×</th><th scope="col">Monthly premium</th><th scope="col">Annual premium</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.plan_id}>
                  <th scope="row">{r.plan_name}</th>
                  <td>{illustrativeMoney(r.breakdown.base_monthly_rate)}</td>
                  <td>{r.breakdown.age_factor}</td>
                  <td>{r.breakdown.coverage_factor}</td>
                  <td>{r.breakdown.region_factor}</td>
                  <td><strong>{illustrativeMoney(r.monthly_premium)}</strong></td>
                  <td>{illustrativeMoney(r.annual_premium)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
