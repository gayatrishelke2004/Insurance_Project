import { useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../../auth/AuthContext";
import { Alert, ErrorAlert, Field, PageTitle } from "../../components/ui";
import { REGIONS } from "../../lib/format";

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from;
  const [form, setForm] = useState({ email: "", password: "", display_name: "", region: "NORTH" });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(form);
      navigate(from ?? "/", { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="narrow">
      <PageTitle>Create a demo account</PageTitle>
      <Alert tone="warning">Use a made-up name and an email like <code>you@demo.test</code>. Nothing here is real.</Alert>
      <form className="card" onSubmit={submit}>
        <ErrorAlert error={error} />
        <Field label="Display name (synthetic)">
          {(p) => <input {...p} required value={form.display_name} onChange={set("display_name")} />}
        </Field>
        <Field label="Email (synthetic)">
          {(p) => <input {...p} type="email" required autoComplete="username" value={form.email} onChange={set("email")} />}
        </Field>
        <Field label="Password" hint="At least 10 characters.">
          {(p) => <input {...p} type="password" minLength={10} required autoComplete="new-password" value={form.password} onChange={set("password")} />}
        </Field>
        <Field label="Region" hint="Determines which demo agent reviews your application.">
          {(p) => (
            <select {...p} value={form.region} onChange={set("region")}>
              {REGIONS.map((r) => <option key={r}>{r}</option>)}
            </select>
          )}
        </Field>
        <button className="btn btn-primary" disabled={busy}>{busy ? "Creating…" : "Create account"}</button>
      </form>
    </div>
  );
}
