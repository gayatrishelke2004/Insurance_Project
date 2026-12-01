import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../../api/client";
import { Alert, ErrorAlert, Field, Loading, PageTitle, StatusBadge, Timeline, useAsync } from "../../components/ui";
import { formatDate, plainMoney } from "../../lib/format";

const today = () => new Date().toISOString().slice(0, 10);

export function ClaimsPage() {
  const [params] = useSearchParams();
  const policies = useAsync(() => api.policies(), []);
  const claims = useAsync(() => api.claims(), []);
  const [form, setForm] = useState({
    policy_id: params.get("policy") ?? "",
    service_date: today(),
    provider_name: "",
    description: "",
    amount_claimed: "",
    synthetic_data_confirmed: false,
  });
  const [error, setError] = useState<unknown>(null);
  const [submitted, setSubmitted] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const active = policies.data?.filter((p) => p.status === "ACTIVE") ?? [];

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setSubmitted(null);
    try {
      const c = await api.submitClaim({ ...form, policy_id: Number(form.policy_id) });
      setSubmitted(c.claim_number);
      setForm({ ...form, provider_name: "", description: "", amount_claimed: "", synthetic_data_confirmed: false });
      claims.reload();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageTitle subtitle="Synthetic claims only. Staff update statuses manually as demo actions; nothing is decided automatically.">
        My claims
      </PageTitle>
      <div className="two-col">
        <section className="card" aria-labelledby="new-claim">
          <h2 id="new-claim" className="h3">Submit a claim</h2>
          {policies.loading && <Loading />}
          {policies.data && active.length === 0 && <p>You need an active demo policy before you can submit a claim.</p>}
          {submitted && <Alert tone="success" title="Claim submitted">Reference {submitted}. Track it in the list.</Alert>}
          {active.length > 0 && (
            <form onSubmit={submit}>
              <ErrorAlert error={error} />
              <Field label="Policy">
                {(p) => (
                  <select {...p} required value={form.policy_id} onChange={(e) => setForm({ ...form, policy_id: e.target.value })}>
                    <option value="" disabled>Choose a policy</option>
                    {active.map((pol) => <option key={pol.id} value={pol.id}>{pol.policy_number} – {pol.plan_name}</option>)}
                  </select>
                )}
              </Field>
              <Field label="Date of service" hint="Within your policy period, not in the future.">
                {(p) => <input {...p} type="date" max={today()} required value={form.service_date} onChange={(e) => setForm({ ...form, service_date: e.target.value })} />}
              </Field>
              <Field label="Provider name (synthetic)">
                {(p) => <input {...p} required value={form.provider_name} onChange={(e) => setForm({ ...form, provider_name: e.target.value })} />}
              </Field>
              <Field label="Short description (synthetic)" hint="e.g. “Routine check-up”. Do not include real health details.">
                {(p) => <textarea {...p} required rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />}
              </Field>
              <Field label="Amount (test USD)">
                {(p) => <input {...p} type="number" min="0.01" step="0.01" inputMode="decimal" required value={form.amount_claimed} onChange={(e) => setForm({ ...form, amount_claimed: e.target.value })} />}
              </Field>
              <label className="checkbox">
                <input type="checkbox" checked={form.synthetic_data_confirmed} onChange={(e) => setForm({ ...form, synthetic_data_confirmed: e.target.checked })} />{" "}
                I confirm this claim is made up for the demo.
              </label>
              <button className="btn btn-primary" disabled={busy}>{busy ? "Submitting…" : "Submit claim"}</button>
            </form>
          )}
        </section>
        <section aria-labelledby="claim-list">
          <h2 id="claim-list" className="h3">Your claims</h2>
          <ErrorAlert error={claims.error} />
          {claims.loading && <Loading />}
          {claims.data?.length === 0 && <p className="muted">No claims yet.</p>}
          <ul className="list">
            {claims.data?.map((c) => (
              <li key={c.id} className="card">
                <p>
                  <strong>{c.claim_number}</strong> · {c.provider_name} · {formatDate(c.service_date)} · {plainMoney(c.amount_claimed)}
                </p>
                <p><StatusBadge status={c.status} /></p>
                <details>
                  <summary>Status history</summary>
                  <Timeline items={c.history} />
                </details>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}
