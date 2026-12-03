# ADR 0002: Read-only operational reporting integration

Status: accepted for this development slice; deployment gates are recorded in the evidence report.

## Context

Django owns CarePlan creation, retries, state transitions and migrations. Spring already exposes detail, status and individual operational records. Enterprise consumers need bounded operational totals in both JSON and XML, without patient data or another domain backend.

## Decision

Add an optional ASP.NET Core 10 service with one GET report endpoint. EF Core maps only status, created_at, updated_at and manual_retry_count from the Django table as a keyless, untracked view mapping. It never runs migrations or creates schema. Django's existing migrations remain authoritative.

Compute every counter in one parameterized PostgreSQL aggregation over a creation-time cohort. One statement gives a consistent statement snapshot and avoids transferring individual records. The service captures one UTC clock for stale comparisons and generated_at. Existing pending/processing strict stale semantics are preserved. Unexpected status values produce a safe 500 instead of incomplete totals.

One typed DTO, with explicit JSON/XML names and UTC timestamp strings, is serialized by native MVC formatters. There is one metric implementation. Unsupported success representations return 406; errors use a fixed JSON contract.

Application safeguards alone cannot protect against compromised service code or accidental raw SQL. Use a separate nonprivileged login with column-level SELECT grants. Bootstrap inspects effective PUBLIC, membership and relation privileges and refuses excess access instead of revoking privileges from other applications. Deny domain writes at the database boundary. Read-only defaults and disabled SaveChanges provide additional safeguards.

## Consequences

The service adds a separately deployable integration and a small internal shared credential. It requires restricted-network deployment and TLS at the internal gateway. Aggregates for small cohorts remain sensitive. Reports describe current state and cumulative manual retries, not historical state, interval retry events, latency or failure rates. No production-readiness or healthcare-compliance claim follows from this integration.

The optional Compose override leaves the default startup graph intact. Django, Spring, workers, frontend and Kubernetes execution never depend on reporting. An independent CI workflow checks reporting while retaining every existing CI job and parity assertion.
