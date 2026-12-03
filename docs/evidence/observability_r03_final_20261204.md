# CarePlan observability r03 evidence

Branch: `codex/langfuse-observability-r02`.

The original dirty worktree was preserved before this branch was created; its
recoverable patch is outside the repository at `E:\CarePlan_r02_backup_20261204`.

## Local verification

- Langfuse Python SDK `5.2.0` was installed and instantiated with synthetic
  credentials and a closed local endpoint. Actual SDK root and generation child
  observations accepted usage details and an exporter failure did not terminate
  the process.
- The metadata wrapper has no prompt, output, payload, raw ID, credentials, or
  exception-text parameters. Correlation is a keyed HMAC of the internal ID.
- SQLite cannot model PostgreSQL `SELECT FOR UPDATE` concurrency. The existing
  concurrent retry test reaches a SQLite table-lock error; PostgreSQL CI is the
  required authority for this test.
- Compose now gates Django/Celery/Spring on PostgreSQL and Redis health checks.

Live Langfuse ingestion and Gemini invocation are externally blocked pending
authorized credentials. CI run results and final commit are recorded after push.
