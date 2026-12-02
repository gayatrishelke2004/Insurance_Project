# Software Design Document — Health Insurance Demo MVP

> **Status:** MVP / demo. Not production-ready, not compliant with any insurance, health-data or payment regulation.
> All data is synthetic. All prices and rating rules are illustrative test values, not real premiums.
> Underwriting and claims decisions are explicit staff test actions — nothing is decided automatically.
> Payments are a mock sandbox; no real money moves and no card details are collected or stored.

This document is kept in step with the implementation. Section 11 lists where the MVP deliberately simplifies.

---

## 1. Goals and non-goals

**Goals**
- Demonstrate an end-to-end health-insurance purchase journey: browse → compare → illustrative quote → apply → staff review → mock payment → policy issued → claims.
- Clean service boundaries: each backend service owns its data and is reached only through its API.
- Correctness properties that matter in real systems even in a demo: authorization boundaries, idempotent payments, policy issuance guarded by explicit preconditions.

**Non-goals**
- Real underwriting, actuarial rating, medical decisioning or claims adjudication.
- Real payment processing, card storage, PCI scope.
- Collecting real personal or health information. The application form asks for no medical history.
- Production hardening (HA, secrets management, audit retention, regulatory compliance).

## 2. Users and roles

| Role | Module | Can do |
|---|---|---|
| `client` | Client app | Browse/compare plans, request quotes, apply, view own applications, pay (mock), view own policies, submit/track own claims |
| `agent` | Staff app | View applications and policies **in their assigned region**, request information, record demo review decisions, view/update claim status for their region, view plans, rating factors and the premium calculator (read-only) |
| `admin` | Staff app | Everything an agent can do for **all regions**, plus create/update/retire synthetic plans and edit illustrative rating factors |

Clients self-register (synthetic data only) or use seeded demo accounts. Staff accounts are seeded only.

## 3. Patient (client) journey

```
Browse plans ──► Compare (2+ plans side by side)
      │
      ▼
Illustrative quote (age, region, coverage tier) ──► quote valid 30 days
      │
      ▼
Submit application (synthetic name / DOB / region; no health questions)
      │          status: SUBMITTED
      ▼
Staff review (Underwriting) ──► INFO_REQUESTED ──► client responds ──► back to UNDER_REVIEW
      │
      ├─► DECLINED (demo decision)  ── end
      ▼
APPROVED (demo decision)
      │
      ▼
Mock sandbox checkout ──► simulate success / simulate failure
      │                      failure → payment FAILED, client may retry
      ▼
Payment SUCCEEDED (via signed mock-provider webhook)
      │
      ▼
Policy issued (only if application APPROVED and payment SUCCEEDED) ── application ISSUED
      │
      ▼
View policy ──► Submit synthetic claim ──► track claim status (staff-updated, demo only)
```

Application status machine (owned by Application service):

```
SUBMITTED → UNDER_REVIEW → (INFO_REQUESTED ⇄ UNDER_REVIEW) → APPROVED | DECLINED
APPROVED → ISSUED   (set only by Policy service after successful issuance)
```

Claim status machine (owned by Claims service): `SUBMITTED → IN_REVIEW → INFO_REQUESTED → IN_REVIEW → APPROVED_DEMO | DENIED_DEMO`.

## 4. Architecture

```
            ┌──────────────────────────────┐
 Browser ──►│ Frontend (React + TS, Vite)  │  /api/<service>/... reverse-proxied (nginx in Docker, Vite in dev)
            └──────────────┬───────────────┘
                           │ JWT bearer (user)
   ┌──────────┬──────────┬─┴────────┬────────────┬────────────┬──────────┬──────────┐
   ▼          ▼          ▼          ▼            ▼            ▼          ▼          ▼
Identity   Catalog     Quote    Application  Underwriting  Payment    Policy     Claims
 :8001      :8002      :8003      :8004        :8005        :8006      :8007      :8008
   │          │          │          │            │            │          │          │
 identity   catalog    quote    application  underwriting  payment    policy     claims   ← one PostgreSQL
   db         db         db         db           db           db         db         db       database each
```

- Every service is a separately runnable FastAPI app with its own container, port and **own PostgreSQL database** (one Postgres server, eight databases, eight credentials-free logical boundaries in the MVP — see §11).
- Services never read or write another service's database. Cross-service data is obtained over HTTP.
- Service-to-service calls use **internal endpoints** under `/internal/...`, authenticated by a shared `X-Service-Token` header. Internal endpoints are not exposed through the frontend proxy.
- Shared code lives in `libs/insurance_common` (JWT verification, DB session helper, health router, service HTTP client). It contains no domain tables.

### 4.1 Asynchronous messaging

RabbitMQ is **deferred**. The MVP uses synchronous, idempotent HTTP calls where an event bus would normally be used:

| Would-be event | MVP mechanism |
|---|---|
| `underwriting.decision_recorded` | Underwriting → `POST application/internal/applications/{id}/status` |
| `payment.succeeded` | Payment → `POST policy/internal/policies/issue` (idempotent per application) |
| `policy.issued` | Policy → `POST application/internal/applications/{id}/status` (ISSUED) |

Every receiver is idempotent, so retrying any call is safe. Moving to RabbitMQ later replaces the call sites, not the receivers.

## 5. Service responsibilities and APIs

All services expose `GET /health/live` (process up) and `GET /health/ready` (database reachable). Public endpoints are under `/api/v1`.

### Identity (`identity`)
Owns: `users` (email, password hash, role, region, display name).
- `POST /api/v1/auth/register` — client self-registration (role forced to `client`).
- `POST /api/v1/auth/login` — returns JWT (`sub`, `role`, `region`, `name`, `exp`).
- `GET /api/v1/auth/me`.
Seeds demo users at start-up.

### Product Catalog (`catalog`)
Owns: `plans` (code, name, tier, deductible, out-of-pocket max, coinsurance, benefits list, illustrative base monthly rate, active flag).
- `GET /api/v1/plans`, `GET /api/v1/plans/{id}` — public.
- `POST /api/v1/plans`, `PUT /api/v1/plans/{id}`, `POST /api/v1/plans/{id}/retire` — admin only.
- `GET /internal/plans/{id}` — for Quote.
Seeds three synthetic plans.

### Quote (`quote`)
Owns: `quotes` (plan snapshot, inputs, illustrative monthly premium, breakdown, expiry, owner).
- `POST /api/v1/quotes` — anonymous or authenticated; returns `illustrative: true` and a disclaimer.
- `GET /api/v1/quotes/{id}`.
- `GET /internal/quotes/{id}` — for Application.

Also owns `rating_factors` (age-band, coverage and region factors; illustrative test values seeded from `quote_service/rating.py`).
- `GET /api/v1/rating-factors` — public, for transparency.
- `PUT /api/v1/rating-factors` — admin only; values 0.10–5.00, `demo_acknowledged: true` required; records who changed what. Band boundaries, coverage types and regions are fixed.
- `POST /api/v1/quotes/preview` — staff pricing calculator: illustrative monthly/annual premium for every active plan for one profile. Nothing is stored. (Reads plans via Catalog `GET /internal/plans`.)

Illustrative rating rule (test values only): `premium = base_rate × age_factor × coverage_factor × region_factor`. No health inputs. Changing factors affects new quotes only; existing quotes, applications and policies keep the premium they were created with.

### Application (`application`)
Owns: `applications` (owner, quote snapshot, synthetic applicant details, region, status, status history), `info_requests` messages.
- `POST /api/v1/applications` (client) — from a valid, unexpired quote owned by or unclaimed by the caller.
- `GET /api/v1/applications` — clients: own; agents: own region; admins: all.
- `GET /api/v1/applications/{id}` — same scoping; out-of-scope returns 404.
- `POST /api/v1/applications/{id}/respond` (client) — answer an information request.
- `GET /internal/applications/{id}`, `POST /internal/applications/{id}/status` — for Underwriting, Payment, Policy. Status transitions are validated against the state machine.

### Underwriting (`underwriting`)
Owns: `reviews` (application id, reviewer, action, note, timestamp) — the audit trail of staff actions.
- `POST /api/v1/reviews/{application_id}/start`, `/request-info`, `/decision` (`APPROVED` | `DECLINED`, note required, `demo_acknowledged: true` required).
- `GET /api/v1/reviews/{application_id}`.
Staff only; agents limited to their region (checked against the Application service). **No automated decision logic exists.**

### Payment (`payment`) — mock sandbox
Owns: `payments` (application id, amount, status, idempotency key, sandbox reference), `webhook_events` (processed event ids).
- `POST /api/v1/payments` (client, `Idempotency-Key` header required) — creates a `PENDING` sandbox payment for an `APPROVED` application owned by the caller. Same key ⇒ same payment. A new key while a `PENDING` checkout is open returns that checkout. At most one `PENDING`-or-`SUCCEEDED` payment per application, enforced by a partial unique index.
- `POST /api/v1/payments/{id}/sandbox/simulate` (client) — `{"outcome": "success" | "failure"}`; the mock provider then delivers a signed webhook to the service itself.
- `POST /api/v1/payments/webhook` — mock-provider callback, HMAC-SHA256 signed (`X-Sandbox-Signature`). Duplicate `event_id`s are acknowledged and ignored; terminal payments never change state.
- `GET /api/v1/payments?application_id=` and `GET /internal/payments/{id}`.
On success, calls Policy to issue. If that call fails, the payment stays `SUCCEEDED` and `POST /api/v1/payments/{id}/retry-issuance` (or a repeated webhook) re-triggers the idempotent issuance.

### Policy (`policy`)
Owns: `policies` (policy number, application id **unique**, payment id, owner, plan snapshot, premium, effective dates, status).
- `POST /internal/policies/issue` — verifies independently with Application (status `APPROVED` or already `ISSUED`, owner match) and Payment (status `SUCCEEDED`, application match, amount) before inserting. Unique constraint on `application_id` guarantees one policy per application under concurrency; a repeat returns the existing policy.
- `GET /api/v1/policies` (own; staff by region/all), `GET /api/v1/policies/{id}`, `GET /internal/policies/{id}`.

### Claims (`claims`)
Owns: `claims` (policy id, owner, region, service date, synthetic description, claimed amount, status, history).
- `POST /api/v1/claims` (client) — policy must be active and owned by caller (checked with Policy).
- `GET /api/v1/claims`, `GET /api/v1/claims/{id}` — scoped like applications.
- `POST /api/v1/claims/{id}/status` (staff) — explicit demo status update with note.

## 6. Security design (MVP level)

- **Authentication:** Identity issues HS256 JWTs (`JWT_SECRET` from environment, 8-hour expiry). Every service verifies tokens locally with the shared secret. Passwords hashed with PBKDF2-SHA256 (stdlib) and per-user salt.
- **Authorization:** role checks per endpoint; record-level scoping (owner for clients, region for agents, all for admins). Out-of-scope records return 404 to avoid leaking existence.
- **Service-to-service:** `/internal/*` endpoints require `X-Service-Token`; the frontend proxy only forwards `/api/v1/*`.
- **Payment webhook:** HMAC signature over the raw body with `SANDBOX_WEBHOOK_SECRET`; constant-time comparison.
- **Data minimization:** no real PII/PHI fields, no health questionnaire, no card data. Forms carry "synthetic data only" notices.
- **Secrets:** only in `.env` (git-ignored); `.env.example` holds placeholders. Services refuse to start with the placeholder secrets unless `ALLOW_INSECURE_DEMO_SECRETS=true`, which the example sets explicitly for local demo.
- **CORS:** not needed — the browser talks to one origin via the proxy.

## 7. Idempotency and consistency

| Risk | Control |
|---|---|
| Client double-clicks Pay | `Idempotency-Key` header; unique index on `(owner, idempotency_key)` |
| Two different keys for same application | Reject new payment if one is `PENDING` or `SUCCEEDED` for that application |
| Provider retries webhook | `webhook_events.event_id` unique; terminal payment states immutable |
| Payment → Policy call retried | Policy `application_id` unique; issuance returns existing policy |
| Policy issued without approval/payment | Policy re-verifies both with the owning services, never trusts the caller's payload |

## 8. Frontend

React 18 + TypeScript + Vite + React Router. One app, two modules:
- `/` client module — Plans, Compare, Quote, Apply, My applications, Pay (sandbox), Policies, Claims.
- `/staff` staff module — Sign in, Applications queue (with coverage and premium), Application review, Policies (search, plan filter, premium totals), Claims queue, Plans & pricing (plan table, rating factors — editable by admins — and premium calculator).
Conventions, accessibility and UX rules are in `.claude/frontend/skill.md`.

## 9. Repository layout

```
SDD.md  README.md  .env.example  docker-compose.yml
libs/insurance_common/        shared helpers (no tables)
services/<name>/<name>_service/  FastAPI app per service (main.py, models.py, ...)
services/Dockerfile           one parametrised image definition
tests/                        cross-service pytest suite (in-process, SQLite)
scripts/run_local.py          run all services without Docker
scripts/smoke_test.py         end-to-end journey against running services
frontend/                     React + TS app
infra/postgres/init.sql       creates one database per service
.claude/frontend/skill.md
```

## 10. Implementation plan (as delivered)

1. Shared library: settings, JWT, DB helper, health router, service client. ✅
2. Identity + Catalog with seed data. ✅
3. Quote with illustrative rating; admin-editable rating factors and staff premium calculator. ✅
4. Application with state machine and scoping. ✅
5. Underwriting staff actions. ✅
6. Payment sandbox with idempotency and signed webhook. ✅
7. Policy issuance with independent verification. ✅
8. Claims. ✅
9. Cross-service pytest suite. ✅
10. Frontend client + staff modules, typecheck, build, unit tests. ✅
11. Docker Compose, README, `.env.example`. ✅

Later (not in MVP): RabbitMQ events + outbox, Alembic migrations, per-service DB credentials, refresh tokens, audit log service, document upload for claims, real provider sandbox integration.

## 11. Known compromises

- One PostgreSQL **server** with one **database per service**; all services connect with the same Postgres user. Boundaries are enforced by configuration and code review, not DB credentials.
- Schema created with `create_all` at start-up; no migrations.
- Synchronous HTTP instead of a message bus (see §4.1); no outbox, so a crash between payment success and issuance relies on the retry endpoint / webhook redelivery.
- Shared HS256 secret across services instead of asymmetric keys / JWKS.
- The mock provider lives inside the Payment service.
- Automated tests run services in-process against SQLite; Docker Compose uses PostgreSQL.
