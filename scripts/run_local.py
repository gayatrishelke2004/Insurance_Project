"""Run all eight backend services locally without Docker (Windows, macOS, Linux).

    python scripts/run_local.py                 # SQLite files in .localdata/ (zero setup)
    python scripts/run_local.py --postgres      # PostgreSQL, one database per service

With --postgres, set LOCAL_POSTGRES_URL (default
postgresql+psycopg://insurance_demo:<POSTGRES_PASSWORD>@localhost:5432) and create
the databases first (infra/postgres/init.sql).

Press Ctrl+C to stop every service.
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICES = ["identity", "catalog", "quote", "application", "underwriting", "payment", "policy", "claims", "knowledge"]


def load_dotenv(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--postgres", action="store_true", help="use PostgreSQL instead of SQLite")
    args = parser.parse_args()

    dotenv = load_dotenv(ROOT / ".env")
    if not dotenv:
        print("No .env found — using .env.example placeholders (local demo only).")
        dotenv = load_dotenv(ROOT / ".env.example")

    data_dir = ROOT / ".localdata"
    data_dir.mkdir(exist_ok=True)
    pg_base = os.getenv(
        "LOCAL_POSTGRES_URL",
        f"postgresql+psycopg://{dotenv.get('POSTGRES_USER', 'insurance_demo')}:{dotenv.get('POSTGRES_PASSWORD', '')}@localhost:{dotenv.get('POSTGRES_PORT', '5432')}",
    )

    procs: list[subprocess.Popen] = []
    for i, svc in enumerate(SERVICES):
        port = 8001 + i
        env = {**os.environ, **dotenv}
        env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "libs"), str(ROOT / "services" / svc)])
        env["DATABASE_URL"] = f"{pg_base}/{svc}_db" if args.postgres else f"sqlite:///{(data_dir / f'{svc}.db').as_posix()}"
        for j, other in enumerate(SERVICES):
            env[f"{other.upper()}_SERVICE_URL"] = f"http://127.0.0.1:{8001 + j}"
        cmd = [sys.executable, "-m", "uvicorn", f"{svc}_service.main:app", "--host", "127.0.0.1", "--port", str(port)]
        procs.append(subprocess.Popen(cmd, env=env, cwd=ROOT))
        print(f"  {svc:<13} http://127.0.0.1:{port}  (docs: /docs)")

    print("All services starting. Frontend: cd frontend && npm run dev  →  http://localhost:5173")
    try:
        while all(p.poll() is None for p in procs):
            time.sleep(1)
        print("A service exited — stopping the rest.")
    except KeyboardInterrupt:
        print("\nStopping…")
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
