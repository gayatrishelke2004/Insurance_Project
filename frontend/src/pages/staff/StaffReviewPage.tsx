import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api/client";
import type { Application } from "../../api/types";
import { Alert, ErrorAlert, Field, Loading, PageTitle, StatusBadge, Timeline, useAsync } from "../../components/ui";
import { COVERAGE_LABELS, formatDate, formatDateTime, illustrativeMoney } from "../../lib/format";

export function StaffReviewPage() {
  const { id } = useParams();
  const appId = Number(id);
  const app = useAsync(() => api.application(appId), [appId]);
  const reviews = useAsync(() => api.reviews(appId), [appId]);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [infoNote, setInfoNote] = useState("");
  const [decision, setDecision] = useState<"APPROVED" | "DECLINED" | "">("");
  const [decisionNote, setDecisionNote] = useState("");
  const [ack, setAck] = useState(false);

  async function run(action: () => Promise<Application>) {
    setBusy(true);
    setError(null);
    try {
      app.setData(await action());
      reviews.reload();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const submitInfo = (e: FormEvent) => {
    e.preventDefault();
    run(() => api.requestInfo(appId, infoNote)).then(() => setInfoNote(""));
  };
  const submitDecision = (e: FormEvent) => {
    e.preventDefault();
    if (!decision || !ack) return;
    run(() => api.recordDecision(appId, decision, decisionNote));
  };

  const a = app.data;
  return (
    <>
      <PageTitle>{`Review application #${id}`}</PageTitle>
      <p><Link to="/staff">← Applications</Link></p>
      <Alert tone="warning" title="Test decisions only">
        There is no automated underwriting. Anything you record here is an explicit demo action on synthetic data.
      </Alert>
      <ErrorAlert error={error || app.error} />
      {app.loading && <Loading />}
      {a && (
        <div className="two-col">
          <section className="card">
            <h2 className="h3">Application</h2>
            <p><StatusBadge status={a.status} /></p>
            <dl className="facts">
              <div><dt>Applicant (synthetic)</dt><dd>{a.applicant_full_name}</dd></div>
              <div><dt>Date of birth (synthetic)</dt><dd>{formatDate(a.applicant_date_of_birth)}</dd></div>
              <div><dt>Contact</dt><dd>{a.contact_email}</dd></div>
              <div><dt>Plan</dt><dd>{a.plan_name}</dd></div>
              <div><dt>Coverage</dt><dd>{COVERAGE_LABELS[a.coverage]}</dd></div>
              <div><dt>Region</dt><dd>{a.region}</dd></div>
              <div><dt>Price</dt><dd>{illustrativeMoney(a.monthly_premium)}</dd></div>
            </dl>
            <h2 className="h3">Messages</h2>
            {a.messages.length === 0 && <p className="muted">No messages.</p>}
            <ul className="plain messages">
              {a.messages.map((m) => (
                <li key={m.id}><strong>{m.author}</strong> <span className="muted">{formatDateTime(m.created_at)}</span><p>{m.body}</p></li>
              ))}
            </ul>
            <h2 className="h3">Status history</h2>
            <Timeline items={a.history} />
          </section>

          <section className="card" aria-labelledby="actions">
            <h2 id="actions" className="h3">Actions</h2>
            {(a.status === "SUBMITTED" || a.status === "INFO_REQUESTED") && (
              <button className="btn btn-primary" disabled={busy} onClick={() => run(() => api.startReview(appId))}>
                {a.status === "SUBMITTED" ? "Start review" : "Resume review"}
              </button>
            )}
            {a.status === "UNDER_REVIEW" && (
              <>
                <form onSubmit={submitInfo} className="subform">
                  <Field label="Request information from the client">
                    {(p) => <textarea {...p} required rows={2} value={infoNote} onChange={(e) => setInfoNote(e.target.value)} />}
                  </Field>
                  <button className="btn btn-secondary" disabled={busy}>Send request</button>
                </form>
                <form onSubmit={submitDecision} className="subform">
                  <fieldset>
                    <legend>Record a demo decision</legend>
                    <label className="radio"><input type="radio" name="decision" checked={decision === "APPROVED"} onChange={() => setDecision("APPROVED")} /> Approve (demo)</label>
                    <label className="radio"><input type="radio" name="decision" checked={decision === "DECLINED"} onChange={() => setDecision("DECLINED")} /> Decline (demo)</label>
                  </fieldset>
                  <Field label="Reason / note">
                    {(p) => <textarea {...p} required rows={2} value={decisionNote} onChange={(e) => setDecisionNote(e.target.value)} />}
                  </Field>
                  <label className="checkbox">
                    <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} /> I understand this is a test decision, not real underwriting.
                  </label>
                  <button className="btn btn-primary" disabled={busy || !decision || !ack}>Record demo decision</button>
                </form>
              </>
            )}
            {["APPROVED", "DECLINED", "ISSUED"].includes(a.status) && <p className="muted">No further review actions for this status.</p>}

            <h2 className="h3">Review log</h2>
            {reviews.data?.length === 0 && <p className="muted">No actions yet.</p>}
            <ul className="plain">
              {reviews.data?.map((r) => (
                <li key={r.id}>
                  <strong>{r.action.replace(/_/g, " ").toLowerCase()}</strong> by {r.reviewer_name} <span className="muted">{formatDateTime(r.created_at)}</span>
                  {r.note && <p>{r.note}</p>}
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </>
  );
}
