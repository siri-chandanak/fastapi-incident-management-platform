# AWS Operations and Troubleshooting Runbook

**Application:** IncidentHub  
**Deployment:** Ubuntu EC2 / Docker Compose + private Amazon S3  
**Purpose:** Verify, diagnose, maintain and recover the single-host deployment.

Use approved access, synthetic demonstration data and the commands below
from the deployment directory on EC2 unless specified otherwise.

## 1. Operational entry points

Define the shell function again when connecting to a new SSH session:

```bash
dc() {
  sudo docker compose -p incident-prod \
    --env-file .env.production \
    -f compose.prod.yaml \
    -f compose.monitoring.yaml "$@"
}
```

| Service | Check | Healthy result |
| --- | --- | --- |
| API liveness | curl -f http://127.0.0.1:8000/health/live | HTTP 200 |
| API readiness | curl -f http://127.0.0.1:8000/health/ready | HTTP 200 |
| Reverse proxy | curl -f http://127.0.0.1/health/ready | HTTP 200 |
| Compose | dc ps -a | Core services healthy; migrate exited 0 |
| Migrations | dc exec -T api python -m alembic current | Expected revision |
| Monitoring | Prometheus /targets over SSH | API target UP |
| Object storage | Signed S3 head/write/read/delete | Expected HTTP responses and content match |

API readiness checks PostgreSQL and Redis; it does not by itself prove
that S3 uploads or SMTP work.

## 2. Acceptance test: S3 attachment storage

### 2.1 Verify actual loaded settings

```bash
dc exec -T api python - <<'PY'
import boto3
from incident_platform.config import get_attachment_settings
s = get_attachment_settings()
print("Backend:", s.attachment_backend)
print("Bucket:", s.s3_bucket)
print("Region:", s.s3_region)
print("Custom endpoint:", s.s3_endpoint_url is not None)
print("Explicit key:", s.s3_access_key_id is not None)
print("Explicit secret:", s.s3_secret_access_key is not None)
creds = boto3.Session().get_credentials()
print("Credential source:", creds.method if creds else "unavailable")
assert s.attachment_backend == "s3"
assert s.s3_endpoint_url is None
assert s.s3_access_key_id is None
assert s.s3_secret_access_key is None
PY
```

For real AWS the custom endpoint must be absent and any obsolete SeaweedFS
key pair omitted. Credential source may be an instance role or an authorized
temporary sandbox environment. Never print credential values.

### 2.2 Verify object operations from the API container

The following script creates only a new synthetic object under a unique
smoke-test key. It attempts to remove that exact key even if content verification
fails.

```bash
dc exec -T api python - <<'PY'
import boto3
from uuid import uuid4
from incident_platform.config import get_attachment_settings

settings = get_attachment_settings()
assert settings.attachment_backend == "s3"
assert settings.s3_endpoint_url is None
assert settings.s3_access_key_id is None
assert settings.s3_secret_access_key is None
s3 = boto3.client("s3", region_name=settings.s3_region)
bucket = settings.s3_bucket
key = f"smoke-tests/{uuid4()}.txt"
content = b"IncidentHub deployment storage smoke test"

s3.head_bucket(Bucket=bucket)
print("Bucket reachable")
s3.put_object(Bucket=bucket, Key=key, Body=content, ContentType="text/plain")
try:
    response = s3.get_object(Bucket=bucket, Key=key)
    with response["Body"] as body:
        assert body.read() == content
    print("Object upload, retrieval and byte comparison passed")
finally:
    s3.delete_object(Bucket=bucket, Key=key)
    print("Smoke-test delete completed")
PY
```

On a versioned bucket, deleting a key may create a delete marker instead of
physically removing all object versions; use the agreed retention procedure.
A successful script does not prove end-to-end attachment permission enforcement.

### 2.3 Browser acceptance checklist

Using the SSH-tunneled dashboard:

1. Register and sign in as Reporter A.
2. Create an incident with a title of at least five characters and a
   description of at least ten characters.
3. Upload a small synthetic PNG (the application's supported image constraints apply).
4. Verify HTTP 201 from the attachment POST.
5. Find the new object in the intended S3 bucket; keys may be generated UUIDs.
6. Download the screenshot through the authorized application endpoint.
7. Sign in as a different Reporter B in a private browser session.
8. Attempt to access Reporter A's incident and attachment.
9. Confirm unauthorized access is rejected (expected 403 or 404 according to RBAC).
10. Confirm anonymous access to the private S3 object fails.
11. Verify invalid file formats and oversize uploads are rejected.
12. Exercise an authorized status change and inspect audit history.

Record actual status codes and result dates. Do not log or screenshot JWTs,
presigned URLs, access keys, real customer data or private account information.

## 3. Monitoring and observability

### Prometheus

The production scrape configuration should use the Compose service name:

```yaml
global:
  scrape_interval: 15s

scrape_configs:
  - job_name: incident-platform
    metrics_path: /metrics
    static_configs:
      - targets: ["api:8000"]
```

Open http://localhost:19090/targets through the SSH tunnel. Check that
incident-platform is UP, then use the query interface:

| Signal | PromQL |
| --- | --- |
| Availability | `up{job="incident-platform"}` |
| Total requests | `sum(incident_http_requests_total)` |
| Request throughput | `sum(rate(incident_http_requests_total[5m]))` |
| Requests by route | `sum by (route) (incident_http_requests_total)` |
| 5xx requests/sec | `sum(rate(incident_http_requests_total{status=~"5.."}[5m]))` |
| P95 latency (seconds) | `histogram_quantile(0.95, sum by (le) (rate(incident_http_request_duration_seconds_bucket[5m])))` |

Actual metric labels and names must match the implemented instrumentation.
Generate enough traffic and collect sufficient samples before interpreting
rate or percentile graphs. Missing samples are not proof of zero errors.

### Logs and correlation

```bash
dc logs --tail=100 api
dc logs --tail=50 prometheus
dc logs --tail=50 postgres
dc logs --tail=50 redis
sudo tail -n 50 /var/log/nginx/incident-access.log
sudo docker stats --no-stream
df -h
free -h
```

Find a failed request by its X-Request-ID response header and match
the structured application log. Capture the HTTP method, route template,
status code, duration and correlation ID. Redact attachment filenames or
identifiers if sensitive. Do not enable verbose AWS SDK wire logging in a
shared environment; it can expose request details.

Proposed monitoring improvements (not implemented merely by this guide):
Alertmanager for scrape-down, elevated 5xx rate and latency; host and database
metrics; bounded retention; centralized log aggregation; notification routing.
Set thresholds from a measured baseline and agreed SLOs, not arbitrary targets.

## 4. Troubleshooting matrix

| Symptom | First investigation | Corrective action |
| --- | --- | --- |
| POST attachment returns 503 | Verify loaded attachment settings and container credentials | Fix endpoint/credentials; rerun smoke and upload |
| Direct S3 succeeds but no object appears | Check app port/backend, target bucket, custom endpoint and upload status | Restart the correct API with real AWS config; verify new upload |
| 422 incident creation | Inspect JSON error details and Request Payload | Title >=5 chars, description >=10, valid severity |
| 401 after restart | Session token expired or signing key changed | Sign in again; confirm configured JWT key/issuer/audience |
| RedisSettings validation failure: rate_limit_key_secret | Check protected env file for required key | Generate independent rate-limit key; recreate API |
| API restart loop | dc logs --tail=100 api | Address startup validation, network or secrets; avoid deleting volumes |
| Prometheus target DOWN / api DNS missing | dc ps -a; migration and API logs | Fix API health and ensure shared Compose network |
| Nginx 502 | Verify loopback API readiness | Correct upstream or restart healthy service |
| Nginx 413 | Compare proxy and application upload limits | Keep bounded multipart overhead; do not disable validation |
| EC2 S3 AccessDenied | Role identity, intended bucket, policy and permitted sandbox actions | Scope missing permissions; do not make S3 public |
| ExpiredToken / InvalidAccessKeyId | Check lab session lifetime and authorized credential source | Refresh permitted credentials or start a new lab |
| SSH timeout | Instance health, public route/IP, source security group | Correct authorized ingress; do not open SSH to all |
| PostgreSQL authentication failure after changing env | Existing volume initialized with old password | Perform coordinated DB rotation; preserve data |
| Docker build fails or host runs out of RAM | df -h; free -h; build logs | Use permitted larger host, reduce workload, free only safe data |

### Actual configuration issue encountered in development

The laptop's direct STS, HeadBucket and S3 write/read/delete tests passed,
but the attachment API returned 503. Inspection of application settings
identified a stale SeaweedFS endpoint:

```text
s3_endpoint_url = http://127.0.0.1:9000
```

For real S3 the correct value is Python None (the optional environment
variable is omitted). Remove the stale endpoint from the deployed environment,
recreate the API and verify loaded configuration. Direct AWS success alone
does not establish that the application is using AWS. An application-level
upload and download must still be tested.

For local Windows investigation, run PowerShell in the same environment used
to start Uvicorn:

```powershell
Remove-Item Env:INCIDENT_S3_ENDPOINT_URL -ErrorAction SilentlyContinue
python -c "from incident_platform.config import get_attachment_settings; s = get_attachment_settings(); print(s.attachment_backend, s.s3_bucket, s.s3_endpoint_url)"
```

Also remove the configured custom endpoint from local .env before restarting.
Do not silently redirect existing SeaweedFS attachment records to a different
bucket; migrate and verify the old objects or use a disposable database.

## 5. Database backup and restore drill

Create a restricted directory and write a custom-format dump:

```bash
umask 077
mkdir -p ~/incident-backups
BACKUP_FILE="$HOME/incident-backups/incident-$(date +%Y%m%d-%H%M%S).dump"
dc exec -T postgres sh -c \
  'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
  > "$BACKUP_FILE" || { echo "Backup failed"; exit 1; }
test -s "$BACKUP_FILE" || { echo "Backup empty"; exit 1; }
ls -lh "$BACKUP_FILE"
```

A nonempty file is not sufficient evidence of successful recovery.
Restore to a new disposable database, not incident_db:

```bash
RESTORE_DB="incident_restore_check_$(date +%s)"
dc exec -T postgres sh -c \
  'createdb -U "$POSTGRES_USER" "$1"' sh "$RESTORE_DB"
dc exec -T postgres sh -c \
  'pg_restore -U "$POSTGRES_USER" -d "$1" --exit-on-error' \
  sh "$RESTORE_DB" < "$BACKUP_FILE"
dc exec -T postgres sh -c \
  'psql -U "$POSTGRES_USER" -d "$1" -c "\dt"' sh "$RESTORE_DB"
```

Verify representative incident and attachment record counts, integrity,
and the expected schema revision. Do not mark restoration successful if
pg_restore or data validation fails. Delete the disposable restore database
only after checking its name and that it is not used by the application.

For a real environment, store encrypted backups outside the primary host,
define retention and access permissions, and test restoration periodically.
A PostgreSQL dump contains attachment metadata, not S3 contents. Protect
S3 objects independently through approved versioning/backup and recovery
procedures. Redis rate-limit counters are not the authoritative incident data.

## 6. Deployment changes and rollback

Before replacing the API image:

1. Confirm the exact old Git SHA and image ID.
2. Review a passing CI result and any approved security exception.
3. Back up PostgreSQL and retain the previous image.
4. Review forward/backward migration compatibility.
5. Run migration once; confirm success before updating the application.
6. Check readiness, S3 attachment operations, RBAC and monitoring.

For the current local image tag:

```bash
sudo docker tag incident-platform:local incident-platform:rollback
```

If an application-only rollback is compatible with the database schema:

```bash
sudo docker tag incident-platform:rollback incident-platform:local
dc up -d --no-build --no-deps --force-recreate api
curl --fail http://127.0.0.1:8000/health/ready
```

Use versioned immutable images and a tested release procedure for a permanent
environment. Do not assume an application rollback reverses migrations.
An incompatible schema requires a planned migration or database restore,
with explicit data-loss and downtime assessment.

## 7. Secret handling and rotation

- Store .env.production with mode 0600 and keep it out of Git and image layers.
- Use an instance role or authorized temporary credentials, not hardcoded AWS keys.
- Treat credentials shown in screenshots or logs as exposed.
- Rotate leaked JWT, Redis and rate-limit secrets; coordinate changes with clients.
- Do not regenerate the existing database password without changing PostgreSQL's
  actual role password.
- Recreate affected services so they read new values; a process restart that
  does not reload the container environment may be insufficient.
- JWT rotation invalidates tokens; rate-limit key rotation changes the key space.
- Review log handling and remove leaked data from public artifacts.
- Do not paste values into issue trackers, screenshots or terminal history.

## 8. Cleanup and cost control

Use KodeKloud only within its authorized resource and time limits. Before
closing the session, retain sanitized evidence and any allowed synthetic data.

```bash
dc down
```

This stops/removes the deployment containers without intentionally deleting
named database volumes. Do not add -v unless you explicitly intend data deletion.

Terminate the disposable EC2 instance when no longer needed, and remove
only lab-owned resources you are authorized to delete. Confirm retained EBS
volumes, S3 object versions and any additional resources; they may persist
or incur charges in a normal AWS account. Delete the temporary IAM access key
and clear the local credential environment. Never delete a shared bucket or
an active database volume for troubleshooting.

On Windows:

```powershell
Remove-Item Env:AWS_ACCESS_KEY_ID -ErrorAction SilentlyContinue
Remove-Item Env:AWS_SECRET_ACCESS_KEY -ErrorAction SilentlyContinue
Remove-Item Env:AWS_SESSION_TOKEN -ErrorAction SilentlyContinue
```

## 9. Validation evidence template

| Validation | Date (UTC) | Git SHA | Result | Sanitized evidence |
| --- | --- | --- | --- | --- |
| CI | | | Pending | |
| Migration | | | Pending | |
| API readiness | | | Pending | |
| EC2 container S3 CRUD | | | Pending | |
| Browser upload/download | | | Pending | |
| Reporter ownership denial | | | Pending | |
| Reverse proxy | | | Pending | |
| Prometheus target | | | Pending | |
| Backup restoration | | | Pending | |
| Sandbox cleanup | | | Pending | |

## References

- [PostgreSQL 16 pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html)
- [PostgreSQL 16 pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html)
- [S3 public access protection](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html)
- [EC2 deployment guide](deployment.md)
