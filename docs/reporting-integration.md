# Operational reporting integration

The intended consumer is an internal enterprise application that needs operational totals in JSON or XML. Django remains the only owner of business writes and migrations; Spring retains individual read APIs. Reporting exposes only `GET /api/v1/reports/operations` and liveness/readiness. There is no individual-record, write, dashboard or LLM endpoint.

## Contract and metric meanings

See [reporting-openapi.yaml](reporting-openapi.yaml). Require `from` and `to` with an explicit `Z` or numeric timezone offset; the RFC3339 unknown offset `-00:00` is rejected. Use ISO-8601 calendar timestamps with seconds and at most six fractional digits. Encode `+` offsets as `%2B` in URLs. UTC normalization precedes validation. Creation-time membership is `from <= created_at < to`, with a maximum 31-day window. `stale_minutes` defaults to 30 and accepts integers 1–1440. Duplicate and unknown query keys are rejected. Empty valid cohorts return 200 and zero counters.

Counters are 64-bit. This is a creation-time cohort with **current state at query time**, not historical state at `to`. Completed and failed counts describe current statuses; their ratio to total is not a historical failure rate. Stale means pending/processing with `updated_at < generated_at - stale_minutes`; equality is not stale. One captured UTC clock supplies both cutoff and generated_at. The sum of the four current status counts equals total; unknown stored statuses fail closed.

`jobs_with_manual_retries` counts cohort jobs whose stored counter is positive. `manual_retry_requests_total` sums cumulative counters, including attempted resubmissions whose queue submission failed. These are not necessarily retry events in the requested interval. Automatic retries, historical completion duration, latency, SLA, tokens and costs are not reported.

Default output is JSON (`application/json`). `Accept: application/xml` selects XML (`application/xml`), rooted at `operational_report`, with no default namespace. XML serializer declarations of `xsi`/`xsd` do not change that namespace. Every snake_case field name matches JSON; UTC timestamps are ISO-8601 strings with six fractional digits and a `Z` suffix. There are no XML request bodies. Responses use `Cache-Control: no-store`.

Errors always use `application/json` and `{ "code": "invalid_parameters", "status": 400 }` shape, regardless of Accept. Statuses: 400 invalid parameters; 401 missing/incorrect credential; 405 unsupported method; 406 unsupported representation; 503 database connection/provider failure; 500 unexpected error or invalid stored state. No raw exception, SQL or secret is returned. Liveness is unauthenticated `/health/live`; `/health/ready` requires the key and queries approved columns on the migrated table.

## Prerequisites and safe provisioning

Use pinned SDK 10.0.404, runtime/EF Core 10.0.15 and Npgsql EF provider 10.0.4. Dependency lock files are committed. Build with `dotnet restore --locked-mode`, `dotnet build --no-restore -c Release`, `dotnet test --no-build -c Release` from `dotnet-careplan-reporting`. The complete test suite requires a disposable PostgreSQL database with the existing Django migrations and synthetic fixture; unit-only invocation is `dotnet test --filter 'Category!=PostgreSQL'`.

Provision **after** existing Django migrations, as an explicitly authorized database administrator operation:

```sh
python manage.py migrate --noinput
# Set REPORTING_DB_PASSWORD using your secret manager or a secure shell prompt.
# Set standard PGHOST/PGPORT/PGDATABASE/PGUSER/PGPASSWORD for the authorized administrator.
psql -v ON_ERROR_STOP=1 -f scripts/bootstrap_reporting_role.sql
```

The bootstrap is transactional and idempotent. It creates only `careplan_reporting`, grants CONNECT, public-schema USAGE and SELECT on four columns, sets read-only/statement-timeout defaults, and audits effective privileges. It does not revoke PUBLIC or application privileges. Existing privileged memberships, ownership, schema/database CREATE, unrelated relation access, excess CarePlan column access and callable user-defined security-definer functions cause refusal. PostgreSQL PUBLIC normally allows temporary objects and built-in catalog functions; this does not grant access to application records. DB administrators must review extensions, callable routines and future grants when applying the script to an existing persistent database. Repeat the effective privilege audit after schema/permission changes. Do not apply disposable test setup to production.

For persistent databases, use a maintenance-approved administrator session, run the bootstrap after migrations, investigate any refusal, and have the database owner resolve the existing grants through a separate approved change. Do not globally revoke PUBLIC privileges as a reporting setup shortcut. Rotate only the reporting password; update its secret and restart reporting. No first-volume initialization hook is used.

Configure only the new service:

```sh
export Reporting__ConnectionString='Host=postgres;Database=careplan;Username=careplan_reporting;Password=<injected-secret>'
export Reporting__ApiKey='<at-least-32-characters-from-secret-manager>'
dotnet run --project src/CarePlan.Reporting.Api
```

Missing secrets stop startup; the username is fixed to the restricted login. No Django-owner fallback exists. Connections time out after 5 seconds, commands after 10 seconds, with at most 10 pooled connections and no application retry loop. Cancellation is propagated. Reports are not cached.

The key grants access to aggregate data across all CarePlan records, so distribute it only to authorized internal consumers. Deploy on a private network behind TLS; never expose it as a public unauthenticated service. No CORS policy is enabled. Aggregate small-cohort activity is sensitive. This is a development integration, not a compliance certification.

## Optional Compose service

Original Compose commands remain unchanged. To enable reporting, first migrate and provision the login, then supply `REPORTING_CONNECTION_STRING` and `REPORTING_API_KEY` through environment/secret injection:

```sh
docker compose -f docker-compose.yml -f docker-compose.reporting.yml --profile reporting up -d dotnet-careplan-reporting
```

The override is explicit to avoid changing the default graph. Port 8081 binds only to loopback. The image runs as the built-in non-root .NET user. Readiness requires the schema and grants, not merely a listening database. Retry startup after provisioning if the service was started too early. None of the original services depends on reporting. Disable with the corresponding `stop dotnet-careplan-reporting`, or omit the override/profile on future startup.

```sh
curl --get 'http://127.0.0.1:8081/api/v1/reports/operations' \
  -H 'X-Reporting-Key: <internal-key>' -H 'Accept: application/json' \
  --data-urlencode 'from=2026-12-01T00:00:00Z' --data-urlencode 'to=2026-12-02T00:00:00Z'
curl --get 'http://127.0.0.1:8081/api/v1/reports/operations' \
  -H 'X-Reporting-Key: <internal-key>' -H 'Accept: application/xml' \
  --data-urlencode 'from=2026-12-01T00:00:00Z' --data-urlencode 'to=2026-12-02T00:00:00Z'
```

## Verification and troubleshooting

Run `python scripts/validate_openapi.py` and `python scripts/validate_reporting_openapi.py`; the original validator is unchanged. Add `--base-url http://127.0.0.1:8081` with `REPORTING_API_KEY` in the environment to compare a running service against the independent schema and parsed XML representation.

For integration tests, set `REPORTING_TEST_CONNECTION` to the restricted login and `REPORTING_TEST_ADMIN_CONNECTION` to an explicitly disposable administrator connection. Apply Django migrations, set `CAREPLAN_REPORTING_DISPOSABLE=1`, then run `python scripts/reporting_fixture.py`. The fixture uses seven reserved synthetic UUIDs; never seed an existing application database. Optional `REPORTING_EVIDENCE_DIR` captures command text without parameter values. The fixed-clock test oracle expects 5 total, 2 pending, 1 processing, 1 completed, 1 failed, 1 stale, 2 jobs retried and 3 retry requests. It tests the exact lower/upper interval and strict stale boundaries.

Run `python scripts/smoke_dotnet_reporting_r01.py` (add `--docker-wsl` for Windows using WSL Docker). It builds services in a unique disposable Compose project with random credentials and loopback ephemeral ports, migrates Django, provisions twice, seeds synthetic records, checks live JSON/XML and independent schema, original detail/status/ops parity, database ACLs, unchanged rows, reporting stop/restart, restricted-login outage and recovery. It always tears down only that project. Live smoke uses generated_at to independently calculate stale counts because the real clock advances; exact frozen-clock parity is covered by xUnit. No workers or LLM requests are started.

401: check the internal key. 400: check explicit timezone, URL-encoded offset, ordering, window and stale bounds. 406: request JSON or XML. 503/readiness failure: check the reporting password, network, existing Django migration history and column grants. 500 with valid parameters: an administrator should inspect stored statuses; client errors intentionally omit database details. Reporting logs contain status codes only for failures; EF exception logging and sensitive data logging are disabled.

The independent `Operational reporting verification` workflow supports manual dispatch and the named feature-branch push, without changing existing CI jobs. It runs real PostgreSQL tests and the full smoke, uploads sanitized evidence, and retains the smoke cleanup on failure. Actual run status and verification limitations belong in the evidence report.

The r02 acceptance round stores new evidence under `evidence/dotnet_reporting_r02_20261204`, preserving r01. The original regression workflow also targets this one feature branch. Its Spring test JVM requests Docker API 1.44 because the hosted daemon rejects the legacy client's default API 1.32; Ryuk is disabled to prevent a Docker-socket mount into another container. All existing Maven tests and Django/Spring parity assertions remain unchanged. Disposable smoke startup waits for PostgreSQL health; after reporting restart it rediscovers the ephemeral port and validates the report again. The r02 final acceptance manifest contains the exact tested commit and remote run URLs.

## Version references

- [.NET support policy](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core)
- [ASP.NET Core formatting](https://learn.microsoft.com/en-us/aspnet/core/web-api/advanced/formatting?view=aspnetcore-10.0)
- [Npgsql EF Core provider](https://www.npgsql.org/efcore/)
- [Npgsql 10 release notes](https://www.npgsql.org/efcore/release-notes/10.0.html)
- [Npgsql UTC timestamp handling](https://www.npgsql.org/doc/types/datetime)
