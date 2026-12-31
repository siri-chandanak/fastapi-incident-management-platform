# Incident Management Platform (IncidentHub)

[![Incident Platform CI](https://github.com/siri-chandanak/fastapi-incident-management-platform/actions/workflows/ci.yaml/badge.svg)](https://github.com/siri-chandanak/fastapi-incident-management-platform/actions/workflows/ci.yaml)

A full-stack, production-oriented incident management platform for engineering, DevOps and SRE teams. Report incidents, assign responsible engineers, collaborate through comments, upload screenshots and maintain a consistent history of incident status changes.

The project demonstrates asynchronous backend engineering, secure resource-level authorization, relational database design, cloud object storage, automated testing, containerized deployment and application observability.

## Overview

| Capability | Implementation |
| --- | --- |
| Incident management | CRUD, severity, assignment, status transitions, comments and audit history |
| Security | Argon2id, JWT, role-based and resource-level authorization, password recovery |
| Data access | Async SQLAlchemy, PostgreSQL, Alembic, repositories and service transactions |
| Attachments | Validated screenshots, private local or Amazon S3 storage |
| Reliability | Redis rate limiting, health checks, structured logs and Prometheus |
| Quality engineering | Ruff, Pytest, Moto, Playwright, coverage and dependency auditing |
| Deployment | Docker Compose, Nginx, EC2/VPS deployment guide and proposed ECS Fargate alternative |

## Application Demo

The Jinja2 dashboard supports authenticated incident reporting, filtering, assignment, comments, status history and screenshot uploads/downloads.

- [Application screenshot checklist](docs/screenshots/README.md)
- [AWS deployment and validation guide](docs/deployment.md)

<!-- Add the following images after capturing and sanitizing the actual screenshots.
![Incident dashboard](docs/screenshots/01-dashboard.png)
![Incident details](docs/screenshots/02-incident-details.png)
![Amazon S3 integration](docs/screenshots/04-aws-s3.png)
![Prometheus monitoring](docs/screenshots/05-prometheus.png)
![GitHub Actions](docs/screenshots/06-github-actions.png)
-->

## System Architecture

```mermaid
flowchart TB
    Browser["Browser / Jinja2 + JavaScript"] --> Proxy["Nginx (deployment)"]
    Proxy --> API["FastAPI / REST API"]
    API --> Security["JWT, RBAC and ownership checks"]
    Security --> Services["Service layer"]
    Services --> Repo["Repository layer"]
    Repo --> DB[("PostgreSQL")]
    API --> Limiter["Rate limiter"]
    Limiter --> Redis[("Redis")]
    Services --> Storage["Attachment storage interface"]
    Storage --> S3[("Private S3 / local storage")]
    Services -.-> Tasks["Background notifications"]
    Tasks -.-> SMTP["SMTP / Mailpit"]
    Prom["Prometheus"] -->|Scrape metrics| API
    CI["GitHub Actions"] -.->|Quality checks and image build| API
```

Business rules reside in the service layer, persistence is delegated to repositories, and Pydantic schemas validate inputs and serialize responses. PostgreSQL is the source of truth for incident data and attachment metadata. The storage adapter handles image contents, while Redis provides shared rate-limit state.

See [System Architecture](docs/architecture.md) for request flows, security boundaries and design trade-offs.

## Technology Stack

| Layer | Tools |
| --- | --- |
| Backend | Python 3.13, FastAPI, Pydantic, Uvicorn |
| Database | PostgreSQL 16, SQLAlchemy 2.x, asyncpg, Alembic |
| Authentication | PyJWT (HS256), Argon2id |
| Rate limiting | Redis, asynchronous client, atomic Lua scripts |
| Frontend | Jinja2, HTML, CSS and JavaScript |
| File storage | Boto3, AWS S3, SeaweedFS for local S3-compatible testing, Pillow |
| Email | SMTP, Mailpit for local testing |
| Observability | Prometheus, structured JSON logs, X-Request-ID |
| Testing | Pytest, HTTPX, Moto, Playwright, pytest-cov |
| DevOps | Docker, Docker Compose, Nginx, GitHub Actions, Dependabot |

## Core Features

### Incident workflow

- Create incidents with P1–P4 severity, search and filter by status, assignment and time.
- Assign or unassign eligible engineers; enforce role-specific modification permissions.
- Record authorized status transitions and actor/timestamp history.
- Preserve soft-deleted incidents and related audit records.
- Support limit-offset and keyset pagination with deterministic ordering.
- Manage comments and securely upload/download screenshot attachments.
- Send best-effort background notifications for relevant assignment and status changes.

Normal lifecycle (exceptional administrative transitions are subject to the implemented state machine):

```mermaid
stateDiagram-v2
    [*] --> OPEN
    OPEN --> ACKNOWLEDGED
    ACKNOWLEDGED --> IN_PROGRESS
    IN_PROGRESS --> RESOLVED
    RESOLVED --> CLOSED
```

### Authentication and authorization

- Public registration creates a Reporter account; administrator provisioning is explicit.
- Argon2id password hashing and short-lived JWTs with signature, expiry, issuer and audience validation.
- Hashed, single-use password recovery tokens, generic reset responses and authentication-version invalidation.
- Redis-backed authentication rate limiting; fail-closed handling during Redis outages.
- Authorization enforced in the API and service layer before retrieving or mutating resources.

| Role | Incident access |
| --- | --- |
| Administrator | Manage users, assign engineers, administer incidents and soft-delete records |
| Engineer | View active incidents and modify assigned incidents according to the state machine |
| Reporter | Report incidents, view owned incidents and make permitted changes to owned open incidents |

Additional comment and attachment permissions are governed by incident visibility, resource ownership and the service rules.

## Quick Start — Local Development

### Prerequisites

- Python 3.13
- Docker Desktop or Docker Engine with the Compose plugin
- Git

Clone the repository and create the virtual environment:

```powershell
git clone https://github.com/siri-chandanak/fastapi-incident-management-platform.git
cd fastapi-incident-management-platform
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

On Linux/macOS, activate with `source .venv/bin/activate`.

### 1. Configure environment variables

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
$env:INCIDENT_JWT_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(48))")
$env:INCIDENT_RATE_LIMIT_KEY_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(48))")
$env:INCIDENT_ATTACHMENT_BACKEND = "local"
```

Review `.env` against `.env.example` and `src/incident_platform/config.py`. Persist unique development secrets privately when needed to keep them consistent across sessions. Do not commit actual secrets or credentials.

### 2. Start dependencies and migrate the database

```powershell
docker compose up -d postgres redis mailpit
docker compose ps
python -m alembic upgrade head
python -m alembic check
```

| Development service | Endpoint |
| --- | --- |
| PostgreSQL | 127.0.0.1:5433 (incident_db) |
| Redis | 127.0.0.1:6379 |
| Mailpit SMTP | 127.0.0.1:1025 |
| Mailpit web UI | http://127.0.0.1:8025 |

### 3. Create an administrator and run the application

```powershell
python -m incident_platform.cli.create_admin --name "Platform Admin" --email admin@example.com
python -m uvicorn incident_platform.main:app --reload --host 127.0.0.1 --port 8000
```

The admin command prompts for a password. If port 8000 is already occupied by the production Docker container, use `--port 8002` and update the URLs below.

| URL | Purpose |
| --- | --- |
| [http://127.0.0.1:8000/dashboard](http://127.0.0.1:8000/dashboard) | Incident dashboard |
| [http://127.0.0.1:8000/login](http://127.0.0.1:8000/login) | Authentication |
| [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) | Swagger UI |
| [http://127.0.0.1:8000/openapi.json](http://127.0.0.1:8000/openapi.json) | Generated API schema |

## REST API

The versioned API uses JSON requests and responses, HTTP status codes, Pydantic validation and a structured error envelope. Protected operations require `Authorization: Bearer <access_token>`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | /api/v1/auth/register | Register user |
| POST | /api/v1/auth/login | Authenticate |
| POST | /api/v1/auth/password-reset | Request password reset |
| POST | /api/v1/auth/password-reset/confirm | Confirm password reset |
| GET | /api/v1/users/me | Current user |
| GET, POST | /api/v1/incidents | List / create incidents |
| GET, PUT, PATCH, DELETE | /api/v1/incidents/{id} | Retrieve / update / soft-delete |
| PATCH | /api/v1/incidents/{id}/assignment | Manage assignment |
| PATCH | /api/v1/incidents/{id}/status | Change status |
| GET | /api/v1/incidents/{id}/history | Status history |
| GET, POST | /api/v1/incidents/{id}/comments | List / add comments |
| PATCH, DELETE | /api/v1/incidents/{id}/comments/{comment_id} | Modify / remove comment |
| GET, POST | /api/v1/incidents/{id}/attachments | List / upload attachments |
| GET | /api/v1/incidents/{id}/attachments/{attachment_id}/download | Authorized download |

Example incident creation request to `POST /api/v1/incidents`:

```json
{
  "title": "Production API outage",
  "description": "Production API is returning HTTP 503 responses.",
  "severity": "P1"
}
```

Example filtered query: `GET /api/v1/incidents?severity=P1&status=OPEN&limit=20&offset=0`.

The authenticated user is assigned as the reporter by the server. The actual API contract is generated by FastAPI; export it from the running application:

```powershell
Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8000/openapi.json" -OutFile "docs/openapi.json"
```

## Database Design and Migrations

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

The data model uses UUID identifiers, foreign keys, database constraints, composite indexes, timezone-aware timestamps and incident soft deletion. Domain transactions maintain consistency between incident state and history. Screenshots live outside PostgreSQL; the Attachment entity holds object references and metadata.

Migration commands (review the target database before applying changes):

```bash
python -m alembic revision --autogenerate -m "describe schema change"
python -m alembic upgrade head --sql
python -m alembic upgrade head
python -m alembic check
```

See [Database Design](docs/database.md) for the entity dictionary, transaction strategy and queries for verifying actual physical indexes and constraints.

## Attachment Storage

Uploads accept PNG, JPEG and WebP screenshots, with a maximum 10 MiB file size, 12 million pixel limit, actual image format verification, animation rejection and normalization. The server generates object keys. Attachments are private and downloads are controlled by application authorization.

### Local storage

```dotenv
INCIDENT_ATTACHMENT_BACKEND=local
INCIDENT_ATTACHMENT_DIRECTORY=var/attachments
```

For local S3-compatible integration, verify the current Compose services using `docker compose config --services`; the project's development workflow switched to SeaweedFS. If configured, use `docker compose up -d seaweedfs` and the local endpoint `http://127.0.0.1:9000` with its matching development credentials.

### Real Amazon S3

```dotenv
INCIDENT_ATTACHMENT_BACKEND=s3
INCIDENT_S3_BUCKET=your-private-bucket-name
INCIDENT_S3_REGION=us-east-1
```

Omit `INCIDENT_S3_ENDPOINT_URL` and local S3-compatible credentials. Boto3 uses its AWS credential provider chain; prefer an IAM role for deployment. Keep S3 Block Public Access enabled. See [example bucket-scoped IAM policy](deploy/aws/s3-policy.example.json).

Existing attachment records and object contents must be migrated and verified before switching storage backends. A storage backend switch does not copy existing objects automatically.

## AWS and Docker Deployment

The production Compose stack contains FastAPI, PostgreSQL, Redis and a one-shot Alembic migration service. The API runs as a non-root user. An optional monitoring overlay provides Prometheus. Database and Redis ports remain private.

Create `.env.production` from `.env.production.example`, configure unique DB, Redis, JWT and rate-limit secrets, then validate and launch:

```bash
docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml config --quiet
docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml up -d --build
docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml ps -a
```

Use Nginx for ingress and TLS on a controlled public domain, or an encrypted SSH tunnel for a private EC2 demonstration. Keep the API and Prometheus host ports on loopback and do not expose database or Redis ports publicly.

- [AWS EC2 / VPS deployment](docs/deployment.md): provisioning, IAM, configuration, Docker, Nginx and secure access.
- [AWS operations runbook](docs/aws-operations.md): troubleshooting, S3 smoke testing, backups, recovery and rollback.
- [ECS Fargate alternative](docs/deployment-ecs.md): proposed ECR, ALB, RDS, ElastiCache, task roles, Secrets Manager and CloudWatch architecture.

## Monitoring and Observability

| Endpoint | Purpose |
| --- | --- |
| GET /health/live | Application liveness |
| GET /health/ready | PostgreSQL and Redis dependency readiness; HTTP 503 when unavailable |
| GET /metrics | Prometheus metrics; restrict access in deployed environments |

Readiness is not a guarantee of S3 operations or SMTP delivery. Prometheus scrapes the internal Compose target `api:8000`. Use the localhost-bound monitoring UI at http://127.0.0.1:9090 when the monitoring overlay is running.

Example PromQL queries:

```promql
up{job="incident-platform"}
sum(rate(incident_http_requests_total[5m]))
sum by (route) (incident_http_requests_total)
histogram_quantile(0.95, sum by (le) (rate(incident_http_request_duration_seconds_bucket[5m])))
```

Structured JSON logs include the request correlation ID, HTTP route, method, response status and duration. Do not log passwords, JWTs or sensitive query parameters.

## Testing and Code Coverage

The test suite covers unit tests, authenticated PostgreSQL integration tests, Redis rate limiting, resource ownership, mocked S3 and browser automation.

Run basic checks:

```powershell
ruff check .
ruff format --check .
python -m pytest -v
```

For database integration tests, create a **disposable** test database if it does not exist; never point destructive tests at the application database.

```powershell
docker compose exec postgres createdb -U incident_user incident_test_db
$env:INCIDENT_DB_NAME = "incident_test_db"
$env:INCIDENT_RUN_DB_TESTS = "1"
$env:INCIDENT_RUN_REDIS_TESTS = "1"
$env:INCIDENT_ATTACHMENT_BACKEND = "local"
python -m alembic upgrade head
python -m pytest -v --cov=incident_platform --cov-report=term-missing --cov-report=html --cov-report=xml
```

Browser tests use a separate application process and the disposable test database. Install Chromium, then start the test server:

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

Use the generated coverage report for the measured result; do not invent a coverage percentage. Review [security exceptions](docs/security-exceptions.md) if an audit reports an unresolved dependency vulnerability.

## Continuous Integration and Security

[GitHub Actions](https://github.com/siri-chandanak/fastapi-incident-management-platform/actions) runs Ruff, Alembic migrations and schema checks, API/integration tests, Playwright, coverage reporting, pip-audit, Compose validation and Docker image build verification. Dependabot supports dependency updates.

Key application controls include least-privilege roles, resource ownership authorization, hashed password/reset credentials, distributed rate limits, bounded image processing, private storage, and trusted proxy configuration.

The security audit remains enabled. CVE-specific exceptions require a documented justification, mitigation verification and an expiration date; see [Security Exceptions](docs/security-exceptions.md). CI is not an automated production release pipeline.

## Documentation

| Document | Content |
| --- | --- |
| [Architecture](docs/architecture.md) | Context, components, workflows and design trade-offs |
| [Database](docs/database.md) | Logical schema, migrations, constraints and indexes |
| [AWS Deployment](docs/deployment.md) | EC2, S3, IAM, Docker and Nginx |
| [AWS Operations](docs/aws-operations.md) | Monitoring, troubleshooting, backup and recovery |
| [ECS Fargate](docs/deployment-ecs.md) | Proposed managed container architecture |
| [Security Exceptions](docs/security-exceptions.md) | Dependency risk register |
| [OpenAPI](docs/openapi.json) | Exported REST API contract (generate from the running app first) |
| [Screenshot Evidence](docs/screenshots/README.md) | Actual application and deployment evidence checklist |

## Project Status and Limitations

- Implemented development modules: REST API, authentication/RBAC, incident lifecycle, comments, attachments, frontend, monitoring, tests and production container configuration.
- Observed verification: local authenticated incident creation, browser end-to-end test and direct AWS S3 connectivity / object write, read and delete.
- Cloud deployment validation: record EC2 service health, application-level S3 uploads/downloads and authorization checks, monitoring and restore results in the deployment documentation.
- ECS Fargate is a proposed deployment alternative, not a claim of a provisioned environment.
- The single-host demonstration does not establish high availability; durable background notification delivery, load testing, object reconciliation and disaster recovery require further work.

A KodeKloud playground is a temporary learning environment. Use synthetic data, do not store real incident details or secrets in the repository, and delete authorized disposable cloud resources and lab credentials after validation.
