import { useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, newIdempotencyKey } from "../../api/client";
import type { Payment } from "../../api/types";
import { Alert, ErrorAlert, Loading, PageTitle, StatusBadge, useAsync } from "../../components/ui";
import { illustrativeMoney } from "../../lib/format";

interface CheckoutProps {
  amount: string;
  payment: Payment | null;
  busy: boolean;
  issuance?: string;
  onSimulate: (outcome: "success" | "failure") => void;
  onRetryIssuance: () => void;
}

/** Presentational sandbox checkout. Deliberately has NO card/bank inputs. */
export function SandboxCheckout({ amount, payment, busy, issuance, onSimulate, onRetryIssuance }: CheckoutProps) {
  return (
    <section className="card sandbox" aria-labelledby="sandbox-title">
      <p className="sandbox-stamp" aria-hidden="true">SANDBOX</p>
      <h2 id="sandbox-title" className="h3">Sandbox checkout — no real charge</h2>
      <p>
        This is a <strong>mock payment</strong> for testing. No money moves, and we never ask for card or bank details.
        Choose an outcome to simulate what a payment provider would report.
      </p>
      <p className="big-number">
        {illustrativeMoney(amount)} <span className="muted">first month · test amount</span>
      </p>
      {payment && (
        <p>
          Sandbox reference <code>{payment.sandbox_reference}</code> · <StatusBadge status={payment.status} />
        </p>
      )}
      {payment?.status === "FAILED" && (
        <Alert tone="danger" title="Simulated payment declined">
          {payment.failure_reason ?? "The sandbox reported a decline."} Your application is still approved — you can try again.
        </Alert>
      )}
      {payment?.status === "SUCCEEDED" && (
        <Alert tone="success" title="Sandbox payment confirmed">
          {payment.policy_id || issuance === "issued" ? (
            <>Your demo policy has been issued. <Link to="/policies">View my policies</Link></>
          ) : (
            <>
              Payment confirmed, but the policy isn't issued yet.{" "}
              <button className="btn btn-link" onClick={onRetryIssuance} disabled={busy}>Retry policy issuance</button>
            </>
          )}
        </Alert>
      )}
      {payment?.status !== "SUCCEEDED" && (
        <div className="card-actions">
          <button className="btn btn-primary" disabled={busy} onClick={() => onSimulate("success")}>
            Simulate successful test payment
          </button>
          <button className="btn btn-secondary" disabled={busy} onClick={() => onSimulate("failure")}>
            Simulate declined test payment
          </button>
        </div>
      )}
    </section>
  );
}

export function PaymentPage() {
  const { id } = useParams();
  const appId = Number(id);
  const app = useAsync(() => api.application(appId), [appId]);
  const existing = useAsync(() => api.payments(appId), [appId]);
  // One key per checkout attempt: double clicks and retried requests reuse it.
  const keyRef = useRef(newIdempotencyKey());
  const [payment, setPayment] = useState<Payment | null>(null);
  const [issuance, setIssuance] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const current = payment ?? existing.data?.find((p) => p.status !== "FAILED") ?? existing.data?.[0] ?? null;

  async function simulate(outcome: "success" | "failure") {
    setBusy(true);
    setError(null);
    try {
      if (current?.status === "FAILED") keyRef.current = newIdempotencyKey(); // a new attempt after a decline
      const p = current && current.status === "PENDING" ? current : await api.startPayment(appId, keyRef.current);
      const res = await api.simulatePayment(p.id, outcome);
      setPayment(res.payment);
      setIssuance(res.issuance);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  async function retryIssuance() {
    if (!current) return;
    setBusy(true);
    try {
      const res = await api.retryIssuance(current.id);
      setPayment(res.payment);
      setIssuance(res.issuance);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="narrow">
      <PageTitle>Sandbox payment</PageTitle>
      <p><Link to={`/applications/${appId}`}>← Back to application</Link></p>
      <ErrorAlert error={error || app.error || existing.error} />
      {(app.loading || existing.loading) && <Loading />}
      {app.data && !["APPROVED", "ISSUED"].includes(app.data.status) && (
        <Alert tone="warning">Payment opens after a demo reviewer approves your application.</Alert>
      )}
      {app.data && ["APPROVED", "ISSUED"].includes(app.data.status) && (
        <SandboxCheckout
          amount={app.data.monthly_premium}
          payment={current}
          busy={busy}
          issuance={issuance ?? (app.data.status === "ISSUED" ? "issued" : undefined)}
          onSimulate={simulate}
          onRetryIssuance={retryIssuance}
        />
      )}
    </div>
  );
}
