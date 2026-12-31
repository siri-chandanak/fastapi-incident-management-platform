# AWS ECS Fargate Deployment Alternative

> **Status: proposed architecture.** The project uses Docker Compose on a
> single host for the EC2 demonstration. This document describes how to migrate
> the application to managed container infrastructure; it does not assert
> that Fargate, RDS, ElastiCache or an ALB have been provisioned and tested.

## 1. Architecture

```mermaid
flowchart TB
    Users["Users"] -->|"HTTPS"| ALB
    CI["GitHub Actions / reviewed release"] -->|"Immutable image"| ECR
    subgraph VPC["AWS VPC — two Availability Zones"]
        ALB["Public ALB + ACM certificate"]
        subgraph Private["Private application subnets"]
            API1["Fargate API task AZ A"]
            API2["Fargate API task AZ B"]
            Migration["One-off Alembic task"]
        end
        DB[("Private RDS PostgreSQL")]
        Redis[("Private ElastiCache")]
        ALB --> API1
        ALB --> API2
        API1 --> DB
        API2 --> DB
        API1 --> Redis
        API2 --> Redis
        Migration --> DB
    end
    ECR["ECR private registry"] -.-> API1
    ECR -.-> API2
    S3[("Private S3 attachment bucket")]
    API1 --> S3
    API2 --> S3
    Secrets["AWS Secrets Manager"] -.-> API1
    Secrets -.-> API2
    Secrets -.-> Migration
    Logs["CloudWatch Logs / Metrics"]
    API1 --> Logs
    API2 --> Logs
    Migration --> Logs
```

Use one image for the application and a separately invoked migration task.
Keep application replicas stateless: PostgreSQL owns persistent incident data,
Redis shares rate-limit state, S3 holds attachment bytes. Do not rely on
container-local storage for objects that must be available to other replicas.

## 2. Why move beyond EC2 Compose?

| Component | EC2 demonstration | Proposed ECS architecture |
| --- | --- | --- |
| Compute | One configurable virtual machine | Managed Fargate tasks |
| Routing | Nginx | Application Load Balancer |
| Database | PostgreSQL container | RDS PostgreSQL |
| Shared state | Redis container | ElastiCache |
| Attachment data | S3 | S3 |
| Scaling | Manual | Service autoscaling |
| Secrets | Protected environment file | Secrets Manager |
| Image | Local Docker build | ECR immutable revision |
| Logs and metrics | Docker logs / Prometheus | CloudWatch and per-task metrics |
| TLS | SSH tunnel or Nginx/Certbot | ALB with ACM |

Fargate removes host management from the application team, not operational
responsibility. Managed databases, multi-zone networking, health checks,
rollout strategy and measured availability are still required.

## 3. AWS infrastructure design

| Resource | Starting proposal | Responsibility |
| --- | --- | --- |
| ECR | Private repository, immutable SHA tags | Store reviewed image versions |
| ECS | Fargate, awsvpc network, Linux x86_64 | Orchestrate containers |
| API tasks | 0.5 vCPU / 1 GiB each; desired count 2 | Initial sizing to validate by load tests |
| ALB | Public subnets in >=2 AZs; IP target type | Route HTTPS to private tasks |
| ACM | Certificate for controlled DNS name | TLS termination |
| RDS | PostgreSQL 16 where available; private; encryption | Authoritative incident data |
| ElastiCache | Private Redis-compatible cluster; encryption/auth | Shared rate limits |
| S3 | Private bucket; encryption; retention policy | Screenshot objects |
| Secrets Manager | DB, Redis, JWT, rate-limit and SMTP secrets | Protected configuration |
| CloudWatch | Per-service log groups, metric and alert strategy | Observability |

Costs depend on region, runtime, traffic, provisioned services and data.
An ALB, NAT gateways, RDS and ElastiCache may have continuing costs
even if application traffic is low. Do not provision this stack in a
restricted playground without authorization. Size and estimate using
the AWS Pricing Calculator before a real deployment.

## 4. Network and access model

- Public ingress: HTTPS 443 on ALB; HTTP 80 only for HTTPS redirect if needed.
- ALB security group: approved public audience or private access pattern.
- ECS task security group: inbound 8000 only from the ALB security group.
- RDS security group: inbound 5432 only from application and migration task SGs.
- Redis-compatible cluster security group: inbound 6379 only from application SG.
- Tasks use private IPs, with required egress via appropriately configured
  VPC endpoints or controlled NAT. Plan connectivity to ECR, S3, Secrets
  Manager and CloudWatch Logs.
- No public PostgreSQL, Redis or Fargate task IPs. Use approved operator access.
- Health check path: /health/ready with HTTP 200 expected.
- Keep /metrics inaccessible from the public ALB, for example by an
  explicit listener rule. Scrape through an approved private monitoring path.
- Trust only validated proxy paths and test forwarded-header parsing.

For Fargate awsvpc networking, use IP targets rather than instance targets.
Verify security groups and health check availability before changing DNS.

## 5. IAM and credential separation

| Identity | Permissions |
| --- | --- |
| Task execution role | ECS platform image retrieval, logs and configured secret retrieval |
| Application task role | Only S3 object and required bucket operations |
| Migration task role | Only AWS APIs required by migrations; database auth is separately configured |
| CI deployment identity | ECR push and narrowly scoped ECS rollout / pass-role permissions |
| Operator | Reviewed infrastructure and troubleshooting permissions |

Use the bucket-scoped IAM policy example in the repository for the
application task role. Avoid permanent AWS access keys in images,
task definitions or code. The role used by application code is not
the same as the ECS task execution role.

For CI/CD from GitHub, consider short-lived OIDC federation with
repository, branch/environment and audience conditions. Do not store
permanent AWS credentials in workflow YAML. Approve the actual role
policy and deployment environment before enabling automation.

## 6. Build and publish a versioned image

Prerequisites: authorized AWS CLI session, ECR repository already created,
Docker installed, Git working tree reviewed and tests passed.

Illustrative Bash commands (replace placeholders):

```bash
AWS_REGION=us-east-1
AWS_ACCOUNT_ID="YOUR_AWS_ACCOUNT_ID"
ECR_REPOSITORY="incident-platform"
SHA="$(git rev-parse HEAD)"
REGISTRY="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
IMAGE="${REGISTRY}/${ECR_REPOSITORY}:${SHA}"

aws ecr get-login-password --region "$AWS_REGION" | \
  docker login --username AWS --password-stdin "$REGISTRY"
docker build -t "$IMAGE" .
docker push "$IMAGE"
```

Use an immutable tag or a verified image digest in the task definition.
Keep a previous known-good digest for rollback. Avoid using latest as the
deployment identifier. Ensure dependency vulnerability and container image
scans are reviewed before promotion.

## 7. Configure managed PostgreSQL and Redis

Before deployment, verify application support for:

- RDS PostgreSQL hostname, port, database name, user and password settings.
- A verified TLS PostgreSQL connection to the managed database.
  Confirm the exact SSL parameters and trusted CA setup in the asyncpg
  and SQLAlchemy configuration rather than relying on defaults.
- A TLS Redis connection (rediss:// where supported) and correct
  managed Redis authentication format.
- Bounded database pool sizes for multiple application replicas.
- Network access from API tasks and the migration job.
- RDS backup retention, recovery, encryption and restore drills.
- Stable shared Redis rate-limit secrets across all API replicas.

If the current application does not support the required TLS parameters,
extend and test the relevant configuration before deploying. Do not disable
managed service encryption to work around an incompatibility.

## 8. Fargate task definition design

The following is a **template**, not a directly deployable definition.
Replace placeholders with actual reviewed resources and use the exact
application settings supported by the Git revision.

```json
{
  "family": "incident-platform",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "512",
  "memory": "1024",
  "executionRoleArn": "YOUR_EXECUTION_ROLE_ARN",
  "taskRoleArn": "YOUR_APPLICATION_TASK_ROLE_ARN",
  "runtimePlatform": {
    "operatingSystemFamily": "LINUX",
    "cpuArchitecture": "X86_64"
  },
  "containerDefinitions": [
    {
      "name": "api",
      "image": "YOUR_ECR_IMAGE_URI_WITH_SHA_OR_DIGEST",
      "essential": true,
      "portMappings": [
        {"containerPort": 8000, "protocol": "tcp"}
      ],
      "environment": [
        {"name": "INCIDENT_DB_HOST", "value": "YOUR_RDS_ENDPOINT"},
        {"name": "INCIDENT_DB_PORT", "value": "5432"},
        {"name": "INCIDENT_DB_NAME", "value": "incident_db"},
        {"name": "INCIDENT_DB_USER", "value": "incident_user"},
        {"name": "INCIDENT_ATTACHMENT_BACKEND", "value": "s3"},
        {"name": "INCIDENT_S3_BUCKET", "value": "YOUR_PRIVATE_BUCKET"},
        {"name": "INCIDENT_S3_REGION", "value": "us-east-1"},
        {"name": "AWS_DEFAULT_REGION", "value": "us-east-1"}
      ],
      "secrets": [
        {"name": "INCIDENT_DB_PASSWORD", "valueFrom": "YOUR_DB_PASSWORD_SECRET_ARN"},
        {"name": "INCIDENT_REDIS_URL", "valueFrom": "YOUR_REDIS_URL_SECRET_ARN"},
        {"name": "INCIDENT_JWT_SECRET", "valueFrom": "YOUR_JWT_SECRET_ARN"},
        {"name": "INCIDENT_RATE_LIMIT_KEY_SECRET", "valueFrom": "YOUR_RATE_LIMIT_SECRET_ARN"}
      ],
      "logConfiguration": {
        "logDriver": "awslogs",
        "options": {
          "awslogs-group": "/ecs/incident-platform",
          "awslogs-region": "us-east-1",
          "awslogs-stream-prefix": "api"
        }
      }
    }
  ]
}
```

Create the CloudWatch log group with an appropriate retention policy first.
Add the verified TLS configuration, application-specific proxy trust,
email delivery configuration and any other required settings. Use actual
secret ARNs or the correct secret JSON-key reference syntax. Ensure the
default Docker command binds Uvicorn to 0.0.0.0:8000; exclude development
reload mode. Keep one worker per container if using in-process metrics,
or implement and validate multiprocess metric aggregation.

All replicas must share consistent JWT and rate-limit secret settings.
Secret rotation must be followed by a controlled rollout because
environment-injected values are not automatically refreshed in running tasks.

## 9. Run migrations independently

1. Build and register a migration task definition (same verified image;
   command: python -m alembic upgrade head).
2. Supply only required database configuration and secrets.
3. Ensure the migration task has authorized RDS network access.
4. Invoke exactly one migration task in the appropriate private subnets.
5. Wait for task completion and inspect exit code and CloudWatch logs.
6. Stop the deployment if migration fails.
7. Only then update the API service.

Avoid running schema-changing migrations concurrently in all API replicas.
Use backward-compatible schema changes where feasible to support rolling
deployments. Make a database backup before a schema change.

## 10. Deploy the ECS service

- Define service desired count: initially 2, spread across AZs as supported.
- Attach to the ALB target group on container port 8000.
- Configure /health/ready as the target health check.
- Enable deployment failure detection and rollback where appropriate.
- Confirm healthy targets before switching production traffic.
- Verify public HTTPS, authentication, incident CRUD, file upload/download
  and authorization by a second unrelated reporter.
- Check application logs and resource use. Adjust autoscaling based on measured
  service metrics and database capacity, not just CPU.

A migration must still be considered during rollback; redeploying a previous
task definition does not undo the database schema change.

## 11. Observability and reliability

Collect structured logs with request IDs in CloudWatch. Monitor ALB
target health, HTTP 5xx, latency, task restarts, CPU/memory, RDS storage
and active connections, Redis health and S3 errors. Never publish private
application metrics on the public internet.

The existing in-process Prometheus metrics must be scraped per task or
aggregated by a validated monitoring solution; a single scrape of the
load balancer can miss replicas. Configure private scraping/discovery
or managed monitoring separately.

Define SLOs, recovery-point and recovery-time objectives with stakeholders
after measuring workload and testing recovery. Two API tasks alone do not
prove end-to-end high availability.

## 12. Validation criteria before implementation is considered complete

- [ ] Immutable image built and pushed from reviewed Git SHA
- [ ] Application and execution roles restricted to required permissions
- [ ] Private RDS and Redis with verified TLS
- [ ] One migration task succeeds
- [ ] Two API tasks healthy
- [ ] HTTPS and ALB target health verified
- [ ] Registration, login, incident and screenshot workflows pass
- [ ] Unauthorized cross-reporter access denied
- [ ] S3 remains private
- [ ] Metrics and sanitized logs collected per task
- [ ] Database recovery and rollback rehearsed
- [ ] Cost, cleanup and limitations documented

## References

- [ECS IAM roles](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/ecs-iam-role-overview.html)
- [ECS Application Load Balancer](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/alb.html)
- [ECS task definitions](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_definitions.html)
- [AWS Pricing Calculator](https://calculator.aws/)
- [EC2 deployment guide](deployment.md)
- [Operations runbook](aws-operations.md)
