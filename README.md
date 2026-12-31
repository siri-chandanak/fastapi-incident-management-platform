# Incident Management Platform

A full-stack incident tracking platform for engineering
and DevOps teams.

## Technology Stack

- Python
- FastAPI
- PostgreSQL
- SQLAlchemy
- Redis
- AWS S3
- Jinja2
- Docker
- GitHub Actions

## Local Development

### Install dependencies

pip install -e ".[dev]"

### Run the application

python -m uvicorn incident_platform.main:app --reload

### Run tests

python -m pytest -v

## API Documentation

http://localhost:8000/docs

## Database Infrastructure

The application uses PostgreSQL 16 with SQLAlchemy
asynchronous database access and asyncpg.

### Start PostgreSQL

docker compose up -d postgres

### Check database status

docker compose ps

### Stop infrastructure

docker compose down

### Database connection

Host: 127.0.0.1
Port: 5433
Database: incident_db

Credentials are configured through environment variables.
Copy .env.example to .env before starting the application.

## Health Endpoints

- GET /health/live: Application liveness
- GET /health/ready: Database readiness

The readiness endpoint returns HTTP 503 when PostgreSQL
is unavailable.

## Database Models

The application uses SQLAlchemy 2.0 typed ORM models:

- User
- Incident
- Comment
- Attachment
- StatusHistory
- PasswordResetToken

Database design includes:

- UUID primary keys
- Foreign key relationships
- Database-level constraints
- Composite indexes
- Timezone-aware timestamps
- Incident soft-deletion support
- Incident status audit history
- Secure password recovery token storage

Database schema changes are managed through Alembic.

## Database Migrations

Database schema migrations are managed using Alembic.

### Generate a migration

```bash
python -m alembic revision --autogenerate -m "description"
```

### Review migration SQL

```bash
python -m alembic upgrade head --sql
```

### Apply migrations

```bash
python -m alembic upgrade head
```

### Check schema consistency

```bash
python -m alembic check
```

### PostgreSQL Integration Tests

Create and migrate the dedicated test database:

```bash
docker compose exec postgres createdb -U incident_user incident_test_db

INCIDENT_DB_NAME=incident_test_db python -m alembic upgrade head
```

Run all tests:

```bash
INCIDENT_RUN_DB_TESTS=1 python -m pytest -v
```

Integration tests roll back their transactions after completion.
Destructive migration tests must only be performed against
the disposable test database.

## User Registration

Endpoint:

POST /api/v1/auth/register

Example request:

```json
{
  "name": "Alice Smith",
  "email": "alice@example.com",
  "password": "example-only-long-password"
}
```

Features:

- Email validation and normalization
- Argon2id password hashing
- Bounded asynchronous password hashing execution
- Reporter role assigned by default
- Database-enforced email uniqueness
- Concurrent duplicate registration protection
- Repository and service layers
- Service-level transaction management
- Explicit response schemas
- PostgreSQL-backed registration integration tests

### Run registration integration tests

```bash
INCIDENT_RUN_DB_TESTS=1 python -m pytest tests/test_registration.py -v
```

## JWT Authentication

The application supports JWT-based authentication
using PyJWT and HS256 signatures.

### Login

POST /api/v1/auth/login

```json
{
  "email": "alice@example.com",
  "password": "example-only-long-password"
}
```

### Current user

GET /api/v1/users/me

Required header:

Authorization: Bearer YOUR_ACCESS_TOKEN

### Authentication Features

- Argon2id password verification
- JWT signature verification
- Expiration validation
- Issuer and audience validation
- Access token type validation
- Current account status validation
- Generic authentication failure responses
- Dummy password verification for unknown accounts
- No credentials returned in user responses

The default access token lifetime is 15 minutes.

Generate a signing secret before running the application:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Configure INCIDENT_JWT_SECRET in the local environment.
Never commit signing secrets to GitHub.

## Role-Based Access Control

The platform supports three roles:

- Administrator
- Engineer
- Reporter

All publicly registered users receive the Reporter role.

Administrators can manage user roles and account
activation status.

Reporters can only view their own incidents.
Engineers can view all incidents and edit assigned
incidents.

Incident deletion is restricted to administrators.

### Bootstrap Administrator

```bash
python -m incident_platform.cli.create_admin --name "Platform Admin" --email admin@example.com
```

The command prompts interactively for the password.

### Authorization Features

- JWT authentication on protected endpoints
- Role-based authorization dependencies
- Resource-level ownership checks
- Server-controlled incident ownership
- Account deactivation enforcement
- Privilege escalation prevention
- Coordinated administrator mutation transactions
- Authorization before filtering and pagination
- PostgreSQL-backed security integration tests

### Run RBAC Tests

```bash
INCIDENT_RUN_DB_TESTS=1 python -m pytest tests/test_rbac.py -v
```

## Password Recovery

The application supports secure email-based password recovery
using cryptographically random, single-use reset tokens.

### Request Password Reset

POST /api/v1/auth/password-reset

```json
{
  "email": "alice@example.com"
}
```

Returns HTTP 202 Accepted with a generic response regardless
of whether the account exists.

### Confirm Password Reset

POST /api/v1/auth/password-reset/confirm

```json
{
  "token": "YOUR_PASSWORD_RESET_TOKEN",
  "new_password": "example-only-new-password",
  "confirm_password": "example-only-new-password"
}
```

Returns HTTP 200 after successfully resetting the password.

### Password Recovery Features

- Cryptographically secure 256-bit random tokens
- SHA-256 hashed reset token storage
- Configurable token expiration
- Single-use token enforcement
- Argon2id password hashing
- Generic responses to reduce account enumeration
- Transactional password updates
- PostgreSQL row-level locking
- Concurrent token consumption protection
- Invalidation of outstanding reset tokens
- JWT session invalidation using authentication versions
- Background email delivery
- Password change confirmation emails

The default password-reset token lifetime is 15 minutes.

### Local Email Infrastructure

Mailpit provides a local SMTP server and web interface
for testing email delivery without external email providers.

Start Mailpit:

```bash
docker compose up -d mailpit
```

Service configuration:

| Service | Address |
|---|---|
| SMTP | 127.0.0.1:1025 |
| Mailpit Web UI | http://127.0.0.1:8025 |

### Email Configuration

```dotenv
INCIDENT_SMTP_HOST=127.0.0.1
INCIDENT_SMTP_PORT=1025
INCIDENT_SMTP_FROM=no-reply@example.com
INCIDENT_SMTP_TIMEOUT_SECONDS=10
INCIDENT_PASSWORD_RESET_TOKEN_MINUTES=15
```

The local SMTP configuration is intended for development only.
Production deployments require secure, authenticated email delivery.

### Session Invalidation

Each user has an authentication version stored in PostgreSQL.
JWT access tokens include the corresponding version claim.

A successful password reset increments the authentication
version, invalidating previously issued access tokens.

### Run Password Recovery Tests

```bash
INCIDENT_RUN_DB_TESTS=1 python -m pytest tests/test_password_reset.py -v
```

Tests cover:

- Successful password recovery
- Unknown email responses
- Expired tokens
- Single-use token enforcement
- Password confirmation validation
- Outstanding token invalidation
- Previous JWT invalidation
- Concurrent password-reset requests

## Redis and Distributed Rate Limiting

The application uses Redis to enforce distributed rate limits
on authentication endpoints across multiple application workers
and instances.

Rate limiting is implemented using asynchronous Redis clients,
atomic Lua scripts, and fixed-duration expiration windows.

### Start Redis

```bash
docker compose up -d redis
```

Verify Redis connectivity:

```bash
docker compose exec redis redis-cli ping
```

Expected response:

```text
PONG
```

### Redis Configuration

Generate a dedicated rate-limit key secret:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Configure the following environment variables:

```dotenv
INCIDENT_REDIS_URL=redis://127.0.0.1:6379/0
INCIDENT_REDIS_MAX_CONNECTIONS=32
INCIDENT_REDIS_TIMEOUT_SECONDS=2
INCIDENT_RATE_LIMIT_NAMESPACE=incident-platform:rl:v1
INCIDENT_RATE_LIMIT_KEY_SECRET=YOUR_GENERATED_SECRET
```

Never commit actual secrets to version control.

All application instances must use the same rate-limit namespace
and key secret to enforce shared limits.

### Rate-Limiting Policies

| Endpoint | Per-IP Limit | Per-Account Limit |
|---|---|---|
| Registration | 10 per 15 minutes | 3 per hour |
| Login | 30 per minute | 5 per 5 minutes |
| Password reset request | 10 per 15 minutes | 3 per 15 minutes |
| Password reset confirmation | 20 per 15 minutes | Not applicable |

Requests must satisfy all applicable rate-limiting policies.

### Rate-Limiting Features

- Distributed request counters
- Asynchronous Redis connection pooling
- Atomic Lua script execution
- Fixed-window rate limiting
- Automatic counter expiration
- IP-based request throttling
- Account-based request throttling
- Login brute-force protection
- Registration abuse protection
- Password-reset email abuse protection
- HMAC-SHA256 identifier pseudonymization
- Endpoint-specific rate-limiting dependencies
- Fail-closed behavior during Redis outages
- Concurrent request protection
- Centralized exception handling

### Rate Limit Exceeded

Requests exceeding configured limits receive:

HTTP 429 Too Many Requests

Response headers:

```http
Retry-After: 60
```

Example response:

```json
{
  "error": {
    "code": "RATE_LIMIT_EXCEEDED",
    "message": "Too many requests. Please try again later.",
    "details": null
  }
}
```

The Retry-After value depends on the remaining window duration.

### Redis Failure Handling

Authentication endpoints use a fail-closed policy.

If Redis becomes unavailable, protected authentication
endpoints return HTTP 503 Service Unavailable rather than
allowing unrestricted authentication attempts.

### Run Redis Integration Tests

```bash
INCIDENT_RUN_DB_TESTS=1 INCIDENT_RUN_REDIS_TESTS=1 python -m pytest tests/test_rate_limit.py -v
```

Tests cover:

- Rate-limit enforcement
- Identifier isolation
- Counter expiration
- Distributed concurrent requests
- Redis outage handling
- Registration rate limiting
- Login rate limiting
- Password-reset rate limiting
- Password-reset confirmation rate limiting

### Production Considerations

The current Redis configuration is intended for local development.

Production deployments should consider:

- Redis authentication and TLS
- High availability and persistence
- Trusted reverse-proxy configuration
- Monitoring and alerting
- Adaptive rate-limiting thresholds
- Global request volume protection
- Memory capacity management

## Database-Backed Incident Management

The application provides persistent incident management using
PostgreSQL, asynchronous SQLAlchemy, and repository and service
layers.

### Incident API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | /api/v1/incidents | Create incident |
| GET | /api/v1/incidents | List incidents |
| GET | /api/v1/incidents/{id} | Retrieve incident |
| PUT | /api/v1/incidents/{id} | Replace editable incident fields |
| PATCH | /api/v1/incidents/{id} | Partially update incident |
| DELETE | /api/v1/incidents/{id} | Soft-delete incident |

All incident endpoints require JWT authentication.

### Create an Incident

POST /api/v1/incidents

```json
{
  "title": "Production API outage",
  "description": "Production API is returning HTTP 503 errors.",
  "severity": "P1"
}
```

The application automatically assigns the authenticated user
as the incident reporter and initializes the status to OPEN.

### Incident Filtering and Pagination

```http
GET /api/v1/incidents?severity=P1&status=OPEN&limit=20&offset=0
```

Incident results are sorted by creation timestamp and UUID
in descending order.

### Incident Management Features

- PostgreSQL-backed incident persistence
- Asynchronous SQLAlchemy queries
- Repository and service architecture
- JWT authentication
- Role-based access control
- Server-controlled incident ownership
- SQL-level ownership filtering
- Service-level transaction management
- PostgreSQL row-level locking
- Initial incident status audit history
- Soft deletion
- Severity and status filtering
- Stable sorting
- Limit-offset pagination
- Request and response validation
- Centralized error handling

### Incident Permissions

Administrators can view, modify and delete incidents.

Engineers can view all active incidents and modify incidents
assigned to them.

Reporters can view their own incidents and modify their own
open incidents.

Incident deletion is restricted to administrators.

### Soft Deletion

Deleted incidents remain in PostgreSQL with a populated
deleted_at timestamp.

Normal incident queries exclude soft-deleted records.
Historical status records and incident relationships are retained.

### Transaction Management

Incident creation and its initial OPEN status history are
persisted in a single atomic database transaction.

If either write fails, the complete operation is rolled back.

### Run Incident Integration Tests

```bash
INCIDENT_RUN_DB_TESTS=1 python -m pytest tests/test_incidents.py -v
```

Integration tests cover:

- Authenticated incident creation
- PostgreSQL persistence
- Initial status history
- Incident retrieval
- Full and partial updates
- Input validation
- Filtering and pagination
- Soft deletion
- Unauthorized requests

Integration tests use the dedicated incident_test_db database
and targeted cleanup of test records.

## Incident Assignment

PATCH /api/v1/incidents/{incident_id}/assignment

- Administrator-only assignment and reassignment
- Active engineer eligibility validation
- Nullable assignment for unassigning incidents
- Transactional row-level locking
- Assignment-based incident modification permissions
- Assignment does not automatically change incident status
- Resolved and closed incidents cannot be reassigned

## Incident Lifecycle and Audit History

PATCH /api/v1/incidents/{incident_id}/status

GET /api/v1/incidents/{incident_id}/history

- Explicit incident status state machine
- Authorized engineer status transitions
- Administrator-only closing and reopening
- Transactional status updates and audit records
- Actor, previous status, next status, timestamp and reason
- Protection against concurrent duplicate transitions
- Paginated status history

## Advanced Incident Queries

- Severity and status filtering
- Reporter and assignee filtering
- Assigned and unassigned incident filtering
- Timezone-aware date-range filtering
- Case-insensitive title and description search
- Limit-offset pagination
- Keyset pagination using creation timestamp and UUID
- X-Has-More and next-page response headers
- SQL-level resource authorization
- PostgreSQL query-plan analysis

## Incident Comments

- POST /api/v1/incidents/{incident_id}/comments
- GET /api/v1/incidents/{incident_id}/comments
- PATCH /api/v1/incidents/{incident_id}/comments/{comment_id}
- DELETE /api/v1/incidents/{incident_id}/comments/{comment_id}

Features:

- Persistent incident discussions
- Authenticated comment authorship
- Incident-level visibility enforcement
- Comment-level ownership authorization
- Administrator moderation
- Content validation
- Paginated comment retrieval
- Transactional operations

## Incident Attachments

The application supports secure screenshot uploads using
multipart/form-data, Pillow image validation, private local
storage and PostgreSQL attachment metadata.

### Attachment Endpoints

| Method | Endpoint |
|---|---|
| POST | /api/v1/incidents/{incident_id}/attachments |
| GET | /api/v1/incidents/{incident_id}/attachments |
| GET | /api/v1/incidents/{incident_id}/attachments/{attachment_id}/download |

### Attachment Validation

- Supported formats: PNG, JPEG and WebP
- Maximum file size: 10 MiB
- Maximum image resolution: 12 million pixels
- Actual image decoding and format validation
- MIME type verification
- Animated image rejection
- Image normalization and metadata removal
- Server-generated storage object keys
- Private filesystem storage
- Authenticated downloads
- Incident-level ownership enforcement

### Configuration

```dotenv
INCIDENT_ATTACHMENT_DIRECTORY=var/attachments
```

Actual screenshot files are stored outside PostgreSQL.
The database maintains attachment metadata and object keys.

Local filesystem storage is intended for development.
AWS S3 integration will replace it in the next implementation
phase.

### Run Attachment Tests

```bash
INCIDENT_RUN_DB_TESTS=1 python -m pytest tests/test_attachments.py -v
```

## S3-Compatible Attachment Storage

The application supports interchangeable local filesystem
and S3-compatible attachment storage backends.

Features:

- Storage abstraction using a Python Protocol
- AWS S3 integration using Boto3
- Local MinIO object storage
- Private attachment buckets
- Authenticated attachment downloads
- Bounded worker-thread execution
- Storage failure handling
- Mocked AWS integration tests using Moto

### Local MinIO

```bash
docker compose up -d minio
```

- S3 API: http://127.0.0.1:9000
- MinIO Console: http://127.0.0.1:9001

### Storage Configuration

```dotenv
INCIDENT_ATTACHMENT_BACKEND=s3
INCIDENT_S3_BUCKET=incident-attachments
INCIDENT_S3_REGION=us-east-1
INCIDENT_S3_ENDPOINT_URL=http://127.0.0.1:9000
```

Configure local credentials through environment variables.
Production AWS deployments should use restricted IAM roles.

Existing local attachments must be migrated before switching
the storage backend:

```bash
python -m incident_platform.cli.migrate_attachments
```

### Run S3 Tests

```bash
python -m pytest tests/test_s3_storage.py -v
```

## Incident Notifications

The application sends asynchronous background email
notifications through SMTP.

Notification events include:

- Engineer assignment
- Engineer reassignment
- Engineer unassignment
- Incident status transitions

Notifications are scheduled only after successful
database transactions.

Features:

- FastAPI BackgroundTasks
- Existing SMTP and Mailpit integration
- Active recipient validation
- Recipient deduplication
- No notifications for unchanged assignments
- No notifications for rejected operations

Background notifications are best-effort and are not a
durable message queue. Production delivery guarantees
require additional retry and outbox infrastructure.

### Run Notification Tests

```bash
INCIDENT_RUN_DB_TESTS=1 python -m pytest tests/test_notifications.py -v
```

## Web Frontend

The application provides a responsive web interface
using Jinja2, HTML, CSS and JavaScript.

### Frontend Pages

- /login
- /register
- /forgot-password
- /reset-password
- /dashboard

### Frontend Features

- Jinja2 template inheritance
- Static CSS and JavaScript assets
- Same-origin REST API integration
- JWT authentication
- Session-scoped token storage
- Centralized API error handling
- Authenticated incident listing
- Paginated dashboard
- Password recovery interface
- Content Security Policy
- Safe DOM rendering

### Start the Frontend

```bash
python -m uvicorn incident_platform.main:app --reload --no-proxy-headers
```

Open http://127.0.0.1:8000/login.

### Run Frontend Route Tests

```bash
python -m pytest tests/test_web.py -v
```

## Observability

The application provides structured JSON logs,
request correlation IDs and Prometheus metrics.

Every HTTP request receives an X-Request-ID header.

Endpoints:

- `/health/live` - application liveness
- `/health/ready` - dependency readiness
- `/metrics` - Prometheus metrics

Metrics must be restricted to trusted monitoring systems
in production.

## Advanced Testing

The project implements unit, integration, security,
cloud storage and browser end-to-end tests.

Generate code coverage:

```bash
INCIDENT_RUN_DB_TESTS=1 INCIDENT_RUN_REDIS_TESTS=1 \
python -m pytest --cov=incident_platform \
--cov-report=html --cov-report=term-missing
```

Browser tests require a separately running application
connected to a disposable test database.

Browser automation is implemented using Playwright.

Dependency security scanning is performed using pip-audit.

## Production Containers

The production Compose configuration runs:

- FastAPI application
- PostgreSQL
- Redis
- One-time Alembic migration service

Optional monitoring uses Prometheus.

```bash
docker compose -p incident-prod \
--env-file .env.production \
-f compose.prod.yaml up -d --build
```

The application container runs as a non-root user.

Database and Redis ports are not exposed publicly.

Nginx configuration is provided under `deploy/nginx`.

## Continuous Integration

GitHub Actions automatically executes:

- Ruff linting
- Ruff formatting validation
- Alembic migrations
- PostgreSQL integration tests
- Redis integration tests
- Authentication and authorization tests
- S3 mocked tests
- Playwright end-to-end tests
- Code coverage reporting
- Python dependency security scanning
- Docker image build validation

Dependabot monitors dependency updates.

## AWS S3 Attachment Storage

The application supports Amazon S3 for private
incident screenshot storage.

### Configuration

- INCIDENT_ATTACHMENT_BACKEND=s3
- INCIDENT_S3_BUCKET=your-bucket-name
- INCIDENT_S3_REGION=us-east-1

AWS credentials are resolved through the Boto3
credential provider chain.

Custom S3-compatible endpoints are optional
and should be omitted when using Amazon S3.

### Security

- Private S3 buckets
- Server-side encryption
- Restricted image formats
- File size and pixel limits
- Role-based attachment access
- Least-privilege IAM permissions

An example IAM policy is available at:

deploy/aws/s3-policy.example.json

### Integration Validation

AWS S3 connectivity was tested using a temporary
KodeKloud AWS Playground.

## Project Status

Under active development.

### Completed Modules

- [x] FastAPI application foundation
- [x] REST API routing and validation
- [x] Centralized error handling
- [x] Async PostgreSQL infrastructure
- [x] SQLAlchemy models and relationships
- [x] Alembic database migrations
- [x] Secure user registration
- [x] JWT authentication
- [x] Role-based access control
- [x] Resource ownership authorization
- [x] Password recovery and email delivery
- [x] JWT session invalidation
- [x] Redis distributed authentication rate limiting
- [x] PostgreSQL-backed incident CRUD
- [x] Transactional incident creation
- [x] Initial incident status audit history
- [x] Incident soft deletion
- [x] Database-level incident ownership filtering
- [x] Engineer assignment
- [x] Incident status transitions and audit history
- [x] Advanced filtering and pagination
- [x] Comment management
- [x] Screenshot upload and validation
- [x] AWS S3 integration
- [x] Incident notifications
- [x] Jinja2 frontend
- [x] Structured logging and observability
- [x] Comprehensive integration testing
- [x] Production containerization
- [x] GitHub Actions CI/CD
- [x] VPS and serverless-container deployment
