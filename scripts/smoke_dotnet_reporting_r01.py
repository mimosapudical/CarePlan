"""Disposable full-stack smoke; no LLM, existing projects, or real records are used.

Linux: python scripts/smoke_dotnet_reporting_r01.py
Windows/WSL Docker: python scripts/smoke_dotnet_reporting_r01.py --docker-wsl
"""
import argparse
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import uuid

from reporting_fixture import EXPECTED, SENTINEL
from validate_reporting_openapi import check_live
import yaml

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--docker-wsl", action="store_true")
    parser.add_argument("--evidence-dir", type=Path, default=ROOT / "evidence/dotnet_reporting_r02_20261204/full_stack")
    args = parser.parse_args()
    evidence = args.evidence_dir.resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    project = "careplan-reporting-smoke-" + uuid.uuid4().hex[:12]
    prefix = ["wsl", "--exec", "docker"] if args.docker_wsl else ["docker"]
    password, reader_password, key = (secrets.token_urlsafe(32) for _ in range(3))
    result = {"project": project, "checks": {}, "success": False, "phase": "prepare",
              "source_commit": os.environ.get("GITHUB_SHA"), "github_run_id": os.environ.get("GITHUB_RUN_ID")}
    def phase(name):
        result["phase"] = name
        print("Reporting smoke: " + name, flush=True)
    def docker_path(path):
        text = str(path.resolve()).replace("\\", "/")
        return "/mnt/" + text[0].lower() + text[2:] if args.docker_wsl else text
    def run(command, *, data=None):
        completed = subprocess.run(prefix + command, input=data, text=True, encoding="utf-8",
                                   errors="replace", capture_output=True, timeout=1800)
        if completed.returncode:
            diagnostic = completed.stdout + completed.stderr
            for secret in (password, reader_password, key):
                diagnostic = diagnostic.replace(secret, "[redacted]")
            (evidence / "docker_failure.log").write_text(diagnostic, encoding="utf-8")
            raise RuntimeError("Docker operation failed (exit %d)" % completed.returncode)
        return completed.stdout
    (ROOT / ".tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="careplan-reporting-", dir=ROOT / ".tmp") as temp:
        compose_path = Path(temp) / "compose.json"
        common = {"POSTGRES_DB": "careplan", "POSTGRES_USER": "postgres", "POSTGRES_PASSWORD": password,
                  "POSTGRES_HOST": "postgres", "POSTGRES_PORT": "5432", "REDIS_URL": "redis://redis:6379/0",
                  "CAREPLAN_REPORTING_DISPOSABLE": "1"}
        config = {"services": {
            "postgres": {"image": "postgres:16-alpine", "environment": {"POSTGRES_DB": "careplan", "POSTGRES_PASSWORD": password},
                         "healthcheck": {"test": ["CMD-SHELL", "pg_isready -h 127.0.0.1 -U postgres -d careplan"],
                                         "interval": "2s", "timeout": "3s", "retries": 60}},
            "redis": {"image": "redis:7-alpine"},
            "web": {"build": {"context": docker_path(ROOT)}, "environment": common,
                    "ports": ["127.0.0.1::8000"], "depends_on": {"postgres": {"condition": "service_healthy"}, "redis": {"condition": "service_started"}}},
            "spring": {"build": {"context": docker_path(ROOT / "spring-careplan-api")}, "environment": common,
                       "ports": ["127.0.0.1::8080"], "depends_on": {"postgres": {"condition": "service_healthy"}}, "restart": "on-failure"},
            "reporting": {"build": {"context": docker_path(ROOT / "dotnet-careplan-reporting")},
                          "environment": {"Reporting__ApiKey": key, "Reporting__ConnectionString":
                              "Host=postgres;Database=careplan;Username=careplan_reporting;Password=" + reader_password},
                          "ports": ["127.0.0.1::8080"]}}}
        compose_path.write_text(json.dumps(config), encoding="utf-8")
        base = ["compose", "-p", project, "-f", docker_path(compose_path)]
        def compose(*command, data=None):
            return run(base + list(command), data=data)
        def shell(code):
            return compose("exec", "-T", "web", "python", "manage.py", "shell", "-c", code).strip()
        def url(service, port):
            mapped = compose("port", service, str(port)).strip().splitlines()[0]
            return "http://127.0.0.1:" + mapped.rsplit(":", 1)[1]
        def get(address, headers=None):
            try:
                with urlopen(Request(address, headers=headers or {}), timeout=15) as response:
                    return response.status, response.read()
            except HTTPError as error:
                return error.code, error.read()
        def ready(address, headers=None):
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                try:
                    if get(address, headers)[0] == 200:
                        return
                except (URLError, TimeoutError, ConnectionError):
                    pass
                time.sleep(2)
            raise RuntimeError("Readiness deadline exceeded")
        try:
            for service in ("reporting", "spring", "web"):
                phase("build_" + service)
                for attempt in range(3):
                    try:
                        compose("build", service)
                        break
                    except RuntimeError:
                        diagnostic = (evidence / "docker_failure.log").read_text(encoding="utf-8")
                        if "429" not in diagnostic or attempt == 2:
                            raise
                        result.setdefault("build_rate_limit_retries", []).append({"service": service, "attempt": attempt + 1})
                        print("Build registry returned HTTP 429; bounded backoff before retry", flush=True)
                        time.sleep(20 * (attempt + 1))
            phase("start_original_services")
            compose("up", "-d", "postgres", "redis", "web", "spring")
            django, spring = url("web", 8000), url("spring", 8080)
            ready(django + "/api/ops/care-plans/")
            ready(spring + "/actuator/health")
            phase("migrate_provision_and_seed")
            compose("exec", "-T", "web", "python", "manage.py", "migrate", "--noinput")
            compose("exec", "-T", "postgres", "psql", "-U", "postgres", "-d", "careplan", data="SELECT 1;")
            bootstrap = (ROOT / "scripts/bootstrap_reporting_role.sql").read_text(encoding="utf-8")
            for _ in range(2):  # Idempotence is part of verification.
                compose("exec", "-T", "-e", "REPORTING_DB_PASSWORD=" + reader_password,
                        "postgres", "psql", "-U", "postgres", "-d", "careplan", data=bootstrap)
            compose("exec", "-T", "web", "python", "scripts/reporting_fixture.py")
            snapshot = "from careplans.models import CarePlan; import hashlib; print(hashlib.sha256(repr(list(CarePlan.objects.order_by('id').values())).encode()).hexdigest())"
            before = shell(snapshot).splitlines()[-1]
            phase("start_reporting_and_validate_contract")
            compose("up", "-d", "reporting")
            reporting = url("reporting", 8080)
            headers = {"X-Reporting-Key": key}
            ready(reporting + "/health/ready", headers)
            document = yaml.safe_load((ROOT / "docs/reporting-openapi.yaml").read_text(encoding="utf-8"))
            report, xml = check_live(reporting, key, document)
            # Live smoke uses the real captured clock. Exact 00:30 boundary oracle uses FixedClock in xUnit.
            cutoff = datetime.fromisoformat(report["generated_at"].replace("Z", "+00:00")) - timedelta(minutes=30)
            running_updates = ["2026-12-02T00:29:00+00:00", "2026-12-02T00:30:00+00:00", "2026-12-02T00:40:00+00:00"]
            expected = {**EXPECTED, "stale_jobs": sum(datetime.fromisoformat(t) < cutoff for t in running_updates)}
            for field, value in expected.items():
                assert report[field] == value, field
            assert SENTINEL not in json.dumps(report) + xml
            (evidence / "report_example.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            (evidence / "report_example.xml").write_text(xml, encoding="utf-8")
            result["checks"]["live_contract_json_xml_and_oracle"] = True
            # Independently attempt forbidden SQL under the reporting login with read-only default disabled.
            checks_code = '''
import psycopg, json
sqls = ["SELECT payload FROM careplans_careplan", "SELECT care_plan FROM careplans_careplan",
"SELECT error,history FROM careplans_careplan", "SELECT * FROM careplans_patient", "SELECT * FROM careplans_provider",
"SELECT * FROM careplans_order", "INSERT INTO careplans_careplan(status) VALUES ('pending')",
"UPDATE careplans_careplan SET status='failed'", "DELETE FROM careplans_careplan",
"ALTER TABLE careplans_careplan ADD COLUMN forbidden integer"]
with psycopg.connect(host='postgres',dbname='careplan',user='careplan_reporting',password=READER,autocommit=True) as c:
 c.execute('SELECT status,created_at,updated_at,manual_retry_count FROM careplans_careplan LIMIT 1')
 c.execute('SET default_transaction_read_only=off')
 for sql in sqls:
  with c.transaction():
   try:
    c.execute(sql)
   except psycopg.errors.InsufficientPrivilege:
    pass
   else:
    raise AssertionError('Excess privilege')
print(json.dumps({'approved_select': True, 'forbidden_operations_denied': len(sqls)}))
'''.replace("READER", repr(reader_password))
            privileges = json.loads(shell(checks_code).splitlines()[-1])
            (evidence / "privilege_checks.json").write_text(json.dumps(privileges, indent=2))
            result["checks"]["database_privileges"] = True
            def parity(label):
                target = "00000000-0000-0000-0000-000000000003"
                def load(address):
                    code, raw = get(address)
                    assert code == 200
                    return json.loads(raw)
                left = load(django + "/api/care-plans/" + target + "/")
                right = load(spring + "/api/v1/careplans/" + target)
                assert set(left) == set(right)
                def equal_timestamp(a, b):
                    return a is b if a is None or b is None else datetime.fromisoformat(a.replace("Z", "+00:00")) == datetime.fromisoformat(b.replace("Z", "+00:00"))
                for field in ("id", "status", "history", "payload", "care_plan", "error"):
                    assert left[field] == right[field], field
                for field in ("queued_at", "created_at", "updated_at"):
                    assert equal_timestamp(left[field], right[field]), field
                assert load(django + "/api/care-plans/" + target + "/status/") == load(spring + "/api/v1/careplans/" + target + "/status")
                left = next(r for r in load(django + "/api/ops/care-plans/?status=completed&stale_minutes=30")["results"] if r["id"] == target)
                right = next(r for r in load(spring + "/api/v1/ops/careplans?status=completed&stale_minutes=30")["results"] if r["id"] == target)
                assert set(left) == set(right)
                for field in ("id", "status", "error", "manual_retry_count", "stale"):
                    assert left[field] == right[field], field
                for field in ("queued_at", "created_at", "updated_at", "last_manual_retry_at"):
                    assert equal_timestamp(left[field], right[field]), field
                result.setdefault("original_api_checks", []).append({"phase": label,
                    "django_detail_status_ops": [200, 200, 200], "spring_detail_status_ops": [200, 200, 200],
                    "full_contract_parity": True})
            parity("reporting_running")
            after = shell(snapshot).splitlines()[-1]
            assert after == before
            result["row_snapshot"] = {"before_sha256": before, "after_sha256": after, "unchanged": True}
            result["checks"]["original_api_parity_and_unchanged_rows"] = True
            phase("reporting_stop_restart_isolation")
            compose("stop", "reporting")
            parity("reporting_stopped")
            compose("start", "reporting")
            reporting = url("reporting", 8080)
            ready(reporting + "/health/ready", headers)
            check_live(reporting, key, document)
            parity("reporting_restarted")
            result["checks"]["reporting_stop_restart_isolation"] = True
            # Disable only the reporting identity; keep the shared DB and both original APIs alive.
            phase("reporting_database_failure_isolation")
            compose("exec", "-T", "postgres", "psql", "-U", "postgres", "-d", "careplan",
                    data="ALTER ROLE careplan_reporting NOLOGIN; SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename='careplan_reporting';")
            ready(reporting + "/health/live")
            report_url = reporting + "/api/v1/reports/operations?from=2026-12-01T00:00:00Z&to=2026-12-02T00:00:00Z"
            code, raw = get(report_url, headers)
            assert code == 503 and json.loads(raw) == {"code": "database_unavailable", "status": 503}
            assert get(reporting + "/health/ready", headers)[0] == 503
            parity("reporting_database_unavailable")
            compose("exec", "-T", "postgres", "psql", "-U", "postgres", "-d", "careplan", data="ALTER ROLE careplan_reporting LOGIN;")
            ready(reporting + "/health/ready", headers)
            check_live(reporting, key, document)
            parity("reporting_database_recovered")
            result["checks"]["database_failure_isolation_and_recovery"] = True
            logs = compose("logs", "--no-color", "reporting")
            assert all(secret not in logs for secret in (SENTINEL, password, reader_password, key))
            (evidence / "reporting_logs.txt").write_text(logs, encoding="utf-8")
            result["checks"]["sanitized_logs"] = True
            result["success"] = True
            phase("passed")
        except BaseException as error:
            result["failure_type"] = type(error).__name__
            try:
                diagnostic = compose("logs", "--no-color", "--tail", "150", "web", "spring", "reporting")
                for secret in (password, reader_password, key, SENTINEL):
                    diagnostic = diagnostic.replace(secret, "[redacted]")
                (evidence / "service_failure.log").write_text(diagnostic, encoding="utf-8")
            except Exception:
                pass  # Preserve the original failure even if diagnostics are unavailable.
            raise
        finally:
            # The unique project has no external volumes. This never targets the user's default project.
            try:
                compose("down", "--volumes", "--remove-orphans")
                result["cleanup"] = True
            finally:
                (evidence / "smoke_results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    assert result["success"]
    print("Disposable reporting smoke passed; evidence: " + str(evidence))


if __name__ == "__main__":
    main()
