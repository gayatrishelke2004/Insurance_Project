import { useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../../api/client";
import { Alert, ErrorAlert, Field, Loading, PageTitle, useAsync } from "../../components/ui";
import { COVERAGE_LABELS, illustrativeMoney } from "../../lib/format";

export function ApplyPage() {
  const { quoteId = "" } = useParams();
  const navigate = useNavigate();
  const quote = useAsync(() => api.getQuote(quoteId), [quoteId]);
  const [form, setForm] = useState({ applicant_full_name: "", applicant_date_of_birth: "", contact_email: "", synthetic_data_confirmed: false });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!form.synthetic_data_confirmed) {
      setError(new Error("Please confirm that all details are synthetic."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const app = await api.submitApplication({ quote_id: quoteId, ...form });
      navigate(`/applications/${app.id}`, { state: { justSubmitted: true } });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="narrow">
      <PageTitle subtitle="Step 1 of 3: apply · Step 2: staff review · Step 3: sandbox payment">Apply for cover</PageTitle>
      {quote.loading && <Loading />}
      <ErrorAlert error={quote.error} />
      {quote.data && (
        <div className="card subtle">
          <p>
            <strong>{quote.data.plan_name}</strong> · {COVERAGE_LABELS[quote.data.coverage]} · {quote.data.region}
          </p>
          <p>{illustrativeMoney(quote.data.monthly_premium)} / month</p>
          {quote.data.expired && <Alert tone="danger">This quote has expired. Please get a new one.</Alert>}
        </div>
      )}
      <Alert tone="warning" title="Synthetic data only">
        Do not enter real names, dates of birth or contact details. We never ask about health conditions in this demo.
      </Alert>
      <form className="card" onSubmit={submit}>
        <ErrorAlert error={error} />
        <Field label="Applicant full name (synthetic)">
          {(p) => <input {...p} required autoComplete="off" value={form.applicant_full_name} onChange={(e) => setForm({ ...form, applicant_full_name: e.target.value })} />}
        </Field>
        <Field label="Date of birth (synthetic)" hint="Any made-up date.">
          {(p) => <input {...p} type="date" required value={form.applicant_date_of_birth} onChange={(e) => setForm({ ...form, applicant_date_of_birth: e.target.value })} />}
        </Field>
        <Field label="Contact email (synthetic)" hint="For example: someone@demo.test">
          {(p) => <input {...p} type="email" required autoComplete="off" value={form.contact_email} onChange={(e) => setForm({ ...form, contact_email: e.target.value })} />}
        </Field>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={form.synthetic_data_confirmed}
            onChange={(e) => setForm({ ...form, synthetic_data_confirmed: e.target.checked })}
          />{" "}
          I confirm every detail above is made up for this demo.
        </label>
        <button className="btn btn-primary" disabled={busy || quote.data?.expired}>{busy ? "Submitting…" : "Submit application"}</button>
      </form>
    </div>
  );
}
