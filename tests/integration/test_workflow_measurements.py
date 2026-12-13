import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch, MagicMock

import pytest
import yaml
from pathlib import Path
from django.db import close_old_connections, connection
from django.test import Client
from django.utils import timezone
from openapi_schema_validator import OAS30Validator

from careplans.models import CarePlan, WorkflowMeasurement, GenerationTiming
from careplans.generation_service import run_care_plan_generation_once
from careplans.measurements import measurement_row, save_measurement

pytestmark = pytest.mark.django_db

SYNTHETIC = dict(baseline_seconds=600, review_seconds=120, correction_seconds=30,
                 comparable=True, synthetic=True, disposition="accepted_with_corrections")


def put(record, data):
    return Client().put(f"/api/ops/care-plans/{record.id}/measurement/",
                        data=json.dumps(data), content_type="application/json")


def test_synthetic_end_to_end():
    backend = MagicMock()
    with patch("careplans.services.get_execution_backend", return_value=backend):
        response = Client().post("/api/care-plans/", data="{}", content_type="application/json")
    record = CarePlan.objects.get(id=response.json()["careplan_id"])
    with patch("careplans.generation_service.generate_care_plan", return_value={"goals": ["SYNTHETIC ONLY"]}), patch("careplans.generation_service.monotonic", side_effect=[10, 12]):
        run_care_plan_generation_once(str(record.id))
    record.refresh_from_db()
    before = (record.status, record.history, record.updated_at, record.manual_retry_count)
    result = put(record, SYNTHETIC)
    assert result.status_code == 200
    assert result.json()["net_human_seconds_saved"] == 450
    assert result.json()["generation_elapsed_seconds"] == 2
    assert put(record, SYNTHETIC).json() == result.json()
    assert WorkflowMeasurement.objects.count() == 1
    record.refresh_from_db()
    assert before == (record.status, record.history, record.updated_at, record.manual_retry_count)
    rows = Client().get("/api/ops/measurements/").json()
    assert rows["results"] == [result.json()]
    document = yaml.safe_load((Path(__file__).parents[2] / "docs/openapi.yaml").read_text())
    OAS30Validator({"$ref":"#/components/schemas/WorkflowMeasurementList", "components":document["components"]}).validate(rows)
    assert "SYNTHETIC ONLY" not in str(rows)


@pytest.mark.parametrize("changes,expected", [
    ({"baseline_seconds":None}, None), ({"review_seconds":None}, None),
    ({"correction_seconds":None}, None), ({"comparable":False}, None),
    ({"disposition":None}, None), ({"disposition":"rejected"}, None),
    ({"baseline_seconds":0,"review_seconds":0,"correction_seconds":0},0),
    ({"baseline_seconds":0}, -150),
])
def test_missing_zero_rejected_and_negative_savings(changes, expected):
    record = CarePlan.objects.create(status="completed")
    result = put(record, {**SYNTHETIC, **changes})
    assert result.status_code == 200
    assert result.json()["net_human_seconds_saved"] == expected
    assert result.json()["generation_elapsed_seconds"] is None


@pytest.mark.parametrize("key,value", [
    ("baseline_seconds",-1),("baseline_seconds",True),("review_seconds",1.5),
    ("correction_seconds","0"),("correction_seconds",2147483648),
    ("comparable",1),("synthetic",None),("disposition","unknown"),
])
def test_invalid_measurements(key, value):
    assert put(CarePlan.objects.create(status="completed"), {**SYNTHETIC,key:value}).status_code == 400
    assert not WorkflowMeasurement.objects.exists()


def test_partial_unknown_malformed_and_methods():
    record = CarePlan.objects.create()
    client = Client()
    path = f"/api/ops/care-plans/{record.id}/measurement/"
    for data in ({}, [], {**SYNTHETIC,"extra":1}):
        assert put(record,data).status_code == 400
    assert client.put(path,data="{", content_type="application/json").status_code == 400
    assert client.get(path).status_code == 405
    assert client.post("/api/ops/measurements/").status_code == 405
    for identifier in ("invalid", "00000000-0000-0000-0000-000000000000"):
        assert client.put(f"/api/ops/care-plans/{identifier}/measurement/",data=json.dumps(SYNTHETIC),content_type="application/json").status_code == 404


@pytest.mark.parametrize("status", ["pending","processing","failed"])
def test_noncompleted_jobs_allow_partial_but_not_final_review(status):
    record = CarePlan.objects.create(status=status)
    assert put(record, SYNTHETIC).status_code == 400
    assert put(record, {**SYNTHETIC,"disposition":None}).status_code == 200
    assert measurement_row(record)["net_human_seconds_saved"] is None


def test_failure_retry_and_duplicate_retry_preserve_measurements():
    record = CarePlan.objects.create(status="pending",history=["pending"])
    assert put(record,{**SYNTHETIC,"disposition":None}).status_code == 200
    with patch("careplans.generation_service.generate_care_plan",side_effect=RuntimeError("synthetic failure")), patch("careplans.generation_service.monotonic",side_effect=[0,3]):
        with pytest.raises(RuntimeError): run_care_plan_generation_once(str(record.id))
    record.refresh_from_db()
    assert record.status == "processing"  # Existing runtime retry ownership stays intact.
    record.status = "failed"
    record.save()
    backend = MagicMock()
    with patch("careplans.services.get_execution_backend",return_value=backend):
        assert Client().post(f"/api/ops/care-plans/{record.id}/retry/").status_code == 202
        assert Client().post(f"/api/ops/care-plans/{record.id}/retry/").status_code == 409
    backend.submit.assert_called_once()
    with patch("careplans.generation_service.generate_care_plan",return_value={}), patch("careplans.generation_service.monotonic",side_effect=[10,15]):
        run_care_plan_generation_once(str(record.id))
    record.refresh_from_db()
    assert measurement_row(record)["generation_elapsed_seconds"] == 8
    assert put(record,SYNTHETIC).json()["net_human_seconds_saved"] == 450
    assert WorkflowMeasurement.objects.count() == 1
    assert GenerationTiming.objects.count() == 2
    assert record.manual_retry_count == 1


def test_interrupted_timing_and_unmeasured_job():
    record = CarePlan.objects.create()
    row = measurement_row(record)
    assert row["measurement"] is None
    GenerationTiming.objects.create(care_plan=record,started_at=timezone.now())
    assert measurement_row(record)["generation_elapsed_seconds"] is None


@pytest.mark.django_db(transaction=True)
def test_concurrent_measurement_replacement():
    if connection.vendor != "postgresql":
        pytest.skip("Row-lock guarantee requires PostgreSQL; SQLite cannot verify it.")
    record = CarePlan.objects.create(status="completed")
    barrier = Barrier(2)
    def submit(seconds):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return save_measurement(record.id,{**SYNTHETIC,"review_seconds":seconds})
        finally: close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(submit,[10,20]))
    assert WorkflowMeasurement.objects.filter(care_plan=record).count() == 1
    assert record.measurement.review_seconds in (10,20)


def test_later_duplicate_generation_requires_new_review():
    record = CarePlan.objects.create(status="completed")
    assert put(record,SYNTHETIC).json()["net_human_seconds_saved"] == 450
    with patch("careplans.generation_service.generate_care_plan",return_value={}):
        run_care_plan_generation_once(str(record.id))
    record.refresh_from_db()
    row = measurement_row(record)
    assert row["measurement"]["disposition"] is None
    assert row["net_human_seconds_saved"] is None
    assert put(record,SYNTHETIC).json()["net_human_seconds_saved"] == 450
