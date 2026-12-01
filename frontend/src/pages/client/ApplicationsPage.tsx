import { useState, type FormEvent } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api } from "../../api/client";
import type { Application } from "../../api/types";
import { Alert, ErrorAlert, Loading, PageTitle, StatusBadge, Timeline, useAsync } from "../../components/ui";
import { COVERAGE_LABELS, formatDate, illustrativeMoney } from "../../lib/format";

export function ApplicationsPage() {
  const { data, error, loading } = useAsync(() => api.applications(), []);
  return (
    <>
      <PageTitle>My applications</PageTitle>
      <ErrorAlert error={error} />
      {loading && <Loading />}
      {data && data.length === 0 && (
        <p>
          You have no applications yet. <Link to="/">Browse plans</Link> to get started.
        </p>
      )}
      {data && data.length > 0 && (
        <ul className="list">
          {data.map((a) => (
            <li key={a.id} className="card row">
              <div>
                <h2 className="h3"><Link to={`/applications/${a.id}`}>Application #{a.id} – {a.plan_name}</Link></h2>
                <p className="muted">Submitted {formatDate(a.created_at)}</p>
              </div>
              <StatusBadge status={a.status} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export function nextStepText(a: Application): string {
  switch (a.status) {
    case "SUBMITTED":
      return "Waiting for a demo agent to start the review.";
    case "UNDER_REVIEW":
      return "A demo agent is reviewing your application.";
    case "INFO_REQUESTED":
      return "The reviewer asked for more information. Please reply below.";
    case "APPROVED":
      return "Approved in the demo. Complete the sandbox payment to issue your demo policy.";
    case "DECLINED":
      return "This demo application was declined. You can start a new quote at any time.";
    case "ISSUED":
      return "Your demo policy has been issued.";
  }
}

export function ApplicationDetailPage() {
  const { id } = useParams();
  const justSubmitted = (useLocation().state as { justSubmitted?: boolean } | null)?.justSubmitted;
  const { data: app, error, loading, setData } = useAsync(() => api.application(Number(id)), [id]);
  const [reply, setReply] = useState("");
  const [replyError, setReplyError] = useState<unknown>(null);

  async function sendReply(e: FormEvent) {
    e.preventDefault();
    setReplyError(null);
    try {
      setData(await api.respondToInfoRequest(Number(id), reply));
      setReply("");
    } catch (err) {
      setReplyError(err);
    }
  }

  return (
    <>
      <PageTitle>{`Application #${id}`}</PageTitle>
      <p><Link to="/applications">← All applications</Link></p>
      {justSubmitted && <Alert tone="success" title="Application submitted">We'll show status updates here.</Alert>}
      <ErrorAlert error={error} />
      {loading && <Loading />}
      {app && (
        <div className="two-col">
          <section className="card">
            <h2 className="h3">Status</h2>
            <p><StatusBadge status={app.status} /></p>
            <p>{nextStepText(app)}</p>
            {app.status === "APPROVED" && <Link className="btn btn-primary" to={`/applications/${app.id}/pay`}>Continue to sandbox payment</Link>}
            {app.status === "ISSUED" && <Link className="btn btn-primary" to="/policies">View my policy</Link>}
            <dl className="facts">
              <div><dt>Plan</dt><dd>{app.plan_name}</dd></div>
              <div><dt>Coverage</dt><dd>{COVERAGE_LABELS[app.coverage]}</dd></div>
              <div><dt>Monthly price</dt><dd>{illustrativeMoney(app.monthly_premium)}</dd></div>
              <div><dt>Applicant</dt><dd>{app.applicant_full_name}</dd></div>
            </dl>
          </section>
          <section className="card">
            <h2 className="h3">Messages</h2>
            {app.messages.length === 0 && <p className="muted">No messages.</p>}
            <ul className="plain messages">
              {app.messages.map((m) => (
                <li key={m.id}>
                  <strong>{m.kind === "INFO_REQUEST" ? "Reviewer asked" : "You replied"}</strong>{" "}
                  <span className="muted">{new Date(m.created_at).toLocaleString()}</span>
                  <p>{m.body}</p>
                </li>
              ))}
            </ul>
            {app.status === "INFO_REQUESTED" && (
              <form onSubmit={sendReply}>
                <ErrorAlert error={replyError} />
                <label htmlFor="reply">Your reply (synthetic information only)</label>
                <textarea id="reply" required rows={3} value={reply} onChange={(e) => setReply(e.target.value)} />
                <button className="btn btn-primary">Send reply</button>
              </form>
            )}
            <h2 className="h3">History</h2>
            <Timeline items={app.history} />
          </section>
        </div>
      )}
    </>
  );
}
