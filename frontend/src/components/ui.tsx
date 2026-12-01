import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { statusLabel, statusTone } from "../lib/format";

export function DemoBanner() {
  return (
    <div className="demo-banner" role="note" aria-label="Demo notice">
      <strong>Demo only.</strong> Synthetic data, illustrative prices, sandbox payments and test-only staff decisions.
      This is not real insurance. Please don't enter real personal or health information.
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  return <span className={`badge badge-${statusTone(status)}`}>{statusLabel(status)}</span>;
}

export function Alert({ tone = "info", title, children }: { tone?: "info" | "warning" | "danger" | "success"; title?: string; children: ReactNode }) {
  // Errors are announced immediately; other messages politely.
  const role = tone === "danger" ? "alert" : "status";
  return (
    <div className={`alert alert-${tone}`} role={role}>
      {title && <strong className="alert-title">{title}</strong>}
      <div>{children}</div>
    </div>
  );
}

export function ErrorAlert({ error }: { error: unknown }) {
  if (!error) return null;
  const msg = error instanceof Error ? error.message : String(error);
  return <Alert tone="danger" title="That didn't work">{msg}</Alert>;
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <p className="muted" role="status" aria-live="polite">
      {label}
    </p>
  );
}

export function Field({
  label, hint, error, children,
}: { label: string; hint?: string; error?: string; children: (props: { id: string; "aria-describedby"?: string; "aria-invalid"?: boolean }) => ReactNode }) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  const errId = error ? `${id}-err` : undefined;
  const describedBy = [hintId, errId].filter(Boolean).join(" ") || undefined;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {hint && <p id={hintId} className="hint">{hint}</p>}
      {children({ id, "aria-describedby": describedBy, "aria-invalid": error ? true : undefined })}
      {error && <p id={errId} className="field-error">{error}</p>}
    </div>
  );
}

/** Moves focus to the page heading on navigation so screen-reader users hear where they are. */
export function PageTitle({ children, subtitle }: { children: ReactNode; subtitle?: ReactNode }) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    ref.current?.focus();
    if (typeof children === "string") document.title = `${children} · Demo Health Cover`;
  }, [children]);
  return (
    <header className="page-title">
      <h1 tabIndex={-1} ref={ref}>{children}</h1>
      {subtitle && <p className="muted">{subtitle}</p>}
    </header>
  );
}

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    fn()
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(e))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, error, loading, reload: () => setTick((t) => t + 1), setData };
}

export function Timeline({ items }: { items: { to: string; actor: string; note: string | null; at: string }[] }) {
  return (
    <ol className="timeline" aria-label="Status history">
      {items.map((h, i) => (
        <li key={i}>
          <StatusBadge status={h.to} />{" "}
          <span className="muted">
            {new Date(h.at).toLocaleString()} · {h.actor}
          </span>
          {h.note && <p className="timeline-note">{h.note}</p>}
        </li>
      ))}
    </ol>
  );
}
