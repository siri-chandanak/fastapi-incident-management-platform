# Incident Management Platform — Step-by-Step Implementation

**Repository:** fastapi-incident-management-platform  
**Application:** IncidentHub  
**Difficulty:** Intermediate to Advanced  
**Scope:** 25 incremental implementation steps, from a basic FastAPI service to a production-oriented full-stack incident tracking application.

[![Incident Platform CI](https://github.com/siri-chandanak/fastapi-incident-management-platform/actions/workflows/ci.yaml/badge.svg)](https://github.com/siri-chandanak/fastapi-incident-management-platform/actions/workflows/ci.yaml)

This document records the implementation roadmap and practical verification procedure. The [main README](README.md) provides the finished application overview. Deployment validation results should be recorded separately; this roadmap is not proof that every cloud environment has been provisioned.

## Roadmap

| Phase | Steps | Engineering outcome |
| --- | --- | --- |
| Foundation | 1–5 | FastAPI, validation, async PostgreSQL, ORM models and migrations |
| Security | 6–10 | Registration, JWT, RBAC, password recovery and Redis rate limiting |
| Incident domain | 11–16 | CRUD, assignment, lifecycle, filtering, comments and screenshots |
| Storage and frontend | 17–20 | AWS S3, notifications, Jinja2 dashboard and incident details |
| Production engineering | 21–25 | Observability, testing, Docker, CI and AWS deployment documentation |

```mermaid
flowchart LR
    F["1–5: Foundation"] --> A["6–10: Auth and security"]
    A --> I["11–16: Incident domain"]
    I --> W["17–20: Cloud storage and web"]
    W --> P["21–25: Production engineering"]
```

## Before starting: environment and verification

Technology stack: Python 3.13, FastAPI, Pydantic, SQLAlchemy 2.x, asyncpg, PostgreSQL 16, Alembic, Redis, PyJWT, Argon2id, Jinja2, Boto3, Pillow, Docker, Nginx, Prometheus, Pytest, Playwright and GitHub Actions.

Commands in this guide use Windows PowerShell unless marked otherwise. Run from the repository root.

```powershell
git clone https://github.com/siri-chandanak/fastapi-incident-management-platform.git
cd fastapi-incident-management-platform
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
$env:INCIDENT_JWT_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(48))")
$env:INCIDENT_RATE_LIMIT_KEY_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(48))")
$env:INCIDENT_ATTACHMENT_BACKEND = "local"
```

On Linux/macOS, activate using `source .venv/bin/activate`. Use .env.example and the actual configuration models to confirm required settings. Persist unique development secrets privately if they must be reused across terminals.

For the completed application, start required development services:

```powershell
docker compose up -d postgres redis mailpit
docker compose ps
python -m alembic upgrade head
python -m uvicorn incident_platform.main:app --reload --host 127.0.0.1 --port 8000
```

If port 8000 is already occupied by the production Docker container, use 8002 and substitute that port in the API URLs. Browse /docs, /dashboard and /health/ready.

For database tests, use a **dedicated disposable test database**, never the production database. Run the create command only if incident_test_db does not already exist.

```powershell
docker compose exec postgres createdb -U incident_user incident_test_db
$env:INCIDENT_DB_NAME = "incident_test_db"
$env:INCIDENT_RUN_DB_TESTS = "1"
$env:INCIDENT_RUN_REDIS_TESTS = "1"
$env:INCIDENT_ATTACHMENT_BACKEND = "local"
python -m alembic upgrade head
```

Run these test commands in a separate terminal or restore development settings before restarting the normal application. Keep database and JWT configuration consistent with the intended environment. Do not commit any secret values or real incident data.

---

# Phase 1 — Application Foundation

## Step 1 — Project initialization and FastAPI application

**Objective:** Establish a maintainable Python application and development workflow.

**Implemented:**
- src-based package structure, pyproject.toml and editable installation.
- FastAPI application object and versioned routing foundation.
- Uvicorn development server, generated OpenAPI/Swagger documentation.
- Environment-driven configuration, Ruff and Pytest.

**Verify:**

```powershell
python -c "import incident_platform; print(incident_platform.__file__)"
ruff check .
python -m pytest -v
```

Open http://127.0.0.1:8000/docs after starting the application with the required dependencies.

**Learning outcome:** application lifecycle, packaging, routing and reproducible development setup.

## Step 2 — REST API, Pydantic validation and error handling

**Objective:** Build a predictable contract for reporting and retrieving incidents.

**Implemented:**
- Request/response schemas, severity validation and HTTP status codes.
- Path and query parameters, JSON bodies and API versioning.
- Centralized application, validation, HTTP and unexpected-error handling.
- Structured errors without leaking internal stack traces to clients.

Example incident request (authenticate first on the final version):

```http
POST /api/v1/incidents
Authorization: Bearer YOUR_ACCESS_TOKEN
Content-Type: application/json
```

```json
{
  "title": "Production API outage",
  "description": "Production API is returning HTTP 503 errors.",
  "severity": "P1"
}
```

Verify valid input succeeds and invalid title/description returns 422. For Windows, use Swagger UI or Invoke-RestMethod instead of copying Bash-style curl continuations into PowerShell.

**Learning outcome:** Strong API contracts, validation and predictable failure responses.

## Step 3 — Asynchronous PostgreSQL infrastructure

**Objective:** Replace temporary application data with durable relational storage.

**Implemented:**
- PostgreSQL 16 development service in Docker Compose.
- Async SQLAlchemy engine, asyncpg driver and session factory.
- Application startup/shutdown resource management.
- Environment-based connection settings and readiness checks.

```powershell
docker compose up -d postgres
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health/ready
```

Development database: 127.0.0.1:5433, incident_db. The completed readiness endpoint also checks Redis; ensure Redis is running when verifying the final version.

**Learning outcome:** Connection pools, asynchronous database I/O and dependency health.

## Step 4 — Database models and relationships

**Objective:** Define a relational schema for incident data and authentication.

Entities: User, Incident, Comment, Attachment, StatusHistory and PasswordResetToken. The later password recovery step introduces the reset-token model.

```mermaid
erDiagram
    USER ||--o{ INCIDENT : reports
    USER o|--o{ INCIDENT : assigned_to
    USER ||--o{ COMMENT : authors
    USER ||--o{ ATTACHMENT : uploads
    USER ||--o{ STATUS_HISTORY : changes
    USER ||--o{ PASSWORD_RESET_TOKEN : requests
    INCIDENT ||--o{ COMMENT : contains
    INCIDENT ||--o{ ATTACHMENT : contains
    INCIDENT ||--o{ STATUS_HISTORY : records
```

Typed ORM models, UUID IDs, foreign keys, timezone-aware timestamps, indexes and soft-deletion/audit design form the database foundation. See [Database Design](docs/database.md) for the logical schema and physical schema verification queries.

**Learning outcome:** Modeling entities, relationships and database integrity.

## Step 5 — Alembic database migrations

**Objective:** Version schema changes and make the database reproducible.

```powershell
python -m alembic current
python -m alembic heads
python -m alembic upgrade head
python -m alembic check
```

For new schema changes, generate and review the migration:

```powershell
python -m alembic revision --autogenerate -m "describe schema change"
python -m alembic upgrade head --sql
```

Review generated SQL before applying. Do not run destructive migration tests against a live database.

**Learning outcome:** Schema versioning, repeatable deployment and migration safety.

---

# Phase 2 — Authentication and Security

## Step 6 — User registration

**Objective:** Create user accounts safely.

- Normalize and validate email addresses.
- Hash passwords with Argon2id using bounded asynchronous offloading.
- Default public registrations to Reporter.
- Enforce database-level unique email constraints.
- Separate repository work from service transactions and response models.

```http
POST /api/v1/auth/register
```

```json
{
  "name": "Alice Smith",
  "email": "alice@example.com",
  "password": "example-only-long-password"
}
```

```powershell
python -m pytest tests/test_registration.py -v
```

Use the dedicated database test environment configured above. Verify valid registration, duplicate rejection and no password hash disclosure.

## Step 7 — JWT authentication

**Objective:** Authenticate clients and protect subsequent API requests.

- Verify Argon2id password hashes.
- Issue HS256 access tokens with expiration, issuer, audience and token type.
- Verify active account status and authentication-version claims.
- Return generic authentication failures.
- Use dummy password verification for unrecognized accounts.

```http
POST /api/v1/auth/login
GET /api/v1/users/me
Authorization: Bearer YOUR_ACCESS_TOKEN
```

The default access-token lifetime is 15 minutes. Generate an independent strong INCIDENT_JWT_SECRET and keep it outside version control.

**Verify:** Login returns a token; /users/me works with a valid token and rejects absent, invalid or expired credentials.

## Step 8 — Role-based access control

**Objective:** Enforce role and resource authorization on the server.

| Role | Main permissions |
| --- | --- |
| Administrator | User administration, assignment, broad incident management and deletion |
| Engineer | View active incidents and modify assigned incidents according to domain rules |
| Reporter | Create incidents, view owned incidents and modify permitted owned open incidents |

Bootstrap an administrator:

```powershell
python -m incident_platform.cli.create_admin --name "Platform Admin" --email admin@example.com
python -m pytest tests/test_rbac.py -v
```

Verify role checks, account deactivation, ownership filtering and rejection of cross-reporter access. Hiding UI controls alone is not authorization.

## Step 9 — Password recovery and email

**Objective:** Let users recover accounts without exposing sensitive token material.

- Expiring, single-use random tokens stored as digests.
- Generic password reset request response to reduce user enumeration.
- Transactional token consumption and password update.
- Authentication-version increment to invalidate older JWTs.
- Background email delivery and confirmation notifications.

```http
POST /api/v1/auth/password-reset
POST /api/v1/auth/password-reset/confirm
```

```powershell
docker compose up -d mailpit
python -m pytest tests/test_password_reset.py -v
```

Mailpit SMTP: 127.0.0.1:1025. Web interface: http://127.0.0.1:8025. Verify a reset link in the local inbox, token single-use behavior and invalidation of existing sessions. Real deployment requires separately configured secure SMTP and a valid reset URL.

## Step 10 — Redis distributed rate limiting

**Objective:** Protect authentication endpoints against repeated abusive requests.

- Async Redis client, atomic Lua operations and fixed time-window counters.
- Per-IP and per-account limits.
- HMAC-based rate-limit key pseudonymization.
- HTTP 429 with Retry-After on rate-limit violations.
- Fail-closed authentication response when Redis is unavailable.

```powershell
docker compose up -d redis
docker compose exec redis redis-cli ping
python -m pytest tests/test_rate_limit.py -v
```

Configure an independent INCIDENT_RATE_LIMIT_KEY_SECRET. All application replicas must share the applicable rate-limit namespace and secret.

Example documented policies: login 30 requests/minute per IP and 5 requests/5 minutes per account; registration and password recovery have their own limits. Inspect current configuration for exact values.

---

# Phase 3 — Incident Management Domain

## Step 11 — Database-backed incident CRUD

**Objective:** Persist and retrieve incidents through the service and repository layers.

| Method | Route |
| --- | --- |
| POST, GET | /api/v1/incidents |
| GET, PUT, PATCH, DELETE | /api/v1/incidents/{id} |

Server-controlled reporter ownership, initial OPEN status and initial history are written consistently. Deletion is administrator-restricted and soft-deletes records instead of removing their history.

```powershell
python -m pytest tests/test_incidents.py -v
```

Verify reporter creation, authenticated reads, permitted updates, filtering, ownership denial and soft deletion.

## Step 12 — Engineer assignment

**Objective:** Route responsibility to an eligible engineer.

```http
PATCH /api/v1/incidents/{id}/assignment
```

- Administrator-only assignment or unassignment.
- Validate target user role and active status.
- Lock the incident row while making the assignment.
- Restrict assignment on resolved or closed incidents.
- Preserve assignment-dependent editing permissions.

**Verify:** Assign an active engineer, reject unauthorized assignment, reject an ineligible target and verify assigned engineer access.

## Step 13 — Status transitions and audit history

**Objective:** Preserve consistent lifecycle state and traceability.

```mermaid
stateDiagram-v2
    [*] --> OPEN
    OPEN --> ACKNOWLEDGED
    ACKNOWLEDGED --> IN_PROGRESS
    IN_PROGRESS --> RESOLVED
    RESOLVED --> CLOSED
```

The diagram shows the normal lifecycle. Exceptional administrative transitions and actor rules are defined by the state machine.

```http
PATCH /api/v1/incidents/{id}/status
GET /api/v1/incidents/{id}/history
```

Status changes and corresponding history records persist in the same transaction. Verify valid and invalid transitions, actor history, concurrency protection and history pagination.

## Step 14 — Advanced filtering and pagination

**Objective:** Provide efficient and predictable incident retrieval.

- Severity, status, reporter, assignee, assigned/unassigned and date filters.
- Title/description text search.
- Limit-offset and keyset pagination.
- Stable timestamp/UUID sorting and next-page headers.
- Query-plan analysis and indexes aligned to access patterns.

```http
GET /api/v1/incidents?severity=P1&status=OPEN&limit=20&offset=0
```

**Verify:** Multiple pages do not miss or duplicate records in a stable dataset. Authorization must precede filters and pagination; verify a reporter cannot infer incidents belonging to another reporter.

## Step 15 — Incident comments

**Objective:** Support incident-related collaboration.

```http
POST /api/v1/incidents/{id}/comments
GET /api/v1/incidents/{id}/comments
PATCH /api/v1/incidents/{id}/comments/{comment_id}
DELETE /api/v1/incidents/{id}/comments/{comment_id}
```

Apply incident visibility checks, authenticated authorship, comment author/admin permissions and paginated retrieval.

**Verify:** Create/edit a permitted comment, reject unauthorized edits or reads, and ensure content validation and pagination are correct.

## Step 16 — Secure screenshot attachments

**Objective:** Upload and retrieve validated images without storing file bytes in PostgreSQL.

```http
POST /api/v1/incidents/{id}/attachments
GET /api/v1/incidents/{id}/attachments
GET /api/v1/incidents/{id}/attachments/{attachment_id}/download
```

- Multipart uploads, actual PNG/JPEG/WebP format verification, metadata normalization.
- 10 MiB size limit, 12 million pixel limit and animated-image rejection.
- Server-generated object keys, private filesystem storage and metadata records.
- Authenticated downloads and incident-level ownership checks.

```dotenv
INCIDENT_ATTACHMENT_BACKEND=local
INCIDENT_ATTACHMENT_DIRECTORY=var/attachments
```

```powershell
python -m pytest tests/test_attachments.py -v
```

**Verify:** Authorized upload/download, unsupported formats, oversize file, and unrelated reporter denial. Validate actual decoding behavior rather than MIME type alone.

---

# Phase 4 — Cloud Storage, Notifications and Frontend

## Step 17 — S3-compatible and AWS S3 attachment storage

**Objective:** Decouple file persistence from the application host.

- Storage protocol, local and S3-compatible adapters.
- Boto3 calls offloaded using bounded worker threads.
- Private object keys, storage-failure handling and compensation for failed metadata writes.
- Moto-backed S3 tests.

For local S3-compatible integration, verify service names first:

```powershell
docker compose config --services
docker compose up -d seaweedfs
```

The development workflow switched from MinIO to SeaweedFS. Use this command only if seaweedfs is present in compose.yaml, and configure its matching local credentials and endpoint.

For real Amazon S3:

```dotenv
INCIDENT_ATTACHMENT_BACKEND=s3
INCIDENT_S3_BUCKET=your-private-bucket-name
INCIDENT_S3_REGION=us-east-1
```

Omit INCIDENT_S3_ENDPOINT_URL and old SeaweedFS credentials for real AWS. Use the Boto3 credential chain; prefer an IAM role in deployed environments. Keep the bucket private. Migrate and verify existing objects before switching a populated database to a different backend.

```powershell
python -m pytest tests/test_s3_storage.py -v
```

**Observed troubleshooting:** a stale local endpoint caused HTTP 503 on application attachment upload even while direct AWS STS and S3 smoke tests succeeded. Correct the application's loaded endpoint and retest the actual upload.

## Step 18 — Background incident notifications

**Objective:** Inform relevant users of changes without delaying the primary response.

- FastAPI BackgroundTasks and the configured email service.
- Notify active recipients following successful assignment or status change.
- Deduplicate recipients, skip the acting user as appropriate.
- Avoid duplicate notifications on unchanged assignment.
- Do not send mail for rejected actions.

```powershell
python -m pytest tests/test_notifications.py -v
```

Use Mailpit to review local notification delivery. Best-effort background tasks are not a durable message queue; production reliability may require retries and a transactional outbox.

## Step 19 — Jinja2 authentication and incident dashboard

**Objective:** Expose the REST API through a usable web interface.

Pages: /login, /register, /forgot-password, /reset-password and /dashboard.

- Jinja2 inheritance, static CSS and JavaScript.
- Same-origin API client and session-scoped token storage.
- Incident creation form, filters, pagination and error feedback.
- Content security policy and safe DOM rendering.

```powershell
python -m pytest tests/test_web.py -v
```

Open http://127.0.0.1:8000/dashboard. Register and log in, then create an incident with a title of at least five characters and a description of at least ten.

## Step 20 — Incident details and full frontend workflow

**Objective:** Complete the interactive incident experience.

- Incident detail page with assignment and status controls.
- Comment form and history display.
- Attachment upload and authorized binary download.
- Role-aware controls and meaningful validation errors.
- Pagination and loading-state handling.

**Verify:** Register two reporters. Create an incident as the first, upload a synthetic PNG, retrieve the attachment, and confirm the second cannot access the first reporter's incident. Verify engineering and administrator actions according to their permissions.

Capture actual proof after the workflow passes: [screenshot checklist](docs/screenshots/README.md).

---

# Phase 5 — Production Engineering

## Step 21 — Observability and dependency health

**Objective:** Improve diagnosis of application behavior and failures.

- JSON structured request logs and X-Request-ID correlation.
- Request duration and route-level status metrics.
- Prometheus counter and histogram instrumentation.
- Application liveness and PostgreSQL/Redis readiness.

| Endpoint | Purpose |
| --- | --- |
| GET /health/live | Application liveness |
| GET /health/ready | PostgreSQL and Redis readiness |
| GET /metrics | Prometheus metrics |

Example PromQL:

```promql
up{job="incident-platform"}
sum(rate(incident_http_requests_total[5m]))
sum by (route) (incident_http_requests_total)
histogram_quantile(0.95, sum by (le) (rate(incident_http_request_duration_seconds_bucket[5m])))
```

Inspect logs and correlate failures with request IDs. Keep metrics on trusted monitoring networks. A readiness response does not establish that S3 uploads or SMTP work.

## Step 22 — Automated testing and browser integration

**Objective:** Test functionality, security and cloud adapter behavior before deployment.

- Pytest unit and authenticated integration tests.
- Dedicated PostgreSQL test database and Redis integration tests.
- Mocked S3 cloud operations.
- Playwright browser workflow and coverage reporting.
- Dependency security audit.

Use the disposable database settings from the prerequisite section:

```powershell
ruff check .
ruff format --check .
python -m pytest -v --cov=incident_platform --cov-report=term-missing --cov-report=html --cov-report=xml
```

For browser testing, install Chromium and start a separate test-database server:

```powershell
python -m playwright install chromium
$env:INCIDENT_DB_NAME = "incident_test_db"
$env:INCIDENT_ATTACHMENT_BACKEND = "local"
$env:INCIDENT_ATTACHMENT_DIRECTORY = ".e2e-attachments"
python -m uvicorn incident_platform.main:app --host 127.0.0.1 --port 8001 --no-access-log
```

In another activated terminal:

```powershell
$env:INCIDENT_RUN_BROWSER_TESTS = "1"
$env:INCIDENT_E2E_BASE_URL = "http://127.0.0.1:8001"
python -m pytest tests/e2e -v
python -m pip_audit
```

The local browser workflow previously passed; use a new test run to verify the current revision and actual coverage value.

## Step 23 — Production Docker containers and Nginx

**Objective:** Run the application and required infrastructure reproducibly.

- Non-root FastAPI container.
- PostgreSQL and Redis internal services and named volumes.
- One-shot Alembic migration service.
- Optional Prometheus monitoring overlay.
- Protected environment configuration.
- Nginx reverse-proxy configuration, bounded uploads and restricted metrics.

Create .env.production from .env.production.example; configure distinct database, Redis, JWT and rate-limit secrets before deployment.

```powershell
docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml config --quiet
docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml up -d --build
docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml ps -a
```

Expected: PostgreSQL and Redis healthy, migrate exits 0, API healthy and Prometheus running. Check production readiness at http://127.0.0.1:8000/health/ready and the target page at http://127.0.0.1:9090/targets.

If the API restarts, inspect its logs using the same Compose project and files. Missing INCIDENT_RATE_LIMIT_KEY_SECRET was previously identified as a startup failure. Do not delete volumes to fix configuration errors.

## Step 24 — GitHub Actions and dependency security

**Objective:** Establish automated quality gates.

```mermaid
flowchart LR
    Commit["Push / pull request"] --> Ruff
    Ruff --> Migrate["Migrations and schema check"]
    Migrate --> Tests["Pytest / coverage"]
    Tests --> Browser["Playwright"]
    Browser --> Audit["pip-audit"]
    Audit --> Compose["Compose validation"]
    Compose --> Image["Docker build"]
```

The workflow under .github/workflows/ci.yaml provisions test PostgreSQL and Redis, runs automated checks, audits dependencies and verifies the image build. The CI preparation step should generate independent JWT and Redis rate-limit secrets.

[View CI workflow runs](https://github.com/siri-chandanak/fastapi-incident-management-platform/actions).

The Pillow CVE-2026-137940 finding required a temporary, vulnerability-specific exception proposal. Review the actual mitigation evidence, approval and deadline in [Security Exceptions](docs/security-exceptions.md). A security exception is not a patch, and unrelated audit findings must remain blocking.

CI verifies quality and build readiness. Do not call this automatic production delivery unless a deployment workflow has also been implemented and tested.

## Step 25 — AWS deployment and release documentation

**Objective:** Demonstrate the complete application on cloud infrastructure and document a scalable alternative.

```mermaid
flowchart TD
    Browser["Operator browser"] -->|"SSH tunnel or verified HTTPS"| Proxy
    subgraph EC2["Ubuntu EC2 / VPS"]
        Proxy["Nginx"] --> API["FastAPI"]
        API --> Pg[("PostgreSQL")]
        API --> Redis[("Redis")]
        Prom["Prometheus"] --> API
        Migration["Alembic job"] --> Pg
    end
    API -->|"Private HTTPS storage requests"| S3[("Amazon S3")]
```

| Substep | Deliverable |
| --- | --- |
| 25.1 | Private S3 bucket and direct AWS credential/object CRUD smoke test |
| 25.2 | Full attachment upload/download and ownership verification |
| 25.3 | Ubuntu EC2 instance and restricted SSH/security group |
| 25.4 | Docker Compose build, successful migration, application health and EC2 S3 access |
| 25.5 | Nginx and private SSH tunnel, or verified public HTTPS |
| 25.6 | Prometheus scrape health, metrics and logs |
| 25.7 | Database backup/restore drill and rollback procedure |
| 25.8 | Proposed ECS Fargate architecture |
| 25.9 | Architecture, database, API and security documentation; actual screenshots/demo |
| 25.10 | Regression results, reviewed CI and GitHub release if ready |

**Deployment documentation:**
- [AWS EC2 / VPS deployment guide](docs/deployment.md)
- [AWS operations and troubleshooting runbook](docs/aws-operations.md)
- [ECS Fargate alternative](docs/deployment-ecs.md)

Direct AWS STS and S3 write/read/delete tests succeeded in the temporary playground. Confirm application-level S3 upload after correcting the endpoint configuration. Record actual EC2, Nginx, Prometheus, recovery and authorization verification results in the deployment guide before asserting the deployment was completed.

ECS Fargate is a proposed serverless-container alternative until provisioned and tested. The documented topology uses ECR, ALB, RDS, ElastiCache, private S3, Secrets Manager, IAM task roles and CloudWatch.

---

# Final Release Checklist

Use this checklist against actual current evidence, not just the existence of source files:

- [ ] Registration and login succeed; invalid or inactive accounts are denied.
- [ ] Two distinct reporters can work on their own incidents; unauthorized access is rejected.
- [ ] Engineer assignment, status transitions and history are correct.
- [ ] Comments, pagination and attachment validation work.
- [ ] Screenshot upload and authorized retrieval are verified against real S3.
- [ ] Alembic migrations and schema checks succeed on the intended databases.
- [ ] Ruff, API/integration tests, browser tests and dependency audit are reviewed.
- [ ] Production containers, proxy health and Prometheus scraping are verified.
- [ ] Database restoration is tested in a disposable database.
- [ ] OpenAPI and documentation reflect the checked-out revision.
- [ ] Actual screenshots and a sanitized demonstration are recorded.
- [ ] Latest GitHub Actions run passes; any exception has active, documented approval.
- [ ] A GitHub release is tagged only after validation.

## Documentation

| File | Purpose |
| --- | --- |
| [README.md](README.md) | Concise project overview and quick start |
| [Architecture](docs/architecture.md) | Component and request-flow diagrams |
| [Database](docs/database.md) | Entity relationships and schema verification |
| [Deployment](docs/deployment.md) | AWS EC2 and secure VPS deployment |
| [Operations](docs/aws-operations.md) | Monitoring, troubleshooting, backups and recovery |
| [ECS Fargate](docs/deployment-ecs.md) | Proposed managed-container alternative |
| [Security Exceptions](docs/security-exceptions.md) | Dependency risk decisions |
| [OpenAPI](docs/openapi.json) | Actual exported API schema |
| [Screenshots](docs/screenshots/README.md) | Real deployment evidence checklist |

## Engineering limitations

Single-host Docker Compose does not provide high availability. Background notification tasks are best-effort. S3 and PostgreSQL are separate systems with independent recovery requirements. Load testing, durable messaging, reconciliation, multi-zone failover and production disaster recovery require additional validation.

The AWS playground is temporary. Retain only sanitized demonstration evidence, revoke/delete authorized lab credentials, and clean up disposable resources when finished. Do not expose environment files, tokens or real incident data.
