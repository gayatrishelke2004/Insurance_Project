import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { ErrorAlert, Field, PageTitle } from "../components/ui";

const DEMO_ACCOUNTS = {
  client: [{ email: "client@demo.test", password: "DemoClient123!", label: "Demo client (North region)" }],
  staff: [
    { email: "agent.north@demo.test", password: "DemoAgent123!", label: "Agent – North region" },
    { email: "agent.south@demo.test", password: "DemoAgent123!", label: "Agent – South region" },
    { email: "admin@demo.test", password: "DemoAdmin123!", label: "Admin – all regions" },
  ],
};

export function LoginPage({ mode }: { mode: "client" | "staff" }) {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = await login(email, password);
      if (mode === "staff" && user.role === "client") {
        setError(new Error("This is a client account. Staff sign-in needs an agent or admin account."));
        return;
      }
      navigate(from ?? (user.role === "client" ? "/applications" : "/staff"), { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="narrow">
      <PageTitle subtitle={mode === "staff" ? "For demo agents and admins." : "Sign in to apply, pay in the sandbox and manage claims."}>
        {mode === "staff" ? "Staff sign in" : "Sign in"}
      </PageTitle>
      <form onSubmit={submit} className="card" noValidate>
        <ErrorAlert error={error} />
        <Field label="Email">
          {(p) => <input {...p} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />}
        </Field>
        <Field label="Password">
          {(p) => (
            <input {...p} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          )}
        </Field>
        <button className="btn btn-primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
      <section className="card subtle" aria-labelledby="demo-accounts">
        <h2 id="demo-accounts" className="h3">Demo accounts</h2>
        <ul className="plain">
          {DEMO_ACCOUNTS[mode].map((a) => (
            <li key={a.email}>
              <button
                type="button"
                className="btn btn-link"
                onClick={() => {
                  setEmail(a.email);
                  setPassword(a.password);
                }}
              >
                Use {a.label}
              </button>
            </li>
          ))}
        </ul>
      </section>
      {mode === "client" && (
        <p>
          New here? <Link to="/register">Create a demo account</Link>
        </p>
      )}
    </div>
  );
}
