# IncidentHub — Database Design

**Database:** PostgreSQL 16  
**ORM:** SQLAlchemy 2.x asynchronous ORM with asyncpg  
**Schema migrations:** Alembic

This is a logical schema based on the project's implemented entity design.
The current SQLAlchemy models and applied Alembic migrations are the source
of truth for physical table names, column definitions, indexes, constraints,
nullability, enum values and delete behavior. Inspect the actual schema using
the verification commands below before claiming an exact database inventory.

## 1. Design objectives

- Maintain authoritative user, incident, comment and attachment metadata.
- Enforce ownership and referential integrity.
- Preserve an auditable history of incident status transitions.
- Support stable, bounded pagination and efficient filtering.
- Recover lost passwords without storing raw reset tokens.
- Keep screenshot bytes in the configured object-storage backend, not in
  large PostgreSQL binary fields.
- Make schema changes reproducible through migrations.

## 2. Entity relationship diagram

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

An incident has a reporter and may be unassigned. Each comment, attachment and
history entry is associated with an incident. The actor relationships allow
authorization and traceability; confirm whether individual actor foreign keys
are nullable and how account deletion is implemented by inspecting migrations.

## 3. Entity dictionary

The fields below describe the logical information stored, not a guaranteed
verbatim column list or type declaration.

### User

| Information | Purpose |
| --- | --- |
| UUID identifier | Primary reference for user-associated records |
| Name | Display name |
| Email | Normalized login identity with uniqueness enforcement |
| Password hash | Argon2id-derived stored verifier; never raw password |
| Role | Administrator, Engineer or Reporter |
| Active / authentication state | Disable an account and invalidate credentials |
| Timestamps | Creation and update tracking |

Email uniqueness must be enforced in PostgreSQL, not only by a prior lookup:
two concurrent registration requests can otherwise race. Password hashes and
token-related internal state are not included in ordinary user responses.

### Incident

| Information | Purpose |
| --- | --- |
| UUID identifier | Incident primary key |
| Title | Concise incident summary |
| Description | Incident details |
| Severity | Priority level P1 through P4 |
| Status | Current lifecycle state |
| Reporter reference | Incident owner / creating user |
| Assignee reference | Optional assigned engineer |
| Creation/update timestamps | Sorting and audit metadata |
| Soft-deletion state | Exclude deleted incidents without destroying history |

Input validation requires a title of at least 5 characters and a description
of at least 10 characters in the observed implementation. Validate Pydantic
constraints against the actual schema. Do not assume every application
validation rule is duplicated as a database CHECK constraint.

### Comment

| Information | Purpose |
| --- | --- |
| UUID identifier | Comment primary key |
| Incident reference | Parent incident |
| Author reference | Authenticated user responsible for comment |
| Content | Comment text |
| Timestamps | Creation and edit tracking |

Comment operations require incident visibility and the relevant author or
administrative permissions. Exact edit and delete behavior is determined by
the service rules.

### Attachment

| Information | Purpose |
| --- | --- |
| UUID identifier | Attachment primary key |
| Incident reference | Parent incident |
| Uploader reference | User responsible for attachment |
| Object key | Identifier used by the configured storage backend |
| Filename / content type | Validated display and download metadata |
| Size | Stored attachment size |
| Creation timestamp | Audit and pagination |

Screenshot bytes are held in local/S3-compatible storage or private Amazon S3.
A database record alone does not guarantee the object exists. Object keys
should be generated server-side, not derived from a user-controlled path.

### StatusHistory

| Information | Purpose |
| --- | --- |
| UUID identifier | Audit record identity |
| Incident reference | Incident whose state changed |
| Previous status | Status before the transition |
| New status | Status after the transition |
| Actor reference | User responsible for the change |
| Timestamp | Time the operation was recorded |

The current incident status and history record should be persisted in the
same transaction. History represents business-level audit information;
HTTP logs are not a substitute for it.

### PasswordResetToken

| Information | Purpose |
| --- | --- |
| Identifier | Token record identity |
| User reference | User requesting recovery |
| Token digest | Derived/hash representation rather than raw token |
| Expiry | Time after which the token cannot be redeemed |
| Consumption / usage state | Prevent replay |
| Creation metadata | Traceability |

Reset operations should use transactional single-use enforcement and invalidate
relevant authentication state on password change. Raw reset tokens must not
be logged, stored in plaintext, or returned in public API responses.

## 4. Relationships and constraints

| Relationship | Cardinality | Design behavior |
| --- | --- | --- |
| User → reported incidents | One-to-many | Ownership links |
| User → assigned incidents | One-to-many; incident assignment optional | Engineer assignment |
| Incident → comments | One-to-many | Discussion |
| Incident → attachments | One-to-many | Object metadata |
| Incident → status history | One-to-many | Audit trail |
| User → password reset tokens | One-to-many | Recovery history |

The intended design includes UUID identifiers, foreign key relationships,
normalized email uniqueness, database constraints and timezone-aware timestamps.
Use UTC timestamps for storage and render the appropriate local timezone in
the UI.

Do not silently assume ON DELETE CASCADE everywhere. Deletion rules must
preserve integrity and intended audit retention; inspect exact FK actions
in the applied migration. Verify that any soft-deletion strategy is enforced
by all affected repository queries, including nested resources.

## 5. Logical incident lifecycle

```mermaid
stateDiagram-v2
    [*] --> OPEN
    OPEN --> ACKNOWLEDGED
    ACKNOWLEDGED --> IN_PROGRESS
    IN_PROGRESS --> RESOLVED
    RESOLVED --> CLOSED
```

This diagram is the normal lifecycle, not the full authorization state machine.
Administrative exceptions and exact transition restrictions belong to the
service implementation. The status history table records accepted changes.

## 6. Index strategy and query design

Frequently accessed data:

| Access pattern | Candidate index / strategy |
| --- | --- |
| Email login and duplicate registration | Unique normalized email |
| List incidents by status and creation time | Composite status, timestamp, identifier |
| List assigned incidents | Assignee plus stable sort fields |
| Reporter-owned incident list | Reporter plus stable sort fields |
| Filter by severity and status | Combined filter/sort index when supported by measured workload |
| Incident comment list | Incident ID plus chronological sort |
| Incident attachment list | Incident ID plus chronological sort |
| Incident history | Incident ID plus chronological sort |
| Password reset lookup | Unique or selective digest index and expiration handling |

These are access-pattern recommendations; exact implemented indexes are
the ones shown by pg_indexes and the migrations. Avoid indexing every column:
indexes consume storage and add write overhead. Check query plans with
EXPLAIN (ANALYZE, BUFFERS) on safe representative queries and disposable data.

For stable ordering use a deterministic timestamp plus unique ID tie-breaker.
Offset pagination is simple; cursor/keyset pagination can reduce deep-page
work when the filter and sort index align. Apply authorization predicates
before pagination to avoid revealing inaccessible items.

## 7. Transactions and concurrency

| Operation | Consistency requirement |
| --- | --- |
| Register user | Unique email enforced in the database despite concurrent requests |
| Assign engineer | Validate actor and target account; update assignment transactionally |
| Change status | Enforce state transition and write history atomically |
| Reset password | Lock or otherwise guarantee single-use token and update user state |
| Upload attachment | Validate, store object and commit metadata with compensation on failure |

An application operation may use row locking where competing writes affect
the same incident or token. Keep database transactions short; avoid holding
row locks while waiting on unnecessary network or email operations.

S3 is not part of the PostgreSQL transaction. A successful object write
followed by failed metadata persistence requires cleanup or reconciliation.
Recovering only the database is not enough to restore attachment bytes.

## 8. Migration workflow

Development in an activated Python virtual environment:

```bash
python -m alembic current
python -m alembic heads
python -m alembic revision --autogenerate -m "describe schema change"
```

Review the new migration before applying it. Inspect generated SQL when
supported by the migration configuration:

```bash
python -m alembic upgrade head --sql
python -m alembic upgrade head
python -m alembic check
```

The first command prints migration SQL without applying it. The upgrade
changes the configured database: verify environment and target first.
Do not generate empty or duplicate migrations for unchanged models.
Do not run downgrade or destructive migration tests against a live
database. Test migrations on a disposable database and back up production
before release.

In the production Compose stack, use the separate migration service and
verify successful completion before making the API available.

## 9. Verify the actual physical schema

### Local Docker PostgreSQL

From the local repository, assuming the development Compose service
is postgres and credentials match your configuration:

```powershell
docker compose exec postgres psql -U incident_user -d incident_db -c "\dt"
docker compose exec postgres psql -U incident_user -d incident_db -c "\di"
```

For EC2 production, use the Compose shortcut described in deployment.md:

```bash
dc exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt"'
dc exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\di"'
```

Open psql for read-only inspection:

```bash
dc exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

List exact columns:

```sql
SELECT
    table_name,
    ordinal_position,
    column_name,
    data_type,
    is_nullable
FROM information_schema.columns
WHERE table_schema = 'public'
ORDER BY table_name, ordinal_position;
```

List physical constraints:

```sql
SELECT
    c.conrelid::regclass AS table_name,
    c.conname AS constraint_name,
    pg_get_constraintdef(c.oid) AS definition
FROM pg_constraint c
JOIN pg_namespace n ON n.oid = c.connamespace
WHERE n.nspname = 'public'
ORDER BY table_name, constraint_name;
```

List actual indexes:

```sql
SELECT tablename, indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'public'
ORDER BY tablename, indexname;
```

Inspect the Alembic revision:

```sql
SELECT version_num FROM alembic_version;
```

Quit psql with \q.

### Export schema-only DDL (optional)

On EC2, from the deployment directory:

```bash
mkdir -p docs
dc exec -T postgres sh -c \
  'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --schema-only --no-owner --no-privileges' \
  > docs/schema.sql
```

Review before committing. Schema-only export excludes table data, but
definitions or comments may still contain sensitive information. Do not
commit raw data dumps, production records or credential-bearing SQL.

## 10. Database tests

- Dedicated test database, disconnected from production.
- Alembic migration and consistency checks.
- Registration uniqueness and password hash verification.
- Authenticated CRUD and cross-owner authorization denial.
- Assignment validation and status transition history.
- Comment operations and stable pagination.
- Attachment metadata consistency and mocked object storage failures.
- Password reset expiration, single-use and concurrent redemption.
- Rollback after failed database operations.

Example local PowerShell setup (assuming the dedicated test DB exists):

```powershell
$env:INCIDENT_DB_NAME = "incident_test_db"
$env:INCIDENT_RUN_DB_TESTS = "1"
$env:INCIDENT_ATTACHMENT_BACKEND = "local"
python -m alembic upgrade head
python -m alembic check
python -m pytest -v
```

## 11. Backup and recovery

Use custom-format pg_dump archives, secure access controls, off-host
backup storage and periodic restores into an isolated database.
See [AWS operations runbook](aws-operations.md) for backup and restore
commands. Include S3 object protection and recovery in any permanent
deployment's disaster recovery strategy. The playground is temporary and
must not be considered durable backup storage.

## 12. Physical schema verification record

| Item | Evidence |
| --- | --- |
| Model definitions | Inspect src/incident_platform/models/ |
| Current revision | Output of alembic current |
| Actual columns and types | information_schema.columns |
| Constraints and FK actions | pg_constraint |
| Index definitions | pg_indexes |
| Restore drill | Record successful restore to disposable DB |

Populate these from the actual deployed revision. The logical design
above deliberately avoids guessing exact physical field names and constraints.
