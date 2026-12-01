import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../../api/client";
import type { Quote } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Alert, ErrorAlert, Field, Loading, PageTitle, useAsync } from "../../components/ui";
import { COVERAGE_LABELS, formatDate, illustrativeMoney, REGIONS } from "../../lib/format";

export function QuotePage() {
  const [params] = useSearchParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const plans = useAsync(() => api.plans(), []);
  const [form, setForm] = useState({
    plan_id: params.get("plan") ?? "",
    age: "35",
    coverage: "INDIVIDUAL",
    region: user?.region ?? "NORTH",
  });
  const [quote, setQuote] = useState<Quote | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setQuote(await api.createQuote({ plan_id: Number(form.plan_id), age: Number(form.age), coverage: form.coverage, region: form.region }));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const applyPath = quote ? `/apply/${quote.id}` : "/";

  return (
    <>
      <PageTitle subtitle="No health questions. Uses only age band, who is covered and region, with invented test factors.">
        Get an illustrative quote
      </PageTitle>
      {plans.loading && <Loading />}
      <div className="two-col">
        <form className="card" onSubmit={submit}>
          <ErrorAlert error={error || plans.error} />
          <Field label="Plan">
            {(p) => (
              <select {...p} required value={form.plan_id} onChange={(e) => setForm({ ...form, plan_id: e.target.value })}>
                <option value="" disabled>Choose a plan</option>
                {plans.data?.map((pl) => <option key={pl.id} value={pl.id}>{pl.name}</option>)}
              </select>
            )}
          </Field>
          <Field label="Age of main applicant" hint="Demo supports ages 18 to 64.">
            {(p) => <input {...p} type="number" inputMode="numeric" min={18} max={64} required value={form.age} onChange={(e) => setForm({ ...form, age: e.target.value })} />}
          </Field>
          <fieldset className="field">
            <legend>Who will be covered?</legend>
            {Object.entries(COVERAGE_LABELS).map(([value, label]) => (
              <label key={value} className="radio">
                <input type="radio" name="coverage" value={value} checked={form.coverage === value} onChange={() => setForm({ ...form, coverage: value })} /> {label}
              </label>
            ))}
          </fieldset>
          <Field label="Region">
            {(p) => (
              <select {...p} value={form.region} onChange={(e) => setForm({ ...form, region: e.target.value })}>
                {REGIONS.map((r) => <option key={r}>{r}</option>)}
              </select>
            )}
          </Field>
          <button className="btn btn-primary" disabled={busy}>{busy ? "Calculating…" : "Show illustrative estimate"}</button>
        </form>

        <section aria-live="polite" aria-labelledby="quote-result">
          {quote && (
            <div className="card quote-result">
              <h2 id="quote-result" className="h3">Your illustrative estimate</h2>
              <p className="big-number">
                {illustrativeMoney(quote.monthly_premium)} <span className="muted">/ month</span>
              </p>
              <Alert tone="warning" title="Not a real price">{quote.disclaimer}</Alert>
              <details>
                <summary>How this estimate was calculated</summary>
                <dl className="facts">
                  {Object.entries(quote.breakdown).map(([k, v]) => (
                    <div key={k}><dt>{k.replace(/_/g, " ")}</dt><dd>{v}</dd></div>
                  ))}
                </dl>
              </details>
              <p className="muted">
                {quote.plan_name} · {COVERAGE_LABELS[quote.coverage]} · {quote.region}. Valid until {formatDate(quote.expires_at)}.
              </p>
              {user?.role === "client" ? (
                <button className="btn btn-primary" onClick={() => navigate(applyPath)}>Apply with this quote</button>
              ) : (
                <p>
                  <Link className="btn btn-primary" to="/login" state={{ from: applyPath }}>Sign in to apply</Link>{" "}
                  or <Link to="/register" state={{ from: applyPath }}>create a demo account</Link>.
                </p>
              )}
            </div>
          )}
        </section>
      </div>
    </>
  );
}
