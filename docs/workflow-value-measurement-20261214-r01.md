# AI workflow value measurement (2026-12-14, r01)

This optional module measures recorded effort alongside a human quality disposition. It does not establish causal business savings or clinical quality. It does not change the generation provider, workflow, retry policy, or existing job API responses.

## Pre-edit inspection and baseline

Base: `198c13e9e218d7cb607ca11ff57c499140054d0b`.

Inspected README, architecture, explicit OpenAPI, tradeoffs, models, generation, Celery retries, execution adapters, serializers, operations views/services, dashboard, Zod/BFF patterns, unit/integration/contract and Playwright suites. Existing fields: `created_at`, `updated_at`, `queued_at`, manual retry count/time, and status-only `history`. There was no per-attempt duration, human review/baseline/correction observation, disposition, or token/cost ledger. Queue/updated timestamps cannot measure active generation; manual review must not touch `CarePlan.updated_at` or change stale-job classification.

| Responsibility | Existing file and function |
| --- | --- |
| Job state and status history | `careplans/models.py::CarePlan`; `generation_service.py::_append_status`, `run_care_plan_generation_once` |
| Create/enqueue and manual retries | `careplans/services.py::create_care_plan`, `retry_failed_care_plan` (parent row lock) |
| Automatic retry and exhausted failure | `careplans/tasks.py::generate_care_plan_task` (Celery); runtime execution adapters retain their existing ownership |
| Detail/status/ops serialization | `careplans/serializers.py::record_to_dict`, `status_to_dict`, `ops_record_to_dict` |
| Operations rendering | `web/src/components/OpsDashboard.tsx::OpsDashboard` |
| Typed client and proxy | `web/src/lib/schemas.ts`, `careplan-api.ts`; `server/django-client.ts::djangoFetch`, `proxyJson` |

Before edits: `CAREPLAN_USE_SQLITE=1 pytest -q`: **74 passed**, coverage **97.47%**. `cd web && npm test`: **15 passed**. Initial Playwright startup failed because the environment prohibits network interface enumeration (`uv_interface_addresses`); the test server now explicitly uses its configured loopback hostname to avoid enumeration. SQLite is a smoke baseline, not evidence of PostgreSQL row-lock correctness.

## Storage and API

- `WorkflowMeasurement`: optional one-to-one record; nullable integer seconds for baseline/review/correction, explicit `comparable` and `synthetic` booleans, nullable final `disposition`. No free-text/patient fields.
- `GenerationTiming`: one row per actual generator invocation, started timestamp and monotonic elapsed seconds, including failed invocations. An interrupted invocation leaves elapsed time unknown.
- `GET /api/ops/measurements/`: one observation envelope per job, without payload or generated content.
- `PUT /api/ops/care-plans/{plan_id}/measurement/`: full replacement of the six human measurement fields. All keys required; null represents unobserved durations/disposition. Accepts integer seconds 0–2147483647 and strict booleans. Invalid/unknown keys: 400; unknown job: 404; unsupported method: 405.
- Final disposition requires completed generation. Baseline/partial observations may be recorded for pending, processing or failed jobs.
- Writes serialize through the existing parent job's row lock and update-or-create one measurement. Repeating PUT does not create another observation or denominator entry. Last committed replacement wins; this is not a revision/audit log.
- Final review is tied to the latest generation timing ID. A later generator invocation makes the old final disposition unknown in API/metrics until reviewed again; previous human durations remain available for editing. Existing generation behavior, including duplicate deliveries, remains unchanged.
- Existing Django detail/status/ops and Spring responses are unchanged. Browser URLs omit trailing slashes; BFF translates to Django's paths and validates both input and successful output with Zod.

## Exact metric definitions

Dashboard cohort: all jobs returned by the measurement endpoint, excluding any job whose current observation has `synthetic=true`. Jobs without observations remain in the denominator. Each mean reports its available count `n / jobs`; empty means/totals/rates are **Unknown**, not zero.

| Metric | Definition |
| --- | --- |
| Generation runtime / active latency | Timed around the generator try/except interval, including failure persistence. For each job, sum of finished `GenerationTiming.elapsed_seconds` across actual attempts. Unknown if no timing exists or any invocation was interrupted. Dashboard mean uses jobs with a known total. Includes failed attempts; excludes queue delays, retry backoff and human time. It is active generator latency, not submission-to-result wall latency. Concurrent attempts sum machine effort and may exceed wall elapsed time. |
| Human baseline | Manually observed conventional human workflow duration for comparable task scope and quality requirements; never inferred from generation runtime. Dashboard separately counts missing baselines. |
| Review time | Mean of non-null manually supplied human review seconds; zero is valid. |
| Correction time | Mean of non-null human correction seconds; zero is valid and is not filled automatically. Rejected/partial work contributes recorded labor to these means. |
| Acceptance rate | (`accepted` + `accepted_with_corrections`) / all current final reviews of completed jobs. Rejected outputs remain in the denominator. No final reviews means Unknown. This is conditional on reviewed outputs, not on all generated jobs. |
| Net recorded human time saved | baseline − review − correction, only for a completed job, current accepted disposition, `comparable=true`, and all three durations observed. Negative values are retained. Machine time is never subtracted from human labor. Rejected, incomplete, stale-review and non-comparable jobs yield null. |
| Total net recorded human time saved | Sum only over eligible non-synthetic jobs, alongside eligible count / cohort jobs. No eligible jobs means Unknown. This selected subset is not an estimate for the whole population. |
| Missing coverage | Count of jobs lacking a measurement record; count lacking a baseline; each duration/rate's available count and denominator; comparable accepted coverage. Synthetic excluded count is separate. |

## Explicitly synthetic end-to-end example

`tests/integration/test_workflow_measurements.py::test_synthetic_end_to_end` submits an empty synthetic request through Django, mocks only the generator output and clock (no provider call), runs the actual shared generation function, submits/repeats the measurement through HTTP, and reads/validates the list against OpenAPI. Synthetic input: baseline 600 s, review 120 s, correction 30 s, generator 2 s, disposition accepted with corrections, comparable true, synthetic true. The observation's arithmetic is 600 − 120 − 30 = **450 synthetic seconds**. The dashboard excludes it from non-synthetic savings. This is a test fixture, not a business result.

`web/tests/e2e/measurement.spec.ts` exercises browser form entry, synthetic labeling, repeat save and reload using explicitly mocked synthetic responses. Backend integration and browser fixture tests cover different boundaries; the browser fixture is not a live LLM test.

## Limitations

Manual measurements and comparability declarations may be biased; missingness and selective reviewing can bias every aggregate. There is no randomized/matched control, independent quality scoring, severity weighting, or confidence interval. Accepted disposition cannot establish clinical correctness. Rejected output may require replacement work, so no savings are reported for it. Recorded labor covers review and correction only: input preparation, context gathering, training and other overhead are not measured, so the difference is not comprehensive workflow/business ROI. No financial savings, token cost or cost-per-quality claim is made.

Historical jobs have unknown runtime rather than reconstructed timestamps. Process death yields unknown runtime. No percentile, pagination, time-window/cohort matching, reviewer audit trail or telemetry service is introduced; the small existing operations dashboard reads the current job collection. Synthetic rows are manually labeled and excluded as complete jobs; an unlabeled synthetic job cannot be recognized automatically. Existing operations access/deployment policy applies.

## Reproduction

Install `requirements.txt`, run PostgreSQL as in existing CI/Compose, and export the existing `POSTGRES_*` variables (test user must be allowed to create a test database):

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --noinput
python scripts/validate_openapi.py
pytest -q
pytest tests/integration/test_ops_careplans.py::test_concurrent_retry_cannot_enqueue_twice tests/integration/test_workflow_measurements.py::test_concurrent_measurement_replacement -q --no-cov
pytest tests/integration/test_workflow_measurements.py::test_synthetic_end_to_end -q --no-cov
cd web
npm ci
npm run lint
npm run typecheck
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```

For a SQLite-only smoke run use `CAREPLAN_USE_SQLITE=1 pytest -q`; new row-lock verification explicitly skips SQLite. PostgreSQL is required to verify concurrency. The Playwright test server explicitly binds its existing loopback base URL. In this execution environment, the system font alias selected WOFF2 files that Chromium could not load as system fonts (text had zero-height rectangles). Tests passed with an environment-only fontconfig selecting installed DejaVu TrueType fonts; no product font styles or visibility assertions were weakened. To reproduce that environment adjustment:

```bash
cat > /tmp/careplan-fonts.conf <<'XML'
<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig><dir>/usr/share/fonts/truetype/dejavu</dir><cachedir>/tmp/careplan-font-cache</cachedir><alias><family>system-ui</family><prefer><family>DejaVu Sans</family></prefer></alias><alias><family>sans-serif</family><prefer><family>DejaVu Sans</family></prefer></alias></fontconfig>
XML
cd web
FONTCONFIG_FILE=/tmp/careplan-fonts.conf npm run test:e2e
```

## Changed files

| Files | Change |
| --- | --- |
| `careplans/models.py`, `migrations/0004_generationtiming_workflowmeasurement.py` | Optional human observation and per-invocation timing tables; no existing job columns changed |
| `careplans/generation_service.py` | Monotonic timing around existing generator try/except; original state/retry paths retained |
| `careplans/measurements.py` | Validation, locked replacement, serialization, missing/eligibility arithmetic and review invalidation |
| `careplans/views.py`, `urls.py` | Two operations measurement routes |
| `web/src/lib/schemas.ts`, `careplan-api.ts`, `workflow-metrics.ts` | Strict schemas, typed operations and separate cohort metrics |
| `web/src/app/api/ops/measurements/route.ts`, `web/src/app/api/ops/care-plans/[id]/measurement/route.ts` | Existing BFF pattern for GET/PUT |
| `web/src/components/WorkflowMeasurement.tsx`, `OpsDashboard.tsx`, `web/src/app/globals.css` | Small section, optional form and scoped form styling |
| `tests/integration/test_workflow_measurements.py`, `tests/contract/test_openapi_contract.py` | Boundaries, synthetic example, OpenAPI response validation, row-lock and retry regression checks |
| `web/playwright.config.ts` | Explicit loopback hostname consistent with the existing test base URL |
| `web/tests/WorkflowMeasurement.test.tsx`, `MeasurementRoutes.test.ts`, `OpsDashboard.test.tsx`, `e2e/measurement.spec.ts` | Metrics, form, BFF validation/error forwarding, browser synthetic workflow and existing dashboard isolation |
| `docs/openapi.yaml`, README, architecture, tradeoffs, this document | Contract and definitions/reproduction/limitations |

Verification results and completion checklist are recorded below after final checks.

## Final verification

- Django/PostgreSQL: **99 passed**, **97.86%** coverage. Both existing concurrent retry and new concurrent measurement replacement ran against PostgreSQL, with no SQLite skip.
- Django system check, migration drift check, actual migrations through 0004, explicit OpenAPI validator, and live measurement response schema validation: passed.
- Frontend: **30 passed**; TypeScript, ESLint and production Next.js build: passed.
- Chromium: **3 passed** using the normal Playwright configuration plus the environment-only fontconfig above: existing generation, existing retry, new synthetic measurement workflow.
- Go operator: `go test ./...` and `go vet ./...`: passed using Go 1.22.12. No operator files changed.
- Additional Spring suite was attempted with Maven 3.9.11. Dependency downloads required the environment proxy/CA; compilation then stopped at `release version 21 not supported`. The installed Java 21 runtime has no JDK compiler, and this environment also has no Docker for the existing Testcontainers integration suite. Spring/Compose verification is **not claimed**; no Spring, infrastructure or CI files were changed.

Additional existing CI commands, with a full Go compiler, JDK 21, Maven and Docker installed:

```bash
(cd operator && go test ./... && go vet ./...)
(cd spring-careplan-api && mvn -B test)
```

Completion check:

- [x] Inspect existing workflow, time fields, retries, typed API, operations UI and tests before editing; record baseline.
- [x] Use optional job-linked measurement records and actual-attempt timing without replacing generation or retry ownership.
- [x] Separate machine runtime from human baseline/review/correction labor; preserve missing versus zero values and negative net differences.
- [x] Gate net differences on complete, comparable, current accepted reviews; keep rejection and missing coverage visible.
- [x] Add a section to the existing dashboard, typed client, Zod BFF validation and explicit OpenAPI contract.
- [x] Test absent baselines, zero durations, repeated replacement, failed generation, rejection, duplicate retries, later regeneration and PostgreSQL concurrency.
- [x] Run Django, frontend, OpenAPI, concurrency and relevant Chromium tests; state supplementary environment limits accurately.
- [x] Label synthetic tests and exclude synthetic observations from non-synthetic dashboard aggregates; make no business savings claim.
- [x] Document definitions, denominators, limitations, changed files and reproduction commands; keep changes scoped to this module.
