# IncidentHub — Project Command Reference

**Repository:** [fastapi-incident-management-platform](https://github.com/siri-chandanak/fastapi-incident-management-platform)  
**Stack:** Python 3.13, FastAPI, async SQLAlchemy, PostgreSQL 16, asyncpg, Alembic, Redis, PyJWT, Argon2id, Jinja2, JavaScript, Boto3, S3, Pillow, Mailpit, Prometheus, Docker, Nginx, Pytest, Playwright, GitHub Actions.  
**Scope:** Steps 1–26, including development, test, production deployment, and the user-management/demo work.

This is a consolidated command reference based on the project conversation, stepwise README, deployment notes, and supplied command output. Some commands are reusable examples or operational checks rather than commands proven to have run successfully. Execute relevant sections in order; do not paste the entire file into a terminal. All secrets, AWS identifiers and machine-specific credential paths are placeholders.

## Table of contents

1. [Repository and environment setup](#1-repository-and-environment-setup)
2. [Configuration and secrets](#2-configuration-and-secrets)
3. [Docker development infrastructure](#3-docker-development-infrastructure)
4. [Database administration and Alembic](#4-database-administration-and-alembic)
5. [Start the application and inspect health](#5-start-the-application-and-inspect-health)
6. [Authentication and user administration](#6-authentication-and-user-administration)
7. [REST API and incident workflows](#7-rest-api-and-incident-workflows)
8. [Local S3-compatible storage and real AWS S3](#8-local-s3-compatible-storage-and-real-aws-s3)
9. [Email and background notifications](#9-email-and-background-notifications)
10. [Testing, linting and browser tests](#10-testing-linting-and-browser-tests)
11. [Observability and Prometheus](#11-observability-and-prometheus)
12. [Production Docker Compose](#12-production-docker-compose)
13. [GitHub Actions and dependency security](#13-github-actions-and-dependency-security)
14. [AWS EC2 deployment and Nginx](#14-aws-ec2-deployment-and-nginx)
15. [Optional ECS Fargate alternative](#15-optional-ecs-fargate-alternative)
16. [Backup, restoration and rollback](#16-backup-restoration-and-rollback)
17. [Git workflow and project documentation](#17-git-workflow-and-project-documentation)
18. [Troubleshooting and cleanup](#18-troubleshooting-and-cleanup)
19. [Everyday command sequence](#19-everyday-command-sequence)

## Environment conventions

| Environment | Database | HTTP port | Purpose |
|---|---|---:|---|
| Local development | incident_db | 8000 or 8002 | Application development |
| Integration tests | incident_test_db | — | Disposable test data only |
| Browser E2E server | incident_test_db | 8001 | Playwright |
| Demo | incident_demo_db | 8002 | Demo users, incidents and screenshots |
| Production Compose | incident_db inside its own PostgreSQL container | 8000 | Containerized deployment |

| Service | Local address |
|---|---|
| PostgreSQL development | 127.0.0.1:5433 |
| PostgreSQL inside Compose | postgres:5432 |
| Redis development | 127.0.0.1:6379 |
| Redis inside Compose | redis:6379 |
| Mailpit SMTP | 127.0.0.1:1025 |
| Mailpit inbox | http://127.0.0.1:8025 |
| SeaweedFS S3-compatible endpoint | http://127.0.0.1:9000 |
| Prometheus | http://127.0.0.1:9090 |
| EC2 private SSH tunnel (optional) | http://127.0.0.1:18080 and http://127.0.0.1:19090 |

Use Windows **PowerShell** unless a block is explicitly labeled Bash or another language. In Git Bash, Bash-style line continuation uses a backslash; PowerShell uses a backtick. This reference generally uses single-line PowerShell commands to avoid that issue. Do not mix shell syntaxes.

Environment variables set in PowerShell apply to the current process and its children, not unrelated new terminals. Keep the Uvicorn terminal running while testing from a second terminal. Preserve existing database passwords and signing keys when restarting an existing environment.

---

## 1. Repository and environment setup

### Clone and initialize the existing repository

~~~powershell
git clone https://github.com/siri-chandanak/fastapi-incident-management-platform.git
cd fastapi-incident-management-platform

git status
git branch
git remote -v

python --version
git --version
docker version
docker compose version
~~~

If the repository already exists, open your existing project folder instead of cloning again.

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"

python -c "import sys; print(sys.executable)"
python -c "import incident_platform; print(incident_platform.__file__)"
python -m pip --version
~~~

Git Bash / Linux alternative for environment activation:

~~~bash
# Linux or macOS:
source .venv/bin/activate

# Git Bash on Windows:
source .venv/Scripts/activate
~~~

Install editable dependencies again after package configuration changes or if the application package cannot be imported:

~~~powershell
python -m pip install -e ".[dev]"
~~~

## 2. Configuration and secrets

### Local configuration

~~~powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
~~~

Inspect the example and the application's settings definitions without printing your actual secrets:

~~~powershell
git grep -n -E "class .*Settings|env_prefix" -- src/incident_platform/config.py
git grep -n -E "INCIDENT_DB_HOST|INCIDENT_DB_PORT|INCIDENT_DB_NAME|INCIDENT_REDIS_URL" -- .env.example
~~~

Typical local database settings (configure in the private .env file; use the existing database password):

~~~dotenv
INCIDENT_DB_HOST=127.0.0.1
INCIDENT_DB_PORT=5433
INCIDENT_DB_NAME=incident_db
INCIDENT_DB_USER=incident_user
INCIDENT_REDIS_URL=redis://127.0.0.1:6379/0
INCIDENT_ATTACHMENT_BACKEND=local
INCIDENT_ATTACHMENT_DIRECTORY=var/attachments
~~~

Generate **new** JWT signing and rate-limit HMAC secrets on initial development setup only, or during intentional rotation:

~~~powershell
$env:INCIDENT_JWT_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(48))")
$env:INCIDENT_RATE_LIMIT_KEY_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(48))")
~~~

Use securely stored, consistent development values across terminals. Do not regenerate keys on every restart: existing JWTs will become invalid. Do not change existing database/Redis passwords without coordinating the services and clients.

### Verify sensitive files are excluded from Git

~~~powershell
git check-ignore .env .env.production
git status --short
~~~

Keep .env and .env.production private. Commit only sanitized examples. Do not echo AWS secrets, JWTs, password reset links, full resolved Compose configuration, or credential-bearing database/Redis URLs.

## 3. Docker development infrastructure

### Start services

~~~powershell
docker compose config --quiet
docker compose config --services

docker compose up -d postgres
docker compose up -d redis
docker compose up -d mailpit

# Equivalent:
docker compose up -d postgres redis mailpit

docker compose ps
docker compose ps -a
docker ps
docker compose logs --tail=100 postgres
docker compose logs --tail=100 redis
docker compose exec redis redis-cli ping
~~~

Expected Redis response when no authentication is configured locally: PONG.

PostgreSQL readiness:

~~~powershell
docker compose exec postgres pg_isready -U incident_user -d incident_db
~~~

### Fix the SeaweedFS missing-variable Compose error

Docker Compose interpolates configuration even if only particular services are requested. If the local SeaweedFS service requires these variables and you are not using it, set development-only placeholders in that terminal:

~~~powershell
$env:INCIDENT_S3_ACCESS_KEY_ID = "incidentadmin"
$env:INCIDENT_S3_SECRET_ACCESS_KEY = (python -c "import secrets; print(secrets.token_urlsafe(32))")

docker compose config --quiet
docker compose up -d postgres redis mailpit
~~~

If actually using SeaweedFS, use its matching, stable development credentials rather than regenerating them. These values must never be used as real AWS credentials. See Section 8 before switching to AWS.

### Stop services without deleting data

~~~powershell
docker compose stop
docker compose down
~~~

Do not use docker compose down -v against a project that contains data you want to keep. Do not delete shared Docker volumes to fix routine startup errors.

## 4. Database administration and Alembic

### Inspect available databases and tables

~~~powershell
docker compose exec postgres psql -U incident_user -d postgres -l
docker compose exec postgres psql -U incident_user -d incident_db -c "\dt"
docker compose exec postgres psql -U incident_user -d incident_db -c "SELECT current_database();"
~~~

### Create isolated databases (run once per database)

~~~powershell
docker compose exec postgres createdb -U incident_user incident_test_db
docker compose exec postgres createdb -U incident_user incident_demo_db
~~~

If a database already exists, do not drop it simply to recreate it.

### Choose the correct database

In the application/migration terminal, select exactly one of the following environment values:

~~~powershell
# Ordinary development:
$env:INCIDENT_DB_NAME = "incident_db"

# OR: demo:
$env:INCIDENT_DB_NAME = "incident_demo_db"

# OR: test (disposable):
$env:INCIDENT_DB_NAME = "incident_test_db"
~~~

Use separate PowerShell sessions for development, E2E, and integration tests. Start development Docker infrastructure with its ordinary database configuration, then select the demo/test database for Python processes.

### Apply and inspect migrations

~~~powershell
python -m alembic current
python -m alembic heads
python -m alembic history
python -m alembic upgrade head
python -m alembic check
~~~

For a new schema change only:

~~~powershell
python -m alembic revision --autogenerate -m "describe schema change"
python -m alembic upgrade head --sql
~~~

Review generated migration code and SQL, then apply it:

~~~powershell
python -m alembic upgrade head
python -m alembic check
~~~

For a disposable test database only, migration downgrade checks may be part of a deliberate test:

~~~powershell
# Test database only, after verifying the target:
# python -m alembic downgrade -1
# python -m alembic upgrade head
~~~

### Read-only demo queries

~~~powershell
docker compose exec postgres psql -U incident_user -d incident_demo_db -c "\dt"
docker compose exec postgres psql -U incident_user -d incident_demo_db -c "SELECT id, name, email, role, is_active FROM users;"
docker compose exec postgres psql -U incident_user -d incident_demo_db -c "SELECT role, COUNT(*) FROM users GROUP BY role;"
docker compose exec postgres psql -U incident_user -d incident_demo_db -c "SELECT severity, COUNT(*) FROM incidents GROUP BY severity;"
docker compose exec postgres psql -U incident_user -d incident_demo_db -c "SELECT status, COUNT(*) FROM incidents GROUP BY status;"
docker compose exec postgres psql -U incident_user -d incident_demo_db -c "SELECT COUNT(*) FROM incidents;"
~~~

### Inspect physical schema/indexes

~~~powershell
docker compose exec postgres psql -U incident_user -d incident_db -c "\d+ incidents"
docker compose exec postgres psql -U incident_user -d incident_db -c "SELECT schemaname, tablename, indexname FROM pg_indexes WHERE schemaname = 'public' ORDER BY tablename, indexname;"
~~~

## 5. Start the application and inspect health

### Development server

~~~powershell
$env:INCIDENT_DB_NAME = "incident_db"
$env:INCIDENT_ATTACHMENT_BACKEND = "local"

python -m uvicorn incident_platform.main:app --reload
~~~

Explicitly choose a free port if the production Docker stack occupies 8000:

~~~powershell
python -m uvicorn incident_platform.main:app --reload --host 127.0.0.1 --port 8002
~~~

Demo environment (using the previously migrated demo database):

~~~powershell
$env:INCIDENT_DB_NAME = "incident_demo_db"
$env:INCIDENT_RUN_DB_TESTS = "0"
$env:INCIDENT_RUN_BROWSER_TESTS = "0"
$env:INCIDENT_ATTACHMENT_BACKEND = "local"

python -m uvicorn incident_platform.main:app --host 127.0.0.1 --port 8002 --log-level debug
~~~

Keep this terminal open. In another terminal:

~~~powershell
$baseUrl = "http://127.0.0.1:8002"

Invoke-RestMethod "$baseUrl/health/live"
Invoke-RestMethod "$baseUrl/health/ready"
Invoke-WebRequest -Uri "$baseUrl/metrics" -UseBasicParsing
~~~

| Browser URL | Purpose |
|---|---|
| http://127.0.0.1:8002/login | Authentication |
| http://127.0.0.1:8002/register | Registration |
| http://127.0.0.1:8002/dashboard | Incident dashboard |
| http://127.0.0.1:8002/admin/users | Administrator user-management page |
| http://127.0.0.1:8002/forgot-password | Recovery request |
| http://127.0.0.1:8002/reset-password | Password recovery form |
| http://127.0.0.1:8002/docs | Swagger UI |
| http://127.0.0.1:8002/openapi.json | OpenAPI schema |

### Export OpenAPI and list endpoints

~~~powershell
New-Item -ItemType Directory -Force docs | Out-Null
Invoke-WebRequest -Uri "$baseUrl/openapi.json" -UseBasicParsing -OutFile "docs/openapi.json"

$api = Invoke-RestMethod "$baseUrl/openapi.json"
$api.paths.PSObject.Properties.Name
$api.paths.PSObject.Properties.Name | Where-Object { $_ -like "*users*" }
~~~

The repository also includes (or was provided with) docs/export-openapi.ps1. Use its documented parameters if you install it.

## 6. Authentication and user administration

### Bootstrap the administrator

Run against the **intended** migrated database:

~~~powershell
python -m incident_platform.cli.create_admin --name "Platform Admin" --email admin@example.com

# Demo database alternative (choose one name, do not create duplicate accounts):
# python -m incident_platform.cli.create_admin --name "Sarah Mitchell" --email admin@example.com
~~~

The CLI prompts for the password. Public registration always creates Reporters.

### Register a demo user via REST

Use this only for a new user. The same operation is available at /register.

~~~powershell
$baseUrl = "http://127.0.0.1:8002"
$password = [System.Net.NetworkCredential]::new("", (Read-Host "New demo password" -AsSecureString)).Password

try {
    $registration = @{
        name = "James Wilson"
        email = "james@example.com"
        password = $password
    } | ConvertTo-Json

    Invoke-RestMethod -Method Post -Uri "$baseUrl/api/v1/auth/register" -ContentType "application/json" -Body $registration -ErrorAction Stop
}
finally {
    Remove-Variable password,registration -ErrorAction SilentlyContinue
}
~~~

### Authenticate securely and retrieve an access token

~~~powershell
$baseUrl = "http://127.0.0.1:8002"
$email = Read-Host "Login email"
$password = [System.Net.NetworkCredential]::new("", (Read-Host "Password" -AsSecureString)).Password

try {
    $login = Invoke-RestMethod -Method Post -Uri "$baseUrl/api/v1/auth/login" -ContentType "application/json" -Body (@{email=$email;password=$password} | ConvertTo-Json) -ErrorAction Stop
    $headers = @{ Authorization = "Bearer $($login.access_token)" }
    Write-Host "Login successful"
}
catch {
    Remove-Variable login,headers -ErrorAction SilentlyContinue
    Write-Host "Login failed: $($_.Exception.Message)"
}
finally {
    Remove-Variable password -ErrorAction SilentlyContinue
}
~~~

Do not print the token or headers. In later sections, use the correct administrator, reporter, or engineer login as required. Refresh an expired session by logging in again.

~~~powershell
Invoke-RestMethod -Uri "$baseUrl/api/v1/users/me" -Headers $headers
~~~

### List users and promote engineers (administrator token required)

~~~powershell
$users = Invoke-RestMethod -Uri "$baseUrl/api/v1/users" -Headers $headers -ErrorAction Stop
$users | Format-Table id, name, email, role, is_active

$alexId = ($users | Where-Object { $_.email -eq "alex@example.com" }).id
$priyaId = ($users | Where-Object { $_.email -eq "priya@example.com" }).id

if (-not $alexId -or -not $priyaId) { throw "Register both demo engineers first." }

Invoke-RestMethod -Method Patch -Uri "$baseUrl/api/v1/users/$alexId/role" -Headers $headers -ContentType "application/json" -Body '{"role":"ENGINEER"}'
Invoke-RestMethod -Method Patch -Uri "$baseUrl/api/v1/users/$priyaId/role" -Headers $headers -ContentType "application/json" -Body '{"role":"ENGINEER"}'

Invoke-RestMethod -Uri "$baseUrl/api/v1/users" -Headers $headers | Format-Table name, email, role, is_active
~~~

User Management UI: sign in as an Administrator, click **Users**, then select a new role and click Save. The same protected REST endpoints are used.

For account activation/deactivation, inspect PATCH /api/v1/users/{user_id}/active in Swagger and supply the exact body schema (the frontend update assumed an is_active boolean). Do not modify users' roles or password hashes directly in SQL.

### Inspect current browser session (Developer Tools console)

~~~javascript
window.location.origin
Boolean(sessionStorage.getItem("incident_access_token"))
Boolean(localStorage.getItem("incident_access_token"))
document.getElementById("admin-users-link")
~~~

Original frontend uses sessionStorage; the local demo update uses localStorage to share authentication across tabs. Keep the original or implement HttpOnly cookies with CSRF protection before public deployment. When using the demo's shared storage, use separate browser profiles for simultaneous accounts. Never print the token itself.

## 7. REST API and incident workflows

All examples assume the protected application is running, $baseUrl and $headers are defined from the successful login in Section 6, and the user has the appropriate role. Use the generated Swagger/OpenAPI document for request schemas, parameter names, and permission details.

### Create an incident as a reporter

~~~powershell
$incident = Invoke-RestMethod -Method Post -Uri "$baseUrl/api/v1/incidents" -Headers $headers -ContentType "application/json" -Body (@{
    title = "Production API outage"
    description = "Production API is returning HTTP 503 errors."
    severity = "P1"
} | ConvertTo-Json) -ErrorAction Stop

$incident.id
$incidentId = $incident.id
~~~

Use title length of at least 5 and description length of at least 10 characters.

PowerShell does not interpret the Bash curl syntax in the same way. Use Invoke-RestMethod for JSON requests. If using actual curl, invoke curl.exe explicitly on Windows.

### List and filter incidents

~~~powershell
Invoke-RestMethod -Uri "$baseUrl/api/v1/incidents?limit=20&offset=0" -Headers $headers
Invoke-RestMethod -Uri "$baseUrl/api/v1/incidents?limit=20&offset=20" -Headers $headers
Invoke-RestMethod -Uri "$baseUrl/api/v1/incidents?severity=P1&status=OPEN&limit=20&offset=0" -Headers $headers
Invoke-RestMethod -Uri "$baseUrl/api/v1/incidents/$incidentId" -Headers $headers
~~~

Inspect pagination response headers (do not print Authorization request headers):

~~~powershell
$page = Invoke-WebRequest -Uri "$baseUrl/api/v1/incidents?limit=20&offset=0" -Headers $headers -UseBasicParsing
$page.Headers["X-Has-More"]
$page.Headers["X-Next-Offset"]
~~~

### Update and assign incidents

After authenticating as an authorized user:

~~~powershell
Invoke-RestMethod -Method Patch -Uri "$baseUrl/api/v1/incidents/$incidentId" -Headers $headers -ContentType "application/json" -Body (@{title="Production API outage under investigation"} | ConvertTo-Json)

# Administrator only; set $engineerId to a real active Engineer UUID.
$engineerId = Read-Host "Assigned engineer UUID"
Invoke-RestMethod -Method Patch -Uri "$baseUrl/api/v1/incidents/$incidentId/assignment" -Headers $headers -ContentType "application/json" -Body (@{assignee_id=$engineerId} | ConvertTo-Json)
~~~

### Status, comments and attachments

~~~http
PATCH /api/v1/incidents/{id}/status
GET   /api/v1/incidents/{id}/history?limit=20&offset=0
POST  /api/v1/incidents/{id}/comments
GET   /api/v1/incidents/{id}/comments?limit=20&offset=0
PATCH /api/v1/incidents/{id}/comments/{comment_id}
DELETE /api/v1/incidents/{id}/comments/{comment_id}

POST  /api/v1/incidents/{id}/attachments
GET   /api/v1/incidents/{id}/attachments?limit=20&offset=0
GET   /api/v1/incidents/{id}/attachments/{attachment_id}/download
~~~

Usual state machine:

OPEN → ACKNOWLEDGED → IN_PROGRESS → RESOLVED → CLOSED

The detail page exposes only allowed next states. Do not skip a transition. Use the body fields shown in Swagger for status changes and comment creation; include the required reason if the schema requires it.

~~~powershell
Invoke-RestMethod -Uri "$baseUrl/api/v1/incidents/$incidentId/history?limit=20&offset=0" -Headers $headers
Invoke-RestMethod -Uri "$baseUrl/api/v1/incidents/$incidentId/comments?limit=20&offset=0" -Headers $headers
Invoke-RestMethod -Uri "$baseUrl/api/v1/incidents/$incidentId/attachments?limit=20&offset=0" -Headers $headers
~~~

Upload a PNG through the incident detail page or Swagger's multipart attachment endpoint. The backend validates actual PNG, JPEG and WebP formats and enforces image limits.

For authorized retrieval of a known attachment ID:

~~~powershell
$attachmentId = Read-Host "Attachment UUID"
Invoke-WebRequest -Uri "$baseUrl/api/v1/incidents/$incidentId/attachments/$attachmentId/download" -Headers $headers -UseBasicParsing -OutFile "$env:TEMP\incident-attachment.png"
~~~

Use the correct output extension for the actual content type.

### Optional demo pagination data

Run once using the James demo token, against incident_demo_db. The original demonstration used eight realistic incidents plus fourteen additional synthetic records.

~~~powershell
1..14 | ForEach-Object {
    $json = @{
        title = "Demo infrastructure incident $_"
        description = "Synthetic incident generated to verify filtering and pagination."
        severity = "P3"
    } | ConvertTo-Json

    $null = Invoke-RestMethod -Method Post -Uri "$baseUrl/api/v1/incidents" -Headers $headers -ContentType "application/json" -Body $json -ErrorAction Stop
    Write-Host "Created demo incident $_"
    Start-Sleep -Milliseconds 500
}
~~~

Do not run seed commands repeatedly in the same database. From the UI, sign in as different users, verify ownership checks, assigned engineer access, and administrator-only management. Tests provide the repeatable automated checks.

## 8. Local S3-compatible storage and real AWS S3

### Local attachment storage (default for development and tests)

~~~powershell
$env:INCIDENT_ATTACHMENT_BACKEND = "local"
$env:INCIDENT_ATTACHMENT_DIRECTORY = "var/attachments"
~~~

### SeaweedFS (optional S3-compatible development service)

The original MinIO image pull failed with a Quay authorization error; the project switched to SeaweedFS.

~~~powershell
docker compose config --quiet
docker compose config --services
docker compose up -d seaweedfs
docker compose ps
docker compose logs --tail=100 seaweedfs
~~~

Use matched local credentials and the actual service endpoint, not AWS keys. Configure S3 mode only for a database intended for that storage backend.

~~~dotenv
INCIDENT_ATTACHMENT_BACKEND=s3
INCIDENT_S3_ENDPOINT_URL=http://127.0.0.1:9000
INCIDENT_S3_REGION=us-east-1
INCIDENT_S3_BUCKET=your-local-bucket
INCIDENT_S3_ACCESS_KEY_ID=your-local-access-key
INCIDENT_S3_SECRET_ACCESS_KEY=your-local-secret-key
~~~

The local Boto3 probe used during troubleshooting:

~~~powershell
@'
import boto3
from botocore.config import Config
from incident_platform.config import get_attachment_settings

s = get_attachment_settings()
s3 = boto3.client(
    "s3",
    endpoint_url=s.s3_endpoint_url,
    aws_access_key_id=s.s3_access_key_id.get_secret_value(),
    aws_secret_access_key=s.s3_secret_access_key.get_secret_value(),
    region_name=s.s3_region,
    config=Config(s3={"addressing_style": "path"}),
)
print("Bucket count:", len(s3.list_buckets().get("Buckets", [])))
'@ | python -
~~~

ListBuckets requires the relevant service permission; a bucket-scoped real AWS role may not permit it.

### AWS Playground authentication (Boto3)

In the KodeKloud AWS playground, create/use your own approved private bucket. Keep S3 Block Public Access enabled. The playground is temporary; follow the provider's restrictions.

In a new PowerShell terminal, prompt for the temporary authorized credentials rather than writing them in source:

~~~powershell
$env:AWS_ACCESS_KEY_ID = (Read-Host "AWS Access Key ID").Trim()
$env:AWS_SECRET_ACCESS_KEY = [System.Net.NetworkCredential]::new("", (Read-Host "AWS Secret Access Key" -AsSecureString)).Password
$env:AWS_DEFAULT_REGION = "us-east-1"
~~~

Only if the playground supplied a session token:

~~~powershell
$env:AWS_SESSION_TOKEN = [System.Net.NetworkCredential]::new("", (Read-Host "AWS Session Token" -AsSecureString)).Password
~~~

If your credentials do not use a session token, remove any stale one:

~~~powershell
Remove-Item Env:AWS_SESSION_TOKEN -ErrorAction SilentlyContinue
~~~

Verify authentication without printing the caller's account identity:

~~~powershell
Test-Path Env:AWS_ACCESS_KEY_ID
Test-Path Env:AWS_SECRET_ACCESS_KEY
python -c "import boto3; print(boto3.client('sts').get_caller_identity()['ResponseMetadata']['HTTPStatusCode'])"
~~~

Expected STS status: 200.

### Configure for real AWS

~~~powershell
$env:INCIDENT_ATTACHMENT_BACKEND = "s3"
$env:INCIDENT_S3_BUCKET = Read-Host "Private S3 bucket name"
$env:INCIDENT_S3_REGION = "us-east-1"

Remove-Item Env:INCIDENT_S3_ENDPOINT_URL -ErrorAction SilentlyContinue
Remove-Item Env:INCIDENT_S3_ACCESS_KEY_ID -ErrorAction SilentlyContinue
Remove-Item Env:INCIDENT_S3_SECRET_ACCESS_KEY -ErrorAction SilentlyContinue
~~~

Also remove the local S3 endpoint and explicit SeaweedFS credentials from the private .env configuration being loaded by the application. Removing environment overrides alone does not remove .env values. Do not remove the AWS_* credential-provider variables. In EC2 production, prefer an authorized instance role rather than static keys.

~~~powershell
@'
from incident_platform.config import get_attachment_settings

s = get_attachment_settings()
print("Backend:", s.attachment_backend)
print("Bucket configured:", bool(s.s3_bucket))
print("Region:", s.s3_region)
print("Custom endpoint configured:", s.s3_endpoint_url is not None)
print("Explicit key configured:", s.s3_access_key_id is not None)
print("Explicit secret configured:", s.s3_secret_access_key is not None)
assert s.attachment_backend == "s3"
assert s.s3_endpoint_url is None
assert s.s3_access_key_id is None
assert s.s3_secret_access_key is None
'@ | python -
~~~

A stale endpoint such as http://127.0.0.1:9000 was the actual cause of the earlier AWS application attachment error. Use a separate demo database or migrate existing objects before switching storage backends.

### AWS bucket and object smoke tests

~~~powershell
@'
import os
import boto3
from uuid import uuid4

s3 = boto3.client("s3", region_name=os.environ["INCIDENT_S3_REGION"])
bucket = os.environ["INCIDENT_S3_BUCKET"]
key = f"smoke-tests/{uuid4()}.txt"
content = b"IncidentHub AWS S3 integration test"

response = s3.head_bucket(Bucket=bucket)
print("Bucket HTTP status:", response["ResponseMetadata"]["HTTPStatusCode"])

s3.put_object(Bucket=bucket, Key=key, Body=content, ContentType="text/plain")
print("Upload successful")

try:
    response = s3.get_object(Bucket=bucket, Key=key)
    with response["Body"] as body:
        downloaded = body.read()
    assert downloaded == content
    print("Download and content verification successful")
finally:
    s3.delete_object(Bucket=bucket, Key=key)
    print("Smoke-test object deletion requested")
'@ | python -
~~~

This deletes only the generated smoke-test key; versioned buckets may retain a noncurrent version. The smoke test does not prove that the FastAPI upload path works. Start Uvicorn with verified S3 settings, upload an actual screenshot in the web app, check the private S3 bucket, and download it through the authorized attachment endpoint.

### Clear credentials when done

~~~powershell
Remove-Item Env:AWS_ACCESS_KEY_ID -ErrorAction SilentlyContinue
Remove-Item Env:AWS_SECRET_ACCESS_KEY -ErrorAction SilentlyContinue
Remove-Item Env:AWS_SESSION_TOKEN -ErrorAction SilentlyContinue
~~~

Do not publish credential-bearing command output. Never commit .env files.

## 9. Email and background notifications

~~~powershell
docker compose up -d mailpit
docker compose logs --tail=100 mailpit
docker ps --filter publish=8025
Test-NetConnection 127.0.0.1 -Port 1025
~~~

Open http://127.0.0.1:8025. Verify SMTP configuration against the project's actual EmailSettings fields:

~~~powershell
git grep -n -E "smtp|SMTP|mailpit|MAIL|reset.*url" -- src/incident_platform/config.py .env.example
~~~

Configure the private .env for the local SMTP host/port and development reset URL, as defined by the config model. Do not invent settings keys. Restart Uvicorn after configuration changes. Assign an engineer and perform a valid status transition to trigger background notifications.

Password recovery endpoints:

~~~http
POST /api/v1/auth/password-reset
POST /api/v1/auth/password-reset/confirm
~~~

Use /forgot-password and Mailpit to retrieve the private recovery link, then /reset-password. Verify the new password works, old credentials fail, and consumed or expired tokens are rejected. Never include usable reset tokens in documentation.

## 10. Testing, linting and browser tests

### Basic checks

~~~powershell
ruff check .
ruff format --check .
python -m pytest -v
~~~

When correcting intentional formatting and lint problems, review the resulting diff:

~~~powershell
ruff check . --fix
ruff format .
git diff
~~~

### Enable integration tests against the disposable test database

Use a dedicated shell, never the production or demo database:

~~~powershell
$env:INCIDENT_DB_NAME = "incident_test_db"
$env:INCIDENT_RUN_DB_TESTS = "1"
$env:INCIDENT_RUN_REDIS_TESTS = "1"
$env:INCIDENT_ATTACHMENT_BACKEND = "local"
$env:INCIDENT_RUN_BROWSER_TESTS = "0"

python -m alembic upgrade head
python -m alembic check
python -m pytest -v
~~~

The application already has database guards; do not bypass them.

### Focused test modules

~~~powershell
python -m pytest tests/test_health.py tests/test_database_health.py -v
python -m pytest tests/test_models.py tests/test_database_integrity.py -v
python -m pytest tests/test_user_schemas.py tests/test_registration.py -v
python -m pytest tests/test_authentication.py tests/test_jwt.py tests/test_security.py -v
python -m pytest tests/test_rbac.py tests/test_permissions.py -v
python -m pytest tests/test_password_reset.py -v
python -m pytest tests/test_rate_limit.py -v
python -m pytest tests/test_incidents.py tests/test_incident_filters.py -v
python -m pytest tests/test_assignment.py tests/test_status_transitions.py -v
python -m pytest tests/test_comments.py -v
python -m pytest tests/test_attachments.py tests/test_s3_storage.py -v
python -m pytest tests/test_notifications.py -v
python -m pytest tests/test_observability.py tests/test_web.py -v
~~~

### Debug one failure at a time

~~~powershell
python -m pytest tests/test_notifications.py -x --tb=short -q
python -m pytest tests/test_password_reset.py -x --tb=short -q
python -m pytest tests/test_password_reset.py -vv --tb=short

git grep -n -E "mark.anyio|anyio_backend|anyio_mode" -- tests pyproject.toml
~~~

The earlier CI teardown problem occurred while Redis was being closed on an already closed event loop. The fix standardized async fixtures and tests on pytest-asyncio instead of mixing the AnyIO test plugin lifecycle with pytest-asyncio automatic mode. Do not suppress cleanup exceptions to make tests pass.

### Coverage

~~~powershell
python -m pytest -v --cov=incident_platform --cov-report=term-missing --cov-report=html --cov-report=xml
~~~

Open the resulting htmlcov/index.html report if desired. Coverage alone is not proof of security or correctness.

### Playwright browser workflow

Install Chromium:

~~~powershell
python -m playwright install chromium
~~~

First terminal (dedicated test server):

~~~powershell
$env:INCIDENT_DB_NAME = "incident_test_db"
$env:INCIDENT_ATTACHMENT_BACKEND = "local"
$env:INCIDENT_ATTACHMENT_DIRECTORY = ".e2e-attachments"

python -m uvicorn incident_platform.main:app --host 127.0.0.1 --port 8001 --no-access-log
~~~

Second terminal:

~~~powershell
.\.venv\Scripts\Activate.ps1

$env:INCIDENT_RUN_BROWSER_TESTS = "1"
$env:INCIDENT_E2E_BASE_URL = "http://127.0.0.1:8001"

python -m pytest tests/e2e -v
python -m pytest tests/e2e -v --headed
~~~

Do not run destructive integration tests concurrently with an E2E server using the same database. Stop the E2E server when finished. Browser tests are skipped intentionally when their enable flag is absent.

## 11. Observability and Prometheus

### Health / metrics / logs

~~~powershell
Invoke-RestMethod http://127.0.0.1:8002/health/live
Invoke-RestMethod http://127.0.0.1:8002/health/ready
(Invoke-WebRequest -Uri "http://127.0.0.1:8002/metrics" -UseBasicParsing).Content
~~~

Production monitoring is started using the same Compose project and both compose files (Section 12).

Open:

- http://127.0.0.1:9090/targets
- http://127.0.0.1:9090/query

Example PromQL:

~~~promql
up{job="incident-platform"}

sum(rate(incident_http_requests_total[5m]))

sum by (route) (incident_http_requests_total)

histogram_quantile(0.95, sum by (le) (rate(incident_http_request_duration_seconds_bucket[5m])))
~~~

Expected target health value is 1 for a successful scrape. Generate application traffic before examining request rate/latency. Prometheus must scrape the correct deployed instance. Read structured logs and correlate failures using request IDs; do not log or publish credentials.

## 12. Production Docker Compose

Use the separately configured production .env file. Do not overwrite an existing file. Open a fresh, independent terminal for this stack. Exported INCIDENT_* settings from development/demo shells can override Compose env-file values; verify environment variable names without printing secret values before deploying.

~~~powershell
Get-ChildItem Env:INCIDENT_* | Select-Object -ExpandProperty Name
~~~

~~~powershell
if (-not (Test-Path .env.production)) { Copy-Item .env.production.example .env.production }
notepad .env.production
~~~

Local Windows production stack commands used throughout the project:

~~~powershell
docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml config --quiet
docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml up -d --build
docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml ps -a
docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml logs --tail=100 api
docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml logs migrate
docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml logs --tail=100 prometheus
~~~

Optional PowerShell helper to avoid repeating the Compose flags:

~~~powershell
function dc {
    docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml @args
}

dc config --quiet
dc ps -a
dc logs --tail=100 api
dc logs migrate
dc logs --tail=100 prometheus
dc exec api python -m alembic current
dc exec api python -m incident_platform.cli.create_admin --name "Platform Admin" --email admin@example.com
~~~

Create the administrator only if it has not been created in this database. Healthy PostgreSQL/Redis and migrate Exited (0) are expected; the API should remain running/healthy, not Restarting.

~~~powershell
Invoke-RestMethod http://127.0.0.1:8000/health/live
Invoke-RestMethod http://127.0.0.1:8000/health/ready

docker ps --filter publish=8000
docker ps --filter publish=9090 --format "{{.Names}} {{.Ports}}"
docker stats --no-stream
~~~

After app or static frontend code changes, rebuild the image before verifying the production container. Keep the localStorage change restricted to the local demo; use safer production auth.

To stop only monitoring:

~~~powershell
dc stop prometheus
~~~

To stop the whole stack and preserve named volumes:

~~~powershell
dc down
~~~

The bare development command docker compose stop prometheus failed because the monitoring service is in compose.monitoring.yaml. Use the same project and both files as when starting the stack.

## 13. GitHub Actions and dependency security

Run the local equivalents of the CI pipeline before pushing:

~~~powershell
python -m pip install -e ".[dev]"
ruff check --output-format=github .
ruff format --check .
python -m alembic upgrade head
python -m alembic check
python -m pytest -v --cov=incident_platform --cov-report=term-missing --cov-report=xml
python -m pip_audit
docker build -t incident-platform:ci .
~~~

Migrations/tests above must target the dedicated test database, not production.

### CI-generated test credentials (GitHub Actions Bash step)

The workflow used independently generated JWT and rate-limit secrets. Mask before exporting:

~~~bash
JWT_SECRET=$(python -c "import secrets; print(secrets.token_urlsafe(48))")
RATE_LIMIT_SECRET=$(python -c "import secrets; print(secrets.token_urlsafe(48))")

echo "::add-mask::$JWT_SECRET"
echo "::add-mask::$RATE_LIMIT_SECRET"
echo "INCIDENT_JWT_SECRET=$JWT_SECRET" >> "$GITHUB_ENV"
echo "INCIDENT_RATE_LIMIT_KEY_SECRET=$RATE_LIMIT_SECRET" >> "$GITHUB_ENV"
~~~

Other CI checks include Playwright Chromium installation with dependencies on Linux:

~~~bash
python -m playwright install --with-deps chromium
~~~

### Dependency-security investigation

~~~powershell
python -m pip_audit
git grep -n -E "ImageMath|_imagingmath|lambda_eval|unsafe_eval" -- src tests
git grep -n -E "Image.open|PNG|JPEG|WEBP|TIFF" -- src
~~~

During development, pip-audit reported Pillow 13.0.0 and CVE-2026-137940. The project documented a proposed specific, expiring exception in docs/security-exceptions.md. A source grep is not proof of safety. Prefer strict audit, fix the dependency or remove the affected exposure. Verify the actual advisory before making a current security decision.

Historical conditional CI command (use only if the maintainer has reviewed and approved the documented exception; expiry was 2027-01-13 UTC):

~~~bash
if [[ "$(date -u +%F)" < "2027-01-13" ]]; then
  python -m pip_audit --ignore-vuln CVE-2026-137940
else
  python -m pip_audit
fi
~~~

Do not extend or permanently suppress an audit finding simply to obtain a green workflow. Confirm the latest CI run on [GitHub Actions](https://github.com/siri-chandanak/fastapi-incident-management-platform/actions).

## 14. AWS EC2 deployment and Nginx

The project provides the EC2/VPS deployment approach in docs/deployment.md and docs/aws-operations.md. The following are documented deployment commands, not a claim that every command was executed in the playground. Use authorized AWS resources, a private S3 bucket, restricted SSH access and a least-privilege instance role where available.

### Windows: SSH into the authorized Ubuntu instance

~~~powershell
$EC2_IP = Read-Host "Authorized EC2 public IP"
$KEY = "$HOME\Downloads\incident-platform-key.pem"

ssh -i "$KEY" "ubuntu@$EC2_IP"
~~~

### Ubuntu: initial inspection and Docker installation

~~~bash
whoami
lsb_release -a
free -h
df -h

sudo apt update
sudo apt install -y ca-certificates curl git nginx
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources <<EOF_APT
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "$UBUNTU_CODENAME")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF_APT

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker compose version
sudo docker run --rm hello-world
~~~

These were the Ubuntu deployment guide's commands. On a different distribution/version, check Docker's installation instructions for that environment; if UBUNTU_CODENAME is empty on a supported Ubuntu installation, use VERSION_CODENAME in the source stanza.

### Transfer reviewed application source

On EC2, clone the reviewed repository (if reachable):

~~~bash
git clone https://github.com/siri-chandanak/fastapi-incident-management-platform.git
cd fastapi-incident-management-platform
git rev-parse HEAD
~~~

Alternative from PowerShell: transfer only committed tracked source; verify no secrets are tracked first.

~~~powershell
git status
git archive --format=tar.gz -o "$env:TEMP\incidenthub.tar.gz" HEAD
scp -i "$KEY" "$env:TEMP\incidenthub.tar.gz" ("ubuntu@{0}:~/incidenthub.tar.gz" -f $EC2_IP)
~~~

On EC2, extract into the intended directory:

~~~bash
mkdir -p ~/fastapi-incident-management-platform
tar -xzf ~/incidenthub.tar.gz -C ~/fastapi-incident-management-platform
cd ~/fastapi-incident-management-platform
~~~

### Create private production configuration

~~~bash
umask 077
test -e .env.production || cp .env.production.example .env.production
chmod 600 .env.production
nano .env.production
~~~

Production Compose uses internal hostnames and ports:

~~~dotenv
INCIDENT_DB_HOST=postgres
INCIDENT_DB_PORT=5432
INCIDENT_DB_NAME=incident_db
INCIDENT_DB_USER=incident_user
INCIDENT_ATTACHMENT_BACKEND=s3
INCIDENT_ATTACHMENT_DIRECTORY=/app/data/attachments
INCIDENT_S3_BUCKET=YOUR_PRIVATE_BUCKET
INCIDENT_S3_REGION=us-east-1
AWS_DEFAULT_REGION=us-east-1
FORWARDED_ALLOW_IPS=127.0.0.1
~~~

Keep other required settings from the example. Omit local S3-compatible endpoint and explicit local S3 credentials for real AWS. Verify the actually trusted reverse-proxy address before changing FORWARDED_ALLOW_IPS. Do not trust all proxy sources.

Generate secrets only on a fresh deployment, before initial database setup:

~~~bash
python3 - <<'PY'
from pathlib import Path
import secrets

p = Path(".env.production")
values = {
    "INCIDENT_DB_PASSWORD": secrets.token_urlsafe(32),
    "INCIDENT_REDIS_PASSWORD": secrets.token_urlsafe(32),
    "INCIDENT_JWT_SECRET": secrets.token_urlsafe(48),
    "INCIDENT_RATE_LIMIT_KEY_SECRET": secrets.token_urlsafe(48),
}
lines = [line for line in p.read_text().splitlines()
         if line.split("=", 1)[0].strip() not in values]
lines.extend(f"{k}={v}" for k, v in values.items())
p.write_text("\n".join(lines) + "\n")
p.chmod(0o600)
print("Initial deployment secrets configured.")
PY
~~~

Do not rerun on an initialized database. Password rotation must be coordinated. Missing INCIDENT_RATE_LIMIT_KEY_SECRET previously caused app startup failure; ensure it is supplied in the production API environment.

### Build, migrate, and start EC2 containers

~~~bash
dc() {
  sudo docker compose -p incident-prod --env-file .env.production -f compose.prod.yaml -f compose.monitoring.yaml "$@"
}

dc config --quiet
dc up -d --build
dc ps -a
dc logs migrate
dc logs --tail=100 api
dc exec -T api python -m alembic current

curl --fail http://127.0.0.1:8000/health/live
curl --fail http://127.0.0.1:8000/health/ready
~~~

Create an administrator only when needed:

~~~bash
dc exec api python -m incident_platform.cli.create_admin --name "Platform Admin" --email admin@example.com
~~~

Verify real AWS access from the container:

~~~bash
dc exec -T api python - <<'PY'
import boto3
from incident_platform.config import get_attachment_settings
s = get_attachment_settings()
assert s.attachment_backend == "s3"
assert s.s3_endpoint_url is None
assert s.s3_access_key_id is None
assert s.s3_secret_access_key is None
client = boto3.client("s3", region_name=s.s3_region)
response = client.head_bucket(Bucket=s.s3_bucket)
print("Bucket HTTP status:", response["ResponseMetadata"]["HTTPStatusCode"])
PY
~~~

Only use approved instance roles or authorized lab credential mechanisms. Keep S3 private.

### Nginx private demo reverse proxy

Configure the dedicated demo instance using the reviewed Nginx template and docs/deployment.md. For a private playground demonstration, bind Nginx to loopback, proxy to 127.0.0.1:8000, use safe access-log formatting that omits sensitive query strings, enforce upload body limits and restrict metrics.

~~~bash
sudo nano /etc/nginx/sites-available/incident-platform
sudo ln -s /etc/nginx/sites-available/incident-platform /etc/nginx/sites-enabled/incident-platform
# Only on the dedicated demo host, after reviewing the default site:
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
curl --fail http://127.0.0.1/health/ready

sudo docker network inspect incident-prod_default --format '{{(index .IPAM.Config 0).Gateway}}'
~~~

Verify the actual source address accepted by Uvicorn before trusting it. For a changed proxy setting, recreate only the API after confirming dependencies are healthy:

~~~bash
dc up -d --no-deps --force-recreate api
~~~

### Create private SSH tunnels (Windows PowerShell; keep terminal running)

~~~powershell
ssh -i "$KEY" -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18080:127.0.0.1:80 -L 127.0.0.1:19090:127.0.0.1:9090 "ubuntu@$EC2_IP"
~~~

- Dashboard: http://127.0.0.1:18080/dashboard
- Swagger: http://127.0.0.1:18080/docs
- Prometheus: http://127.0.0.1:19090/targets

### Optional TLS for a permanent public deployment

The SSH tunnel is private access, not a public HTTPS website. For a permanent owned domain, configure public DNS, a correct public Nginx server block and allowed HTTPS traffic before obtaining certificates. Restrict internal services and metrics. Use production authentication rather than the localStorage demo update.

~~~bash
sudo nginx -t
sudo systemctl reload nginx
sudo snap install --classic certbot
sudo /snap/bin/certbot --nginx -d incidents.example.com
sudo /snap/bin/certbot renew --dry-run
~~~

Replace the example domain with an authorized real domain; do not run certificate issuance against the placeholder.

## 15. Optional ECS Fargate alternative

Documented alternative only; do not claim a deployed ECS system unless it was actually provisioned and verified. Refer to docs/deployment-ecs.md for the task/service, networking, RDS, Redis, Secrets Manager, IAM roles, migration task and CloudWatch design.

Example versioned ECR build and push (Bash, authorized AWS account, repository already provisioned):

~~~bash
AWS_REGION=us-east-1
AWS_ACCOUNT_ID=YOUR_AUTHORIZED_AWS_ACCOUNT_ID
ECR_REPOSITORY=incident-platform
SHA=$(git rev-parse HEAD)
REGISTRY="$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"
IMAGE="$REGISTRY/$ECR_REPOSITORY:$SHA"

aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$REGISTRY"
docker build -t "$IMAGE" .
docker push "$IMAGE"
~~~

Run migrations in an independent task before updating the service. Keep this architecture separate from the validated EC2 Compose path.

## 16. Backup, restoration and rollback

### Local demo database backup (PowerShell)

Use a container-side dump file rather than redirecting binary output through older PowerShell versions.

~~~powershell
docker compose exec postgres pg_dump -U incident_user -d incident_demo_db -Fc -f /tmp/incident-demo.dump
~~~

Restore into a new disposable database, never over your live demo database:

~~~powershell
$restoreDb = "incident_demo_restore_" + (Get-Date -Format "yyyyMMddHHmmss")

docker compose exec postgres createdb -U incident_user $restoreDb
docker compose exec postgres pg_restore -U incident_user -d $restoreDb --no-owner --exit-on-error /tmp/incident-demo.dump

docker compose exec postgres psql -U incident_user -d incident_demo_db -c "SELECT COUNT(*) FROM incidents;"
docker compose exec postgres psql -U incident_user -d $restoreDb -c "SELECT COUNT(*) FROM incidents;"
~~~

Verify the source and restored records. The database dump contains attachment metadata, not S3 objects or local image file bytes. Back up the object store separately.

### EC2 production backup and disposable restore exercise (Bash)

Using the dc helper in Section 14:

~~~bash
umask 077
mkdir -p ~/incident-backups
BACKUP_FILE="$HOME/incident-backups/incident-$(date +%Y%m%d-%H%M%S).dump"

dc exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$BACKUP_FILE" || { echo "Backup failed"; exit 1; }

test -s "$BACKUP_FILE" || { echo "Backup empty"; exit 1; }
ls -lh "$BACKUP_FILE"

RESTORE_DB="incident_restore_check_$(date +%s)"
dc exec -T postgres sh -c 'createdb -U "$POSTGRES_USER" "$1"' sh "$RESTORE_DB"
dc exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$1" --exit-on-error' sh "$RESTORE_DB" < "$BACKUP_FILE"
dc exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$1" -c "\dt"' sh "$RESTORE_DB"
~~~

Test application-level consistency and protect backups. For permanent deployments, use encrypted off-host backup storage and independently test object recovery.

### Inspect and rollback container version (EC2)

Record the known-good revision/image before rebuilding:

~~~bash
git rev-parse HEAD
sudo docker image inspect incident-platform:local --format '{{.Id}}'
sudo docker tag incident-platform:local incident-platform:rollback
~~~

If a rollback is approved and the prior application is compatible with the current database schema:

~~~bash
sudo docker tag incident-platform:rollback incident-platform:local
dc up -d --no-build --no-deps --force-recreate api
curl --fail http://127.0.0.1:8000/health/ready
~~~

A container rollback does not automatically reverse database migrations. Review schema compatibility and the recovery plan first.

## 17. Git workflow and project documentation

### Regular workflow

~~~powershell
git status
git branch
git diff
git diff --stat

# Example new feature branch:
# git switch -c feature/user-management

git add src/ tests/ docs/ pyproject.toml .github/workflows/ci.yaml
git diff --cached --stat
git diff --cached
git commit -m "feat: complete incident management platform updates"
git push
~~~

Only stage reviewed paths/files that exist in the checkout; do not include private environment, credential, logs or backup files. On a newly created branch, use git push -u origin your-branch-name, then review and merge through the desired workflow.

### Remote contains commits not available locally

If the working tree is clean:

~~~powershell
git status
git fetch origin
git pull --rebase origin main
git push origin main
~~~

If README or other uncommitted changes prevent rebasing, either commit them separately after review, or temporarily stash them:

~~~powershell
git status
git stash push -m "work in progress before rebase"
git pull --rebase origin main
git stash pop
git status
~~~

Resolve conflicts and stage only the corrected files. During a rebase, use git rebase --continue after staging resolved files; use git rebase --abort if necessary to return to the pre-rebase state. Avoid force-pushing main to bypass the remote changes.

### Documentation commands

~~~powershell
New-Item -ItemType Directory -Force docs | Out-Null
New-Item -ItemType Directory -Force docs/screenshots | Out-Null

Invoke-WebRequest -Uri "http://127.0.0.1:8002/openapi.json" -UseBasicParsing -OutFile docs/openapi.json

git status
git add README.md docs/
git commit -m "docs: add project commands and deployment evidence"
git push
~~~

Verify every captured artifact is sanitized and that README links match real files. No extra screenshots are required to use this runbook.

### Optional final release tag

Only after reviewing CI, functional tests and the deployment evidence:

~~~powershell
git status
git rev-parse HEAD
git tag -a v0.1.0 -m "IncidentHub initial validated release"
git push origin v0.1.0
~~~

Use a new version if the tag already exists.

## 18. Troubleshooting and cleanup

### PowerShell curl issue

The original multiline Bash-style curl request failed in Windows PowerShell because curl was an alias for Invoke-WebRequest. Instead:

~~~powershell
Get-Command curl
Get-Command curl.exe
Invoke-RestMethod http://127.0.0.1:8002/health/live
~~~

If curl or sed is missing in Git Bash, use native PowerShell commands instead of assuming Bash tooling exists.

### Port 8000 occupied / WinError 10013

~~~powershell
docker ps --filter publish=8000
Get-NetTCPConnection -LocalPort 8000,8001,8002 -State Listen -ErrorAction SilentlyContinue
Test-NetConnection 127.0.0.1 -Port 8002

python -m uvicorn incident_platform.main:app --reload --host 127.0.0.1 --port 8002
~~~

Do not stop an unrelated process solely because it owns the port.

### Application package not found

~~~powershell
.\.venv\Scripts\Activate.ps1
python -c "import sys; print(sys.executable)"
python -m pip install -e ".[dev]"
python -c "import incident_platform; print(incident_platform.__file__)"
~~~

### Database does not exist

If Alembic reports that incident_demo_db does not exist:

~~~powershell
docker compose config --quiet
docker compose exec postgres psql -U incident_user -d postgres -l
docker compose exec postgres createdb -U incident_user incident_demo_db
$env:INCIDENT_DB_NAME = "incident_demo_db"
python -m alembic upgrade head
~~~

Create only if missing. If Compose requires the SeaweedFS variables, see Section 3.

### Prometheus target DOWN / api DNS error

Check that Prometheus and the API are in the same production project and that the API is healthy:

~~~powershell
dc ps -a
dc logs --tail=100 api
dc logs --tail=100 prometheus
~~~

If API is restarting, fix its error first (for example, missing rate-limit signing secret). Do not change the scrape target blindly. A container that is down cannot serve /metrics.

### Menu link missing or old JavaScript served

~~~powershell
Select-String -Path src/incident_platform/static/api.js -Pattern "admin-users-link"
$js = Invoke-WebRequest -Uri "http://127.0.0.1:8002/static/api.js" -UseBasicParsing -ErrorAction Stop
$js.Content -match "admin-users-link"

python -c "import incident_platform; print(incident_platform.__file__)"
~~~

Expected match True. If HTTP connection fails, first start the correct Uvicorn server; False from an unsuccessful request proves nothing. Use Ctrl+Shift+R to hard refresh and verify the correct origin.

### Authentication / unauthorized

Use the corrected try/catch/finally login script in Section 6. Check account activation through the admin page. Recover forgotten passwords through the actual email recovery workflow; do not bypass password validation. A response of Unauthorized is not a successful login.

### S3 uploads return HTTP 503

~~~powershell
python -c "from incident_platform.config import get_attachment_settings; s=get_attachment_settings(); print(s.attachment_backend, bool(s.s3_bucket), s.s3_endpoint_url is not None)"
~~~

Verify all loaded settings using Section 8. Removing only the environment variable does not clear the equivalent setting stored in .env. AWS smoke test success alone does not prove successful attachments through the app.

### Logs and resource checks (EC2 Bash)

~~~bash
dc logs --tail=100 api
dc logs --tail=50 prometheus
dc logs --tail=50 postgres
dc logs --tail=50 redis
sudo tail -n 50 /var/log/nginx/incident-access.log
sudo docker stats --no-stream
df -h
free -h
~~~

### End-of-session cleanup

- Stop Uvicorn in its terminal with Ctrl+C.
- Stop local or production Compose using the correct project/file flags.
- Clear temporary AWS environment variables (Section 8).
- Clear retained PowerShell login variables:

~~~powershell
Remove-Variable login,headers,password -ErrorAction SilentlyContinue
~~~

- Log out of the application; remove local demo credentials/private downloads according to your retention policy.
- Stop or terminate approved disposable playground resources through the provider, after verifying the correct resource and retaining sanitized evidence.
- Do not delete a bucket, database, volume, or instance that belongs to another environment. Do not publish screenshots of secrets.

## 19. Everyday command sequence

For ordinary local development (existing database and secrets already configured):

~~~powershell
.\.venv\Scripts\Activate.ps1
docker compose up -d postgres redis mailpit
$env:INCIDENT_DB_NAME = "incident_db"
$env:INCIDENT_ATTACHMENT_BACKEND = "local"
python -m alembic upgrade head
python -m uvicorn incident_platform.main:app --reload --host 127.0.0.1 --port 8002
~~~

In a separate terminal:

~~~powershell
Invoke-RestMethod http://127.0.0.1:8002/health/ready
ruff check .
ruff format --check .
~~~

For tests, switch to the dedicated test database and integration flags in Section 10 rather than running against the development/demo database.

For deployment, use the production stack from Section 12 and the AWS process in Section 14.

---

**Supporting project documents:** README.md, README-stepwise.md, docs/architecture.md, docs/database.md, docs/deployment.md, docs/deployment-ecs.md, docs/aws-operations.md, docs/security-exceptions.md, docs/openapi.json.

**Validation scope:** this document records and organizes commands from the development process and prior project documents. It is not an execution transcript or proof that every optional deployment path was completed. Verify the current config models, OpenAPI schema, Compose files and installed tool versions before running commands. Credentials, live reset tokens, production passwords and AWS account details have deliberately been omitted.
