import { useState } from "react";
import { api } from "../../api/client";
import type { Claim } from "../../api/types";
import { Alert, ErrorAlert, Loading, PageTitle, StatusBadge, Timeline, useAsync } from "../../components/ui";
import { formatDate, plainMoney, statusLabel } from "../../lib/format";

const NEXT: Record<string, string[]> = {
  SUBMITTED: ["IN_REVIEW"],
  IN_REVIEW: ["INFO_REQUESTED", "APPROVED_DEMO", "DENIED_DEMO"],
  INFO_REQUESTED: ["IN_REVIEW"],
  APPROVED_DEMO: [],
  DENIED_DEMO: [],
};

function ClaimRow({ claim, onUpdated }: { claim: Claim; onUpdated: (c: Claim) => void }) {
  const options = NEXT[claim.status] ?? [];
  const [status, setStatus] = useState(options[0] ?? "");
  const [note, setNote] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      const updated = await api.updateClaimStatus(claim.id, status, note);
      onUpdated(updated);
      setNote("");
      setStatus(NEXT[updated.status]?.[0] ?? "");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="card">
      <p>
        <strong>{claim.claim_number}</strong> · policy {claim.policy_number} · {claim.region} · {formatDate(claim.service_date)} ·{" "}
        {plainMoney(claim.amount_claimed)} test amount
      </p>
      <p>{claim.provider_name}: {claim.description}</p>
      <p><StatusBadge status={claim.status} /></p>
      <ErrorAlert error={error} />
      {options.length > 0 && (
        <div className="inline-form">
          <label htmlFor={`st-${claim.id}`}>Set status</label>
          <select id={`st-${claim.id}`} value={status} onChange={(e) => setStatus(e.target.value)}>
            {options.map((o) => <option key={o} value={o}>{statusLabel(o)}</option>)}
          </select>
          <label htmlFor={`note-${claim.id}`}>Note</label>
          <input id={`note-${claim.id}`} value={note} onChange={(e) => setNote(e.target.value)} />
          <button className="btn btn-secondary" disabled={busy || !note} onClick={save}>Save demo update</button>
        </div>
      )}
      <details>
        <summary>History</summary>
        <Timeline items={claim.history} />
      </details>
    </li>
  );
}

export function StaffClaimsPage() {
  const { data, error, loading, setData } = useAsync(() => api.claims(), []);
  return (
    <>
      <PageTitle>Claims</PageTitle>
      <Alert tone="warning">Status changes are manual demo actions. There is no automated claims adjudication.</Alert>
      <ErrorAlert error={error} />
      {loading && <Loading />}
      {data?.length === 0 && <p className="muted">No claims you are permitted to see.</p>}
      <ul className="list">
        {data?.map((c) => (
          <ClaimRow key={c.id} claim={c} onUpdated={(u) => setData(data.map((x) => (x.id === u.id ? u : x)))} />
        ))}
      </ul>
    </>
  );
}
