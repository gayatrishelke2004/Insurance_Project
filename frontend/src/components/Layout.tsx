import { Link, NavLink, Navigate, Outlet, useLocation } from "react-router-dom";
import type { Role } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert, DemoBanner, Loading } from "./ui";
import { AssistantChat } from "./AssistantChat";

function SkipLink() {
  return (
    <a className="skip-link" href="#main">
      Skip to main content
    </a>
  );
}

export function ClientLayout() {
  const { user, logout } = useAuth();
  return (
    <>
      <SkipLink />
      <header className="site-header">
        <div className="header-inner">
          <Link to="/" className="brand" aria-label="Harbor Health home">
            <span className="brand-mark" aria-hidden="true">
              <svg viewBox="0 0 24 24"><path d="M12 3 19 6v5c0 4.8-2.9 8.2-7 10-4.1-1.8-7-5.2-7-10V6l7-3Zm0 4v10m-4-6h8"/></svg>
            </span>
            <span>Harbor<span className="brand-accent">Health</span></span>
          </Link>
          <nav aria-label="Main">
            <NavLink to="/" end>Coverage</NavLink>
            {user?.role === "client" && (
              <>
                <NavLink to="/applications">Applications</NavLink>
                <NavLink to="/policies">My plan</NavLink>
                <NavLink to="/claims">Claims</NavLink>
              </>
            )}
            <NavLink to="/staff">For providers</NavLink>
          </nav>
          <div className="session">
            {user ? (
              <>
                <span className="user-chip"><span className="avatar">{user.display_name.slice(0, 1).toUpperCase()}</span>{user.display_name}</span>
                <button className="btn btn-quiet" onClick={logout}>Sign out</button>
              </>
            ) : (
              <>
                <Link className="btn btn-quiet" to="/login">Sign in</Link>
                <Link className="btn btn-primary btn-header" to="/register">Create account</Link>
              </>
            )}
          </div>
        </div>
      </header>
      <DemoBanner />
      <main id="main" className="container client-container">
        <Outlet />
      </main>
      <AssistantChat />
    </>
  );
}

export function StaffLayout() {
  const { user, logout } = useAuth();
  const isStaff = user && user.role !== "client";
  return (
    <>
      <SkipLink />
      <DemoBanner />
      <header className="site-header staff">
        <Link to="/staff" className="brand">Staff console (demo)</Link>
        {isStaff && (
          <nav aria-label="Staff">
            <NavLink to="/staff" end>Applications</NavLink>
            <NavLink to="/staff/policies">Policies</NavLink>
            <NavLink to="/staff/claims">Claims</NavLink>
            <NavLink to="/staff/plans">Plans &amp; pricing</NavLink>
          </nav>
        )}
        <div className="session">
          {isStaff ? (
            <>
              <span className="muted">
                {user.display_name} · {user.role}
                {user.region ? ` · ${user.region}` : " · all regions"}
              </span>
              <button className="btn btn-link" onClick={logout}>Sign out</button>
            </>
          ) : (
            <Link to="/">Back to client site</Link>
          )}
        </div>
      </header>
      <main id="main" className="container">
        <Outlet />
      </main>
      <AssistantChat />
    </>
  );
}

export function RequireRole({ roles, loginPath, children }: { roles: Role[]; loginPath: string; children: JSX.Element }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Loading />;
  if (!user) return <Navigate to={loginPath} replace state={{ from: location.pathname + location.search }} />;
  if (!roles.includes(user.role)) {
    return (
      <Alert tone="warning" title="Not available for this account">
        This page is for {roles.join(" / ")} accounts. You are signed in as a {user.role}.
      </Alert>
    );
  }
  return children;
}
