import { Link, NavLink, Navigate, Outlet, useLocation } from "react-router-dom";
import type { Role } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert, DemoBanner, Loading } from "./ui";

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
      <DemoBanner />
      <header className="site-header">
        <Link to="/" className="brand">Demo Health Cover</Link>
        <nav aria-label="Main">
          <NavLink to="/" end>Plans</NavLink>
          {user?.role === "client" && (
            <>
              <NavLink to="/applications">My applications</NavLink>
              <NavLink to="/policies">My policies</NavLink>
              <NavLink to="/claims">My claims</NavLink>
            </>
          )}
          <NavLink to="/staff">Staff</NavLink>
        </nav>
        <div className="session">
          {user ? (
            <>
              <span className="muted">Signed in as {user.display_name}</span>
              <button className="btn btn-link" onClick={logout}>Sign out</button>
            </>
          ) : (
            <Link className="btn btn-secondary" to="/login">Sign in</Link>
          )}
        </div>
      </header>
      <main id="main" className="container">
        <Outlet />
      </main>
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
            <NavLink to="/staff/claims">Claims</NavLink>
            {user.role === "admin" && <NavLink to="/staff/plans">Plans</NavLink>}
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
