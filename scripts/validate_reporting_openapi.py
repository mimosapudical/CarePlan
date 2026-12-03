"""Independent OpenAPI validation, optionally against a live reporting endpoint."""
import argparse
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

import yaml
from jsonschema import Draft4Validator, FormatChecker
from openapi_spec_validator import validate

ROOT = Path(__file__).resolve().parents[1]


def validate_report(report, document):
    schema = document["components"]["schemas"]["OperationalReport"]
    Draft4Validator(schema, format_checker=FormatChecker()).validate(report)
    assert report["total_jobs"] == sum(report[k] for k in ("pending_jobs", "processing_jobs", "completed_jobs", "failed_jobs"))
    assert report["stale_jobs"] <= report["pending_jobs"] + report["processing_jobs"]
    assert report["jobs_with_manual_retries"] <= report["total_jobs"]
    assert report["manual_retry_requests_total"] >= report["jobs_with_manual_retries"]


def fetch(base, query, accept, key):
    req = Request(base.rstrip("/") + "/api/v1/reports/operations?" + urlencode(query),
                  headers={"Accept": accept, "X-Reporting-Key": key})
    try:
        with urlopen(req, timeout=20) as response:
            return response.status, response.headers.get_content_type(), response.read()
    except HTTPError as error:
        return error.code, error.headers.get_content_type(), error.read()


def check_live(base, key, document):
    query = {"from": "2026-12-01T00:00:00Z", "to": "2026-12-02T00:00:00Z"}
    code, media, raw = fetch(base, query, "application/json", key)
    assert (code, media) == (200, "application/json")
    report = json.loads(raw)
    validate_report(report, document)
    code, media, xml = fetch(base, query, "application/xml", key)
    assert (code, media) == (200, "application/xml")
    root = ET.fromstring(xml)
    assert root.tag == "operational_report"
    assert len(root) == len(report)
    parsed = {element.tag: element.text for element in root}
    for name, value in report.items():
        if name != "generated_at":  # Live requests capture different clocks. Fixed-clock xUnit compares this too.
            assert str(value) == parsed[name], name
    for query, accept, expected in [({}, "application/json", 400), (query, "text/csv", 406)]:
        code, media, raw = fetch(base, query, accept, key)
        assert (code, media) == (expected, "application/json")
        Draft4Validator(document["components"]["schemas"]["ReportError"]).validate(json.loads(raw))
    return report, xml.decode()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url")
    args = parser.parse_args()
    document = yaml.safe_load((ROOT / "docs/reporting-openapi.yaml").read_text(encoding="utf-8"))
    validate(document)
    if args.base_url:
        check_live(args.base_url, os.environ["REPORTING_API_KEY"], document)
    print("Reporting OpenAPI contract valid" + ("; live endpoint validated" if args.base_url else ""))


if __name__ == "__main__":
    main()
