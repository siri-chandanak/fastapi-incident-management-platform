# IncidentHub — System Architecture

**Repository:** fastapi-incident-management-platform  
**Purpose:** Incident tracking for engineering and DevOps teams.  
**Architecture:** Layered asynchronous FastAPI application with a server-rendered
frontend and externally managed object storage.

This document describes the implemented project design and intended deployment
topology. Exact routes, database constraints and state transitions are defined
by the checked-out source, migrations and generated OpenAPI schema. The
single-host EC2 deployment is a demonstration, not a high-availability claim.

## 1. Functional scope

- Register and authenticate users; support password recovery.
- Report, assign, filter, update and resolve incidents.
- Enforce administrator, engineer and reporter permissions.
- Maintain comments, screenshots and historical status transitions.
- Expose a Jinja2 dashboard and REST API.
- Record logs, request correlation IDs and Prometheus metrics.
- Validate the application through API, database and browser tests.

## 2. System context

```mermaid
flowchart LR
    Reporter["Reporter"] --> UI
    Engineer["Engineer"] --> UI
    Admin["Administrator"] --> UI
    UI["Browser / Jinja2 + JavaScript"] -->|HTTP API and JWT| App["IncidentHub FastAPI"]
    App --> DB[("PostgreSQL")]
    App --> Cache[("Redis rate limits")]
    App --> Storage[("Private S3 objects")]
    App -.->|Background email| Mail["SMTP provider"]
    Monitor["Prometheus"] -->|Read metrics| App
    CI["GitHub Actions"] -.->|Tests, audit and build| App
```

## 3. Logical application layers

```mermaid
flowchart TD
    Client["Browser or API client"] --> Middleware["Observability middleware"]
    Middleware --> Router["Versioned API routers / web routes"]
    Router --> Schemas["Pydantic validation"]
    Router --> Dependencies["Authentication and authorization dependencies"]
    Schemas --> Service["Service layer"]
    Dependencies --> Service
    Service --> Repo["Repository layer"]
    Repo --> ORM["Async SQLAlchemy"]
    ORM --> Pg[("PostgreSQL")]
    Service --> Storage["Attachment storage interface"]
    Storage --> Local["Local storage / S3-compatible adapter"]
    Storage --> S3[("Amazon S3")]
    Service --> Notifications["Background notification tasks"]
    Notifications --> SMTP["SMTP"]
    Dependencies --> RateLimiter["Rate limiter"]
    RateLimiter --> Redis[("Redis")]
```

| Layer | Primary responsibilities |
| --- | --- |
| Middleware | Correlation ID, structured request logs, duration and metrics |
| Routes | REST contracts, HTTP status codes and request orchestration |
| Pydantic schemas | Input validation and explicit serialized responses |
| Auth dependencies | JWT verification, active account and role checks |
| Service layer | Ownership checks, domain rules, coordinated transactions |
| Repositories | Database queries, persistence, stable filtering and pagination |
| SQLAlchemy | Async ORM sessions, relationships and database access |
| Storage | Validated object upload, retrieval and deletion through an abstraction |
| Background tasks | Best-effort email notifications without delaying the response |
| Jinja2 + JavaScript | Forms, dashboard, details and interactions with versioned API |

The separation keeps business rules independent from the frontend and reduces
storage/database coupling. Database work uses async sessions; synchronous
password hashing and Boto3 calls need bounded offloading so they do not block
the application event loop.

## 4. Repository map

The project uses a src-based Python layout:

```text
src/incident_platform/
  api/v1/               REST routers and endpoints
  core/                 Security, JWT, errors, rate limits, observability
  db/                   Async engine and session lifecycle
  models/               SQLAlchemy models
  repositories/         Persistence and queries
  schemas/              Pydantic requests and responses
  services/             Incident and authentication logic
  storage/              Attachment storage adapters
  cli/                  Administrative commands
  web/                  Frontend page routing
  templates/            Jinja2 pages
  static/               JavaScript and CSS
  config.py             Environment-driven settings
  main.py               FastAPI application and lifespan
migrations/             Alembic schema revisions
tests/                  Unit, integration and browser tests
deploy/                 Nginx, IAM policy and Prometheus configuration
docs/                   Architecture, deployment and verification evidence
.github/workflows/      CI
```

Check exact directory contents in the source tree. This is an architectural
map, not a generated inventory of every file.

## 5. Authentication and authorization

```mermaid
sequenceDiagram
    actor User
    participant API as Auth endpoint
    participant DB as User repository / PostgreSQL
    participant Crypto as Password and JWT services
    User->>API: Login email and password
    API->>DB: Retrieve normalized account
    API->>Crypto: Verify Argon2id password hash
    API->>API: Check account status
    API->>Crypto: Issue short-lived access token
    API-->>User: JWT access token
    User->>API: Bearer token on protected request
    API->>Crypto: Verify signature, claims and expiration
    API->>DB: Verify current account and authorization state
    API-->>User: Authorized response or 401 / 403 / 404
```

| Role | High-level permissions |
| --- | --- |
| Administrator | Manage roles and assignments; broad incident administration |
| Engineer | View engineering incidents; modify assigned incidents under domain rules |
| Reporter | Report and view own incidents; modify only permitted owned resources |

Authorization is enforced server-side on the resources themselves. A hidden
frontend button is not an access control. An unrelated reporter cannot read
another reporter's incident or download its attachment simply by guessing an
object or incident ID.

Public registration grants the restricted reporter role. Password reset
tokens are intended to be single-use, time-limited and stored in hashed
form. The JWT secret, database password and rate-limit HMAC secret are
separate settings. Rotating JWT credentials invalidates existing tokens.

## 6. Incident lifecycle

```mermaid
stateDiagram-v2
    [*] --> OPEN
    OPEN --> ACKNOWLEDGED
    ACKNOWLEDGED --> IN_PROGRESS
    IN_PROGRESS --> RESOLVED
    RESOLVED --> CLOSED
```

This is the normal workflow. Source-level transition rules, actor permissions,
exceptional administrative transitions and assignment restrictions are
authoritative. Every successful status change should persist the resulting
incident state and a corresponding history row in the same transaction.
Repeated assignments should not generate duplicate notifications.

## 7. Screenshot upload

```mermaid
sequenceDiagram
    actor User
    participant API as Attachment endpoint
    participant Service as Incident service
    participant Validate as Image validation
    participant S3 as Private object storage
    participant DB as PostgreSQL
    User->>API: Authenticated multipart PNG/JPEG/WebP
    API->>Service: Check actor and incident ownership
    Service->>Validate: Limit size, actual format and dimensions
    Validate-->>Service: Validated/re-encoded image
    Service->>S3: Store generated object key
    S3-->>Service: Storage result
    Service->>DB: Persist attachment metadata
    DB-->>Service: Commit
    Service-->>User: Attachment response
    Note over Service,S3: On database failure, attempt object cleanup
```

The application accepts validated PNG, JPEG and WebP attachments and enforces
a configured maximum file size (10 MiB in the project). Validate actual
decoded format, pixel count and content, not only the supplied file name or
MIME header. Generated object keys avoid user-provided paths.

Database transactions cannot atomically commit S3 writes. If a storage write
succeeds and a subsequent database operation fails, best-effort compensating
cleanup reduces orphan objects. A permanent deployment requires reconciliation
of orphan objects and records after partial failures.

Downloads must pass application authorization. Protect the bucket with Block
Public Access, encryption and narrowly scoped IAM. A real AWS deployment must
not retain a local S3 endpoint such as http://127.0.0.1:9000.

## 8. API design

The versioned REST API exposes authentication, user, incident, attachment,
comment and status-history resources. Representative routes:

| Method | Path |
| --- | --- |
| POST | /api/v1/auth/register |
| POST | /api/v1/auth/login |
| POST | /api/v1/auth/password-reset |
| GET | /api/v1/users/me |
| GET / POST | /api/v1/incidents |
| GET / PATCH / DELETE | /api/v1/incidents/{id} |
| PATCH | /api/v1/incidents/{id}/assignment |
| PATCH | /api/v1/incidents/{id}/status |
| GET | /api/v1/incidents/{id}/history |
| GET / POST | /api/v1/incidents/{id}/comments |
| GET / POST | /api/v1/incidents/{id}/attachments |
| GET | /api/v1/incidents/{id}/attachments/{attachment_id}/download |
| GET | /health/live |
| GET | /health/ready |

These are representative paths from the project development workflow, not a
substitute for the generated OpenAPI contract. Export the actual schema
to openapi.json and verify route methods, security, models, response status
codes and validation behavior against it.

Use bounded pagination with stable ordering; apply authorization before
filtering, sorting and pagination. Status, severity, assignee and time
filters limit query results. Validation failures return structured error
responses, and unexpected errors should not expose internal details.

## 9. Deployment topology

```mermaid
flowchart TB
    Browser["Developer browser"] -->|"SSH tunnel or verified HTTPS"| Nginx
    subgraph Host["Ubuntu EC2 or VPS"]
        Nginx["Nginx reverse proxy"]
        Nginx --> API
        subgraph DockerNetwork["Docker Compose private network"]
            API["FastAPI / Uvicorn"]
            DB[("PostgreSQL 16")]
            Redis[("Redis 7")]
            Alembic["One-off migration container"]
            Prom["Prometheus"]
            API --> DB
            API --> Redis
            Alembic --> DB
            Prom --> API
        end
    end
    API -->|"Signed HTTPS requests"| S3["Private AWS S3"]
```

- Expose only authorized SSH or HTTPS ingress.
- Bind API and Prometheus host ports to loopback; do not expose PostgreSQL or Redis.
- Apply Alembic once and verify success before service availability.
- Use an EC2 role for S3, or explicitly authorized lab credentials when necessary.
- Use the health endpoints and inspect Prometheus scrape status.
- Keep secret configuration outside the image and repository.
- Document the [EC2 deployment](deployment.md),
  [operations runbook](aws-operations.md) and [proposed ECS alternative](deployment-ecs.md).

## 10. CI and release quality gates

```mermaid
flowchart LR
    Commit["Git commit / PR"] --> Lint["Ruff"]
    Lint --> Migrate["Alembic against test PostgreSQL"]
    Migrate --> Tests["Pytest + coverage"]
    Tests --> Browser["Playwright"]
    Browser --> Audit["Dependency audit"]
    Audit --> Compose["Compose validation"]
    Compose --> Build["Docker image build"]
    Build --> Release["Reviewed release"]
```

Use isolated test databases, authenticated tests, mocked S3 tests and browser
automation. Review a specific security exception only while justified and
time-limited; do not suppress all audit findings. See security-exceptions.md.

## 11. Reliability and design trade-offs

| Decision | Benefit | Limitation |
| --- | --- | --- |
| Single deployable FastAPI service | Straightforward local and EC2 operations | Single-host failure domain |
| PostgreSQL transactions | Consistent incident state and audit history | External S3 writes need compensation |
| Redis rate limiting | Shared request counters | Availability dependency; document failure behavior |
| JWT access tokens | Stateless request credentials | Token theft/XSS and key rotation require controls |
| Local and S3 storage adapters | Development flexibility | Existing objects must be migrated before switching |
| FastAPI background tasks | Responsive request path | No durable delivery guarantee |
| One Uvicorn process and Prometheus | Straightforward in-process metric collection | Multi-worker/replica metrics need explicit handling |

Further production work: verified TLS for external services, durable
notification queue, content security review, reconciliation, load testing,
database recovery drills, monitored SLOs, multi-zone deployment and secure
credential rotation.

## 12. Verification status

Observed development evidence: authentication and incident creation succeeded,
browser E2E test passed, and direct AWS STS and S3 object CRUD smoke tests
succeeded. A local S3 attachment error was traced to stale endpoint
configuration; application-level retesting and the EC2 deployment should
be recorded in the deployment and operations evidence tables when complete.

Do not present example architecture diagrams as proof of a live cloud deployment.
