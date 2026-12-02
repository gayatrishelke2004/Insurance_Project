# Demo Health Cover — health insurance MVP (synthetic demo)

> **Demo only.** Synthetic data, illustrative test prices, a mock sandbox payment flow and
> explicit staff test decisions. This is **not** production-ready, **not** compliant with any
> insurance/health-data/payment regulation, and provides no real insurance. Never enter real
> personal or health information.

The design is in [SDD.md](SDD.md). Frontend conventions are in [.claude/frontend/skill.md](.claude/frontend/skill.md).

## What's inside

| Part | Tech | Where |
|---|---|---|
| 8 backend services: Identity, Catalog, Quote, Application, Underwriting, Payment (sandbox), Policy, Claims | Python 3.12, FastAPI, SQLAlchemy | `services/<name>/` |
| Shared helpers (auth, DB, health, service client — no tables) | Python | `libs/insurance_common/` |
| Client + staff web app | React 18, TypeScript, Vite | `frontend/` |
| Database | PostgreSQL 16, one database per service | `infra/postgres/init.sql` |
| Orchestration | Docker Compose | `docker-compose.yml` |

Ports: frontend `8080`; services `8001`–`8008` (identity, catalog, quote, application, underwriting, payment, policy, claims). Each service has Swagger docs at `http://localhost:800X/docs` and health checks at `/health/live` and `/health/ready`.

## Prerequisites

- **Docker Desktop** (with Compose v2) — the recommended way to run everything.
- For local development / tests without Docker: **Python 3.11+** and **Node.js 20+** (22 recommended).

## Run with Docker (recommended)

```bash
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
# Optional but recommended: replace the change-me values in .env with real random strings
# and set ALLOW_INSECURE_DEMO_SECRETS=false.
docker compose up --build -d
docker compose ps             # wait until every service shows "healthy"
# After pulling code changes, rebuild:  docker compose up --build -d
```

Open **http://localhost:8080** (client app) and **http://localhost:8080/staff** (staff console).

Verify the whole journey from the command line:

```bash
pip install httpx
python scripts/smoke_test.py            # goes through the frontend proxy on :8080
```

Stop:

```bash
docker compose down        # stop, keep data
docker compose down -v     # stop and wipe the database volume (fresh seed next start)
```

## Run without Docker (development)

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate      Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

python scripts/run_local.py               # all 8 services, SQLite files in .localdata/
# or: python scripts/run_local.py --postgres   (needs a local PostgreSQL with the databases from infra/postgres/init.sql)

# in a second terminal
cd frontend
npm install
npm run dev                               # http://localhost:5173 (proxies /svc/<service>/api → ports 8001-8008)
```

`run_local.py` reads `.env` if present (otherwise `.env.example`). Ctrl+C stops all services.
`python scripts/smoke_test.py --base http://localhost:5173` runs the journey through the Vite proxy.

## Demo credentials (synthetic, seeded on start-up)

| Role | Email | Password | Scope |
|---|---|---|---|
| Client | `client@demo.test` | `DemoClient123!` | own records, region NORTH |
| Client | `client2@demo.test` | `DemoClient123!` | own records, region SOUTH |
| Agent | `agent.north@demo.test` | `DemoAgent123!` | applications/claims in NORTH |
| Agent | `agent.south@demo.test` | `DemoAgent123!` | applications/claims in SOUTH |
| Admin | `admin@demo.test` | `DemoAdmin123!` | all regions + plan management |

The sign-in pages have one-click "use demo account" buttons. Clients can also self-register; staff accounts cannot be self-registered.

## Demo walkthrough

1. **Client** (`/`): select two or three plans → *Compare selected* → *Get a quote* → see the **illustrative** estimate and how it was calculated.
2. Sign in as `client@demo.test` → *Apply with this quote* → fill synthetic details → application shows **Submitted**.
3. **Staff** (`/staff`): sign in as `agent.north@demo.test` → open the application → *Start review* → optionally *Request information* (client replies from their application page) → record a **demo decision** (requires ticking the test-decision acknowledgement).
4. **Client**: application shows *Approved (demo decision)* → *Continue to sandbox payment*. The checkout is visibly marked **SANDBOX — no real charge** and has no card fields. Try *Simulate declined test payment* first, then *Simulate successful test payment*.
5. A policy is issued only now → *My policies* → *Submit a claim* → track it under *My claims*; staff update claim status from *Staff → Claims*.
6. **Staff → Policies**: every issued demo policy in your region (admins: all) with premium, coverage and period; search and filter by plan.
7. **Staff → Plans & pricing**: plan details (base rate, deductible, out-of-pocket max, coinsurance, copay), the illustrative **rating factors** and a **premium calculator** that prices every active plan for an age/coverage/region. Agents see this read-only; **admins** (`admin@demo.test`) can add/edit/retire plans and change rating factors (new quotes only — existing quotes and policies keep their price).

## Tests and checks

```bash
# Backend: cross-service suite (all 8 services in-process, SQLite)
pip install -r requirements-dev.txt
python -m pytest                     # 28 tests

# Frontend
cd frontend
npm install
npm run typecheck
npm test                             # vitest
npm run build
```

Backend tests cover: the full journey, rating-factor permissions/validation and the premium calculator, health/readiness, authorization (unauthenticated, wrong role, other client's records, region scoping, internal endpoints, self-registration can't create staff), payment failure and retry, idempotency keys, duplicate and forged webhooks, repeated issuance, issuance refused without confirmed payment, and recovery when the Policy service is down during payment.

## Configuration

All configuration is via environment variables (see `.env.example`). Secrets: `JWT_SECRET`, `INTERNAL_SERVICE_TOKEN`, `SANDBOX_WEBHOOK_SECRET`, `POSTGRES_PASSWORD`. Services refuse to start with placeholder/weak secrets unless `ALLOW_INSECURE_DEMO_SECRETS=true`. `.env` is git-ignored — never commit it.

## RAG assistant

The Knowledge service runs on port `8009` and provides `POST /api/v1/assistant/chat`.
The floating Harbor Assistant in the React app sends questions to this endpoint.

For Microsoft Foundry, set `FOUNDRY_ENDPOINT`, `FOUNDRY_DEPLOYMENT`, `FOUNDRY_MODEL`,
`FOUNDRY_API_VERSION`, and `FOUNDRY_API_KEY` in `.env`. The supplied project endpoint
uses `gpt-4.1-nano` as the deployment and model name.

The implementation has two modes:

- **Retrieval-only mode:** works without an API key. It retrieves public and authorized demo records using lexical similarity and returns evidence excerpts.
- **LLM mode:** set `OPENAI_API_KEY`, `OPENAI_API_BASE`, and `RAG_MODEL` in `.env` to generate a contextual answer from the retrieved excerpts.

The Knowledge service retrieves public plans directly and retrieves applications, policies, and claims using the signed-in user's bearer token. Existing service authorization remains responsible for record visibility. RAG responses include source citations and never update premiums, applications, policies, payments, or claims.

## Known limitations

- Demo only: no real underwriting, rating, adjudication or payments; prices are invented test factors (defaults in `services/quote/quote_service/rating.py`, editable by admins in the staff console).
- RabbitMQ is **deferred**: cross-service events are synchronous, idempotent HTTP calls (SDD §4.1). No outbox — if the Policy service is down when a payment succeeds, the payment stays `SUCCEEDED` and issuance is retried via *Retry policy issuance* or a repeated webhook.
- One PostgreSQL server with a database per service, shared DB user; tables created at start-up (no migrations).
- Shared HS256 JWT secret; tokens kept in `sessionStorage`; no refresh tokens, rate limiting, MFA or audit log service.
- The mock payment provider runs inside the Payment service.
- Automated backend tests use SQLite; PostgreSQL is exercised by Compose and `scripts/smoke_test.py`.
- No accessibility audit beyond the conventions in `.claude/frontend/skill.md` and the component tests.
