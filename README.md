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

## Project Status

Under active development.