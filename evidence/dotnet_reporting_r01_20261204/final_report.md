# CarePlan operational reporting r01 engineering report

## Decision and achieved level

**NO_GO for system acceptance or deployment. INTEGRATION_VERIFIED.** The new service builds and its unit, HTTP, real PostgreSQL, column-privilege and independent live contract checks pass. Existing Django, frontend and Go checks pass. Spring Maven regression and full-stack Compose smoke do not pass in this local environment. Remote CI has not run. No production-readiness, compliance or performance claim is made.

## Repository safety and commits

- Initial root checkout: local `dev` at `685d2b84685756ff8cfbcde3802de1e890dd5489`, with staged changes absent and substantial unstaged/untracked security r02 and Langfuse work. Those files were not edited, staged, stashed or reset.
- Fetched origin with authorization. Remote `dev` is `198c13e9e218d7cb607ca11ff57c499140054d0b`. Security branch `security/careplan-api-r01-20261203` is `0a57bec8808c8e7b764a2d77b3fd92486237f693` and descends from that dev commit, adding three security commits (debug minimization/regression and browser-runner pin).
- Selected exact base: **`0a57bec8808c8e7b764a2d77b3fd92486237f693`**, preserving the remote hardening without merging unrelated in-progress local branches.
- Isolated branch: `codex/careplan-dotnet-reporting-r01-20261204`, in `E:/CarePlan/.worktrees/reporting`. No merge to dev and no publication occurred.
- No applicable AGENTS.md existed in the selected base or ancestor workspace locations. Next.js generated web/AGENTS.md and CLAUDE.md during browser checks; those instructions were read and the task-generated files removed. No frontend source was changed.
- Exact final tested commit and source-tree digest are written after commit to **final_commit.json** in this directory. That generated provenance file is intentionally ignored so it can name its own final commit without a self-referential Git commit.

## Changes and exact entry points

The post-commit `changed_files.txt` inventory enumerates every added/modified file.

| Area | Files / modified functions |
| --- | --- |
| API setup | `dotnet-careplan-reporting/src/CarePlan.Reporting.Api/Program.cs`: top-level registration, authentication/error middleware, liveness/readiness, `Error`, `IsDatabaseUnavailable` |
| Request boundary | `Contracts/ReportRequest.cs`: `TryParse`, `ParseTimestamp`; `Controllers/ReportsController.cs`: `GetOperations` |
| Report representation | `Contracts/OperationalReport.cs`: explicit shared JSON/XML fields and `Utc`; `Contracts/ReportError.cs`: fixed JSON error shape |
| Database mapping | `Data/CarePlanOperationalRow.cs`; `Data/ReportingDbContext.cs`: `OnModelCreating`, every `SaveChanges`/`SaveChangesAsync` overload |
| Metrics | `Services/OperationalReportService.cs`: `Aggregate`, `GetReportAsync` |
| Build/tests | solution, SDK pin, project/lock files, shared build properties, five test source files plus TestHost, multi-stage Dockerfile and service dockerignore |
| Least privilege | `scripts/bootstrap_reporting_role.sql`: transactional role provisioning and effective privilege audit |
| Independent verification | `scripts/reporting_fixture.py`: `seed`; `validate_reporting_openapi.py`: `validate_report`, `fetch`, `check_live`, `main`; `smoke_dotnet_reporting_r01.py`: `main` and scoped subprocess/HTTP/parity helpers |
| Integration/documentation | optional `docker-compose.reporting.yml`; independent `.github/workflows/reporting.yml`; new reporting OpenAPI, integration guide, ADR 0002; narrow addition to architecture.md; artifact exclusions in .gitignore and root .dockerignore |

No existing domain function, migration, Django/Spring controller, generation behavior, Langfuse dependency/instrumentation, existing OpenAPI validator, original Compose service or existing CI assertion was changed.

## Architecture and overlap analysis

Before: Django owns business writes, migrations and execution; Spring serves individual detail, status and operational records; Next.js consumes existing APIs.

After: an optional internal ASP.NET Core service adds only `GET /api/v1/reports/operations`. It aggregates the shared PostgreSQL table using a dedicated login with SELECT on four operational columns. Native MVC returns the same DTO as JSON or XML. No service depends on reporting startup/readiness. Django still owns all writes and migrations; Spring endpoints remain intact. No CRUD/status port, dashboard, warehouse or LLM path was added.

The report is a bounded creation-time cohort with current state at query time. It preserves strict `updated_at < cutoff` stale semantics. Lifetime manual retry counters include attempted queue submissions; they are not interval retry events. Unknown statuses cause a safe 500. One captured UTC clock drives stale cutoff and generated_at. Timestamps require explicit timezone; `-00:00`, missing timezone, trailing text/newlines, malformed dates, reversed/equal endpoints and windows over 31 days are rejected. Counters are 64-bit.

## Baseline checks

`baseline.json` and `baseline_00.log`–`baseline_15.log` preserve the first local attempts and exit codes. The initial restricted-environment SQLite run passed 76 tests and failed one existing concurrent retry test with SQLite table locking. It met 97.47% coverage. That failure was not weakened or patched. Repeating the existing suite on disposable PostgreSQL passed all 77 tests with the same coverage.

Initial frontend dependency installation could not complete under network/cache restrictions; its dependent baseline commands failed. The unchanged frontend subsequently installed successfully using workspace cache/temp storage. Initial Go/Maven commands were not on PATH. Go was found in the workspace; Java 21/Maven were tried in a disposable container. See verification_context.json for supported reruns and classification.

## Final regression checks

All following final commands returned **0**; per-command logs, durations and exit codes are in `test_results.json` and `final_00.log`–`final_17.log`:

| Suite | Commands and actual results |
| --- | --- |
| Django | `python manage.py check`; `python manage.py makemigrations --check`; `python manage.py migrate --noinput`; `python -m pytest -q`: **77 passed**, **97.47%** coverage, real disposable PostgreSQL |
| Contracts | `python scripts/validate_openapi.py`; `python scripts/validate_reporting_openapi.py`: both valid; original validation unchanged |
| Frontend | `npm ci --cache E:/CarePlan/.tools/npm-cache`; lint; typecheck; `npm test`: **15 passed**; production build; Playwright Chromium install; `npm run test:e2e`: **2 passed** |
| Go | workspace `go.exe test ./...` and `go.exe vet ./...`: pass; controller package tests pass, other packages report no test files |
| Reporting | `dotnet --info`; `dotnet restore --locked-mode`; `dotnet build --no-restore -c Release -m:1`: zero warnings/errors; `dotnet test --no-build -c Release`: **50 passed**, zero failed/skipped (**35 non-PostgreSQL, 15 PostgreSQL cases**) |

Spring: `mvn -B test` and `mvn -B package` each failed in the Java 21 container. Ten tests errored: Mockito could not attach its inline agent, and Testcontainers could not discover an accessible Docker environment. No assertion or application source was changed. `spring_baseline-test.log` and `spring_baseline-package.log` preserve diagnostics (trailing whitespace normalized). Automatic approval review rejected the proposed host Docker socket mount plus host networking because it grants broad daemon/network access. That rejected method was not used.

## PostgreSQL, SQL and privilege checks

PostgreSQL 16 was migrated exclusively using the three existing Django migrations. Real schema assertions confirmed status `character varying`, timestamps `timestamp with time zone`, and retry counter `integer`. No EF migrations, EnsureCreated, Migrate, new table or index was introduced.

The keyless mapping has only the four approved fields and no UUID. Queries are untracked. `aggregate_query.sql` is actual intercepted command text: one parameterized SQL statement contains the half-open timestamp predicates and PostgreSQL aggregate expressions; no sensitive columns or unaggregated cohort materialization occur. Parameter values are omitted.

`indexes.json` confirms only the existing UUID primary-key index; it does not support the creation-time interval directly. `explain.json` records an actual plan on the seven-row synthetic fixture. This small plan does not establish production performance or justify automatic index changes.

Bootstrap completed twice with exit 0. It refused to assume Django-owner credentials, granted only approved columns, and audited PUBLIC/membership/direct grants without revoking existing application permissions. `privilege_checks.json` records all **11** forbidden read/write/ALTER attempts returning PostgreSQL **42501**, with the read-only transaction default deliberately disabled to prove ACL enforcement. Allowed SELECT and the read-only default are separately asserted. Provider, patient and order access is denied. SaveChanges overloads are blocked. Missing credentials and owner-account fallback fail startup.

## JSON/XML and independent contract evidence

`report_example.json` and `report_example.xml` were produced by real PostgreSQL-backed HTTP requests under a frozen test clock. Both parse to the same 13 fields, including generated_at, and the exact hand-verified fixture counts: total 5, pending 2, processing/completed/failed each 1, stale 1, jobs retried 2, retry requests 3. The record exactly at from is included; exactly at to is excluded; processing exactly at stale cutoff is not stale. A separate case moves processing below the cutoff and checks stale 2.

`live_contract.json` and `live_report_example.*` record an independent validator against the running Release application with the restricted PostgreSQL login. It validates the OpenAPI response schema, parsed XML field parity (excluding the independently captured live clocks), invalid parameter 400 and unsupported Accept 406. Exact generated_at parity is proven by the frozen-clock suite. The live report's stale count follows its real generated_at, not the frozen fixture clock.

Synthetic sensitive sentinels are absent from JSON, XML and captured reporting logs. Real report requests leave a whole-table snapshot hash unchanged. Temporary database connection failures return structured 503 and preserve liveness; invalid stored statuses return structured 500. `outage_logs.txt` contains only sanitized status messages. `reporting.trx` preserves the 50-test result.

## Full-stack smoke check

**Not verified.** The maintained smoke script and independent CI job are implemented, but local Compose never reached service startup. The pinned .NET image could execute `dotnet --info` directly, while local BuildKit failed at restore with SDK runtimeconfig mmap error 22 / exit 147. WSL Docker also crashed with SIGBUS while the system drive was low on space. `docker_failure.log` and `smoke_results.json` preserve the failed attempt and successful scoped cleanup.

Consequently, no live Django/Spring parity, reporting stop/restart recovery, shared-stack outage isolation or reporting container result is claimed. The script includes those checks for a working Docker environment, using unique projects, random disposable credentials, synthetic ORM fixtures and cleanup restricted to its own project. It never starts workers or makes LLM calls.

## Actual CI check

**Not run; branch not pushed.** No CI URL is claimed. The independent reporting workflow is dispatchable and targets the feature branch on push; existing CI remains unchanged. Publication authorization and an actual successful run are required before CI_VERIFIED.

## Mandatory checklist audit

| Required item | Verified state |
| --- | --- |
| Repository instructions | Done; no initial AGENTS found, generated Next instructions read |
| Working tree/staged/local/remote branches | Done; isolated worktree, root work preserved |
| Local Langfuse detection | Done; implementation and dependencies untouched |
| dev/security ancestry | Done; selected exact security tip above |
| Preserve local/security work | Done through isolation and security-based branch |
| Baseline SHA and test results | Recorded, including failed attempts and supported PostgreSQL rerun |
| Existing API overlap audit | Done; aggregate-only endpoint |
| Supported versions verified/pinned | SDK 10.0.404, runtime/EF 10.0.15, Npgsql provider 10.0.4, xUnit 2.9.3, MVC testing 10.0.15; lock files committed |
| Contract and metric semantics | Implemented and documented; independent document/live checks pass |
| ASP.NET Core endpoint | Implemented; HTTP tests pass |
| Database-side EF aggregation | Actual SQL and PostgreSQL tests pass |
| Database least privilege | Actual role/ACL tests pass; bootstrap idempotent |
| JSON/XML negotiation | Native formatters; fixed-clock semantic parity passes |
| Unit/integration tests | 50 pass, including 15 real PostgreSQL cases |
| Independent contract validation | Original/new documents and live new endpoint pass |
| Optional Compose integration | Implemented override/profile; container smoke blocked |
| Independent CI coverage | Workflow implemented; actual execution pending |
| All existing regression suites | Django/frontend/Go pass; Spring attempted and environment-blocked |
| Real PostgreSQL integration | Pass with restricted role and Django-created schema |
| Full-stack smoke | Attempted, blocked before service start; cleanup confirmed |
| Original Django/Spring behavior | Sources/CI assertions unchanged; Django tests pass; live Spring/parity unresolved |
| Security/failure isolation | ACL, privacy, safe HTTP failures and liveness pass; multi-service isolation unresolved |
| Architecture/end-user docs | Complete for implemented behavior; limitations explicit |
| Reproducible evidence | Actual sanitized results, SQL, plan, examples and diagnostics present |
| Recheck checklist/repair failures | Source/test issues repaired; external blockers retained explicitly |
| Complete diff review | Domain/generation/Langfuse/legacy contract/CI unchanged; no credentials staged; diff check passes |

## Remaining gates and resume statements

Run Spring's unchanged suites in a supported Java/Docker environment, run the disposable full-stack smoke successfully, then publish the isolated branch with authorization and inspect actual final-commit CI. Do not deploy or mark SYSTEM_VERIFIED/CI_VERIFIED on current evidence.

Supported resume statements:

- Built an internal operational reporting integration over a Django-owned PostgreSQL schema, using database-side EF Core aggregation, bounded cohort semantics and one JSON/XML contract without duplicating existing record APIs.
- Verified the integration with 50 automated tests, including real restricted-role PostgreSQL permission checks and fixed-clock reporting boundaries, while preserving passing Django, frontend and Go regressions and recording unresolved system-level gates.
