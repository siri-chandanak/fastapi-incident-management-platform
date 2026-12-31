# AWS EC2 Deployment Guide

> **Scope:** Single-host, production-oriented demonstration of IncidentHub
> (FastAPI Incident Management Platform). This guide is designed for an
> Ubuntu EC2 instance or VPS, including an authorized temporary AWS playground.
> It is not a claim of production readiness or high availability.

## 1. Deployment architecture

```mermaid
flowchart TB
    Browser["Browser on developer workstation"] -->|SSH tunnel, or HTTPS on a verified domain| Proxy
    subgraph EC2["EC2 / Ubuntu 24.04"]
        Proxy["Nginx reverse proxy"]
        Proxy -->|"127.0.0.1:8000"| API
        subgraph Docker["Docker Compose network: incident-prod"]
            API["FastAPI / Uvicorn"]
            Pg[("PostgreSQL 16")]
            Redis[("Redis 7")]
            Migration["Alembic migration job"]
            Prom["Prometheus"]
            API --> Pg
            API --> Redis
            Migration --> Pg
            Prom -->|"api:8000/metrics"| API
        end
    end
    API -->|HTTPS, signed AWS requests| S3[("Private Amazon S3 bucket")]
    API -.->|Optional configured SMTP| Mail["SMTP provider"]
    Role["EC2 IAM instance role"] -.->|Managed credentials| API
    CI["GitHub Actions: tests, audit, build"] -.->|Reviewed revision| API
```

| Component | Purpose |
| --- | --- |
| EC2 | Linux compute host for the demo |
| Nginx | Reverse proxy, request forwarding, optional TLS |
| FastAPI | REST API, authentication, authorization and Jinja2 UI |
| PostgreSQL | Users, incidents, comments, attachment metadata, audit history |
| Redis | Rate-limiting state |
| Amazon S3 | Validated screenshot contents in a private bucket |
| Alembic | Separate, one-shot schema migration |
| Prometheus | HTTP metrics and service availability |
| GitHub Actions | Quality, security and build checks |

**Data flow:** a signed-in reporter submits a screenshot to FastAPI; the application
authorizes the incident operation, validates image properties and writes the object
to S3 through Boto3. PostgreSQL stores the attachment record and object reference.
The application authorizes subsequent downloads. Public object access is unnecessary.

## 2. Prerequisites and deployment decisions

- A sandbox or AWS account in which EC2, S3 and the required IAM operations are authorized.
- Remaining sandbox time sufficient for deployment and verification; use synthetic data only.
- An approved, tested Git revision. Review any still-open security exception before release.
- AWS Region: `us-east-1` in this example; substitute an allowed region if necessary.
- Ubuntu Server 24.04 LTS, x86_64; 2 vCPUs and 4 GiB RAM as a starting point (e.g. t3.medium if permitted).
- 20 GiB encrypted gp3 root storage as a demonstration starting point; monitor free space.
- Public IP and route for SSH on the demo host; inbound access restricted to the operator's IP.
- SSH key stored privately; do not add the key file to Git.
- A private S3 general-purpose bucket in the selected Region.
- For permanent public access, a domain you control and working HTTPS.
- Confirm the exact environment variable names in `src/incident_platform/config.py`
  and the Compose definitions in the revision being deployed.

The sizing above is an initial lab assumption, not a benchmark or capacity guarantee.
A one-host deployment has a single point of failure.

## 3. Network exposure

| Port | Source / access | Destination |
| --- | --- | --- |
| TCP 22 | Operator public IP /32 | EC2 SSH |
| TCP 80, 443 | Only when public HTTPS deployment is approved | Nginx |
| TCP 8000 | Loopback on EC2; Docker internal network | API |
| TCP 9090 | Loopback on EC2; SSH tunnel only | Prometheus |
| TCP 5432 | Private Compose network only | PostgreSQL |
| TCP 6379 | Private Compose network only | Redis |
| TCP 443 outbound | Approved AWS endpoints, registry and dependencies | S3 / external services |

Keep the public security group closed to 5432, 6379, 8000 and 9090.
Use an SSH tunnel for the playground demo; keep 80 and 443 closed publicly
until a legitimate public TLS deployment is ready.

## 4. Configure the private S3 bucket and IAM

1. Open the S3 console and create a general-purpose bucket in the chosen Region.
2. Choose a unique name and keep Block Public Access enabled.
3. Keep ACLs disabled with Bucket owner enforced.
4. Use SSE-S3 default encryption for the demo. Evaluate SSE-KMS and its
   policy/cost implications for a permanent deployment.
5. Do not enable public website hosting or public object permissions.
6. For a lasting environment, evaluate versioning, lifecycle retention and
   backup requirements. A temporary playground cannot provide durable retention.

### Preferred credential method: EC2 instance role

Create a role trusted by EC2 only if your account permits it. Attach an
identity-based policy scoped to the actual attachment bucket, using the existing
`deploy/aws/s3-policy.example.json`, and associate the role with the instance.
The role should have only required object read/write/delete and bucket-level
permissions (such as ListBucket if the application performs HeadBucket).

Example policy (replace the placeholder; do not copy it into the bucket-policy editor):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "BucketAccess",
      "Effect": "Allow",
      "Action": ["s3:ListBucket", "s3:GetBucketLocation"],
      "Resource": "arn:aws:s3:::YOUR_PRIVATE_BUCKET"
    },
    {
      "Sid": "AttachmentObjectAccess",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::YOUR_PRIVATE_BUCKET/*"
    }
  ]
}
```

Use a narrower object prefix once the application's actual object-key layout
is verified. Require IMDSv2; containerized clients may need a metadata response
hop limit of 2. Protect metadata access from untrusted workloads on the host.
Do not embed access keys in the Docker image.

### Temporary playground fallback

If the provider prohibits roles but permits the existing playground-issued
credentials on EC2, enter them into protected API-service configuration only
for the temporary test. If the existing Compose anchor shares an env_file with
the migration job, use a separate restricted API-only env file rather than
passing AWS credentials to a job that does not need them. Confirm Compose
loads that file into the API service. Include a session token when required.
Remove the credentials and revoke/delete the lab access key after the test.
If programmatic access is denied, stop and use the supported sandbox workflow;
do not attempt to circumvent account restrictions.

## 5. Launch the EC2 instance

In the EC2 console:

- Name: incident-platform-server
- AMI: Ubuntu Server 24.04 LTS, x86_64
- Instance type: t3.medium or equivalent permitted size
- Key pair: incident-platform-key (RSA .pem for OpenSSH)
- Network: authorized public subnet; auto-assigned public IPv4 for SSH
- Security group: SSH from My IP only
- Metadata: IMDSv2 required where supported

Wait for instance health checks to succeed. Save the SSH key securely.

On Windows PowerShell:

```powershell
$EC2_IP = "YOUR_EC2_PUBLIC_IP"
$KEY = "$HOME\Downloads\incident-platform-key.pem"
ssh -i "$KEY" "ubuntu@$EC2_IP"
```

Verify the host identity and SSH fingerprint before accepting a new host key.
All remaining Bash commands run on the EC2 instance unless otherwise labeled.

```bash
whoami
lsb_release -a
free -h
df -h
```

## 6. Install Docker and Nginx

Follow the [official Docker Ubuntu installation guide](https://docs.docker.com/engine/install/ubuntu/)
to configure the signed vendor APT repository. For a fresh Ubuntu host:

```bash
sudo apt update
sudo apt install -y ca-certificates curl git nginx
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources <<EOF_APT
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF_APT
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker compose version
sudo docker run --rm hello-world
```

Use `sudo docker` in the lab; Docker daemon access is privileged.
Apply approved OS security updates and schedule any required reboot.

## 7. Retrieve a reviewed project revision

If the repository is public or the instance has an authorized Git connection:

```bash
git clone https://github.com/siri-chandanak/fastapi-incident-management-platform.git
cd fastapi-incident-management-platform
git rev-parse HEAD
```

For a private repository without Git credentials on EC2, transfer a committed
archive over SSH instead. Run from the local repository in PowerShell:

```powershell
git status
git archive --format=tar.gz -o "$env:TEMP\incidenthub.tar.gz" HEAD
scp -i "$KEY" "$env:TEMP\incidenthub.tar.gz" "ubuntu@${EC2_IP}:~/incidenthub.tar.gz"
```

Then on EC2:

```bash
mkdir -p ~/fastapi-incident-management-platform
tar -xzf ~/incidenthub.tar.gz -C ~/fastapi-incident-management-platform
cd ~/fastapi-incident-management-platform
```

An archive excludes untracked files, but does not remove secrets that were
accidentally committed. Inspect the tracked revision before transferring it.
Do not transfer laptop .env files or a populated local virtual environment.

## 8. Configure the deployment

```bash
umask 077
test -e .env.production || cp .env.production.example .env.production
chmod 600 .env.production
nano .env.production
```

Ensure the following settings are present using the actual bucket name:

```dotenv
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
```

For Amazon S3, omit `INCIDENT_S3_ENDPOINT_URL` entirely; omit the explicit
SeaweedFS access-key settings. A value such as `http://127.0.0.1:9000` redirects
Boto3 to the local S3-compatible endpoint, not Amazon S3.

Keep the required settings from the example. Configure legitimate SMTP settings,
a frontend reset URL appropriate for the deployment and a sender address if
email delivery will be tested. Confirm keys against the actual EmailSettings
model; do not invent or guess them.

Generate independent database, Redis, JWT and rate-limit secrets on a **new**
deployment before its initial database setup:

```bash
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
lines += [f"{name}={value}" for name, value in values.items()]
p.write_text("\n".join(lines) + "\n")
p.chmod(0o600)
print("Initial deployment secrets configured.")
PY
```

Do not rerun this script on an initialized database. Password rotation requires
changing credentials in the service and its clients in a coordinated operation.
Rotating JWT keys invalidates existing access tokens. Do not print the
environment file, resolved Compose configuration or credential-bearing URLs.

The Compose configuration is expected to set the internal Redis connection
URL using the Redis password. Verify the actual file uses the correct service
names and forwards the environment file to the API and migration service.

## 9. Build, migrate and start services

Define this shortcut in the current Bash session from the repository directory:

```bash
dc() {
  sudo docker compose -p incident-prod \
    --env-file .env.production \
    -f compose.prod.yaml \
    -f compose.monitoring.yaml "$@"
}
dc config --quiet
dc up -d --build
dc ps -a
dc logs migrate
dc logs --tail=100 api
```

Expected: PostgreSQL and Redis healthy; migration exits with status 0;
API healthy; Prometheus running. If the migration fails, resolve it before
making the API available. Do not run destructive migrations against live data.

```bash
curl --fail http://127.0.0.1:8000/health/live
curl --fail http://127.0.0.1:8000/health/ready
dc exec -T api python -m alembic current
```

Verify the application container resolves the expected S3 configuration:

```bash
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
print("Bucket:", s.s3_bucket)
print("HTTP status:", response["ResponseMetadata"]["HTTPStatusCode"])
PY
```

A successful HeadBucket demonstrates bucket connectivity; it is not a complete
attachment test. See [operations and troubleshooting](aws-operations.md) for
an object CRUD smoke test and authorization verification.

Bootstrap the initial administrator:

```bash
dc exec api python -m incident_platform.cli.create_admin \
  --name "Platform Admin" --email admin@example.com
```

Enter a unique strong password interactively. The EC2 database does not
automatically contain your development users or incident records.

## 10. Nginx reverse proxy and private demonstration

Keep Nginx bound to loopback for the playground. Use the existing
`deploy/nginx/incident-platform.conf` as a starting point; adapt it for
the private tunnel below.

Create `/etc/nginx/sites-available/incident-platform`:

```nginx
log_format incident_safe
    '$remote_addr "$request_method $uri" '
    '$status $body_bytes_sent $request_time';

server {
    listen 127.0.0.1:80;
    server_name localhost;
    client_max_body_size 12m;

    access_log /var/log/nginx/incident-access.log incident_safe;
    error_log /var/log/nginx/incident-error.log;

    location = /metrics { return 404; }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $http_host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Request-ID $request_id;
        proxy_connect_timeout 5s;
        proxy_read_timeout 60s;
        proxy_send_timeout 60s;
    }
}
```

The proxy body limit allows overhead for the application's 10 MiB image limit.
The application still enforces file size, type, pixel limit and authorization.
The access log uses the path rather than query strings. Restrict log access;
error logs may still contain sensitive information and must be reviewed.

On the dedicated demo instance:

```bash
sudo ln -s /etc/nginx/sites-available/incident-platform \
  /etc/nginx/sites-enabled/incident-platform
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
curl --fail http://127.0.0.1/health/ready
```

Inspect the Docker network gateway:

```bash
sudo docker network inspect incident-prod_default \
  --format '{{(index .IPAM.Config 0).Gateway}}'
```

Verify the actual source address received by Uvicorn for Nginx connections.
Set FORWARDED_ALLOW_IPS to that trusted address only if confirmed, then
recreate the API with `dc up -d --no-deps --force-recreate api`. Do not
trust all sources. In an SSH tunnel demonstration, requests may appear to
originate from the tunnel endpoint rather than distinct external users.

On Windows PowerShell (leave the tunnel running):

```powershell
ssh -i "$KEY" -N -o ExitOnForwardFailure=yes `
  -L 127.0.0.1:18080:127.0.0.1:80 `
  -L 127.0.0.1:19090:127.0.0.1:9090 `
  "ubuntu@$EC2_IP"
```

| URL on workstation | Purpose |
| --- | --- |
| http://localhost:18080/dashboard | EC2-hosted dashboard |
| http://localhost:18080/docs | Swagger UI |
| http://localhost:18080/health/ready | Readiness |
| http://localhost:19090/targets | Prometheus target health |

The connection between the operator and EC2 is encrypted by SSH. This is
a private demonstration, not a public HTTPS deployment.

## 11. Optional public HTTPS on a permanent domain

Only if authorized and you control the domain:

1. Configure DNS to point the domain at the public ingress.
2. Change Nginx to listen on port 80 and use the exact domain as server_name.
3. Allow appropriate HTTP/HTTPS inbound access; retain private backend ports.
4. Validate and reload Nginx; provision a certificate before login traffic.
5. Follow the [Certbot Nginx instructions](https://certbot.eff.org/instructions?ws=nginx&os=snap).

```bash
sudo nginx -t
sudo systemctl reload nginx
sudo snap install --classic certbot
sudo /snap/bin/certbot --nginx -d incidents.example.com
sudo /snap/bin/certbot renew --dry-run
```

Replace incidents.example.com with a real controlled domain. Verify the
certificate chain, HTTPS redirect, browser access and the application's
password recovery URL. Restrict or disable public Swagger and metrics as
appropriate. Do not transmit login credentials over public plaintext HTTP.

## 12. Deployment evidence and acceptance

| Check | Status at documentation creation |
| --- | --- |
| Direct AWS authentication from developer workstation | Verified: HTTP 200 |
| Direct S3 bucket access and object write/read/delete | Verified by workstation smoke test |
| Incident creation through local application | Verified |
| S3 application upload after removing local endpoint | Pending evidence |
| EC2 containers, health and migration | Pending evidence |
| S3 access from EC2 container | Pending evidence |
| EC2 end-to-end upload, download and ownership denial | Pending evidence |
| Nginx reverse proxy and SSH tunnel | Pending evidence |
| Prometheus target UP on EC2 | Pending evidence |
| Database restore drill | Pending evidence |
| Public HTTPS and SMTP recovery | Optional; not verified |
| ECS Fargate deployment | Proposed, not provisioned |

Update the table only after actual checks succeed. Record the date, commit SHA,
test result, relevant resource type and sanitized screenshot. Do not document
a temporary access key, token, public IP or account identifier.

## 13. Known limitations and cleanup

- Single-host deployment is not highly available.
- Sandbox lifetime limits data retention and access-key validity.
- The database and S3 object contents require separate backup/restore controls.
- Background email delivery is best-effort unless a durable notification
  mechanism is added.
- Production sizing, load tests, multi-zone failover and disaster recovery
  objectives have not been established.
- A dependency-specific security exception is not a vendor security patch;
  review `security-exceptions.md` and remove exceptions when remediated.
- Run the shutdown procedure in [aws-operations.md](aws-operations.md) after
  the demo.

## References

- [EC2 SSH connectivity](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/connect-to-linux-instance.html)
- [IAM roles for EC2](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_switch-role-ec2.html)
- [EC2 metadata options](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-IMDS-new-instances.html)
- [Amazon S3 Block Public Access](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html)
- [Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [Certbot and Nginx](https://certbot.eff.org/instructions?ws=nginx&os=snap)
- [Serverless deployment alternative](deployment-ecs.md)
