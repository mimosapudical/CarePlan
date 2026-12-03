# CarePlan LLM observability

CarePlan has opt-in, metadata-only Langfuse tracing around its shared generation
service and the single Vertex AI Gemini call. The browser receives no Langfuse
credentials and the existing operations dashboard remains the authority for job
status and manual retry.

```mermaid
flowchart LR
  A[Celery / CLI / Redis worker] --> B[run_care_plan_generation_once]
  B -->|safe metadata only| C[careplan.generate.attempt]
  C --> D[careplan.gemini.generate]
  D --> E[Vertex AI Gemini]
  C -. best effort async export .-> F[Langfuse]
```

## Setup and compatibility

Install `langfuse>=5.0,<6.0`. This is the current Python SDK major and requires
Langfuse server v4.59.0 or later; use Langfuse Cloud v4 or a compatible
self-hosted server. Configuration is server-side only:

```env
CAREPLAN_OBSERVABILITY_ENABLED=true
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
LANGFUSE_TRACING_ENVIRONMENT=production
CAREPLAN_TELEMETRY_CORRELATION_KEY=a-separate-high-entropy-secret
```

`docker-compose.yml` already provides `.env` to the web and worker services,
so no compose change is needed. The client initializes lazily per process,
after a Celery fork. It uses a two-second exporter/API timeout by default and
exports only `careplan.*` spans. CLI execution calls a bounded best-effort flush
before exit; a failure is swallowed. Set `CAREPLAN_OBSERVABILITY_ENABLED=false`
(the default) to disable all tracing.

## Privacy boundary

The integration never passes payloads, prompts, responses, exception text,
stack traces, identifiers, names, diagnoses, medications, or provider data to
the SDK. Only an allowlisted outcome, backend, retry context, timings, model
configuration, provider usage counts, and an HMAC correlation value are sent.
The correlation key is required; without it no logical-workflow correlation is
exported. Do not use automatic decorators/integrations here, because prompt and
response capture would violate this boundary.

This is not a HIPAA-compliance claim. Operators must choose an approved Langfuse
deployment, retention policy, access controls, and verified pricing configuration.

## Trace and retry semantics

Every invocation of `run_care_plan_generation_once` creates one root
`careplan.generate.attempt`; its child `careplan.gemini.generate` is emitted
only if the provider call is reached. Celery supplies `self.request.retries`.
CLI and Redis executions report their backend but do not fabricate retry data.
The current database schema has no `manual_retry_count`, so that value is
unknown until a future schema migration adds it; status history is deliberately
not used as a proxy.

For a retrying Celery workflow, inspect the common HMAC `workflow_correlation`,
then count attempt roots: provider-call failure rate is failed generation
children / all generation children; attempt failure rate is failed roots / all
roots; terminal workflow failure rate requires job-status data from the existing
Ops dashboard, not a count of attempt roots.

## Tokens, cost, and dashboards

Usage is taken immediately from `response.usage_metadata`: prompt, candidate,
cached-content, thoughts, and provider total are kept as separate categories.
The total is informational and is never added to category sums. Missing usage
stays absent. Cost is an estimate, not a Google invoice. It is emitted only
when operators configure verified per-million-token Vertex prices using the
`CAREPLAN_GEMINI_*_USD_PER_MILLION` variables; record the source, date, region,
and model tier with the deployment configuration. Otherwise configure a matching
Langfuse model definition and allow Langfuse to infer cost—do not enable both
strategies for the same model.

In Langfuse, filter observations by `careplan.generate.attempt` and
`careplan.gemini.generate`, group by `metadata.backend`, `metadata.outcome`,
and model, and use generation latency/usage/cost fields for P50/P95, tokens,
and estimated cost. Failures after a successful provider response have
`outcome=malformed_response` and `failure_category=json_parse_failure`.

## Offline smoke test

Run `pytest -q --no-cov tests/unit/test_observability.py`. It exercises disabled
mode, missing credentials, usage categories, fixed-price calculation,
parent/child lifecycle, sentinel exclusion, and SDK/flush failure isolation.
Use only synthetic records for any credentialed ingestion test, then verify the
trace in the Langfuse UI/API within a bounded polling deadline. This repository
does not contain credentials, so live ingestion and live Gemini usage are not
claimed as verified.
