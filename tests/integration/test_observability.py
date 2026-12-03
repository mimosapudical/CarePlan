from unittest.mock import patch

import pytest

from careplans.generation_service import run_care_plan_generation_once
from careplans.models import CarePlan
from careplans import observability

pytestmark = pytest.mark.integration


class FakeRawObservation:
    def __init__(self):
        self.updates = []
        self.children = []

    def update(self, **kwargs):
        self.updates.append(kwargs)

    def end(self):
        pass

    def start_observation(self, **kwargs):
        child = FakeRawObservation()
        child.start = kwargs
        self.children.append(child)
        return child


class FakeClient:
    def __init__(self):
        self.observations = []

    def start_observation(self, **kwargs):
        observation = FakeRawObservation()
        observation.start = kwargs
        self.observations.append(observation)
        return observation


@pytest.mark.django_db
def test_successful_generation_exports_retry_context_without_payload(monkeypatch):
    record = CarePlan.objects.create(
        status=CarePlan.STATUS_PENDING,
        history=[CarePlan.STATUS_PENDING],
        payload={"patient_first_name": "SENTINEL_PATIENT", "patient_mrn": "SENTINEL_MRN"},
    )
    client = FakeClient()
    monkeypatch.setattr(observability, "get_observability_client", lambda: client)
    monkeypatch.setenv("CAREPLAN_TELEMETRY_CORRELATION_KEY", "integration-secret")
    response = {"problem_list": [], "goals": ["g"], "pharmacist_interventions": [], "monitoring_plan": []}
    with patch("careplans.generation_service.generate_care_plan", return_value=response):
        completed = run_care_plan_generation_once(
            str(record.id), automatic_retry=2, execution_backend="celery"
        )
    assert completed.status == CarePlan.STATUS_COMPLETED
    exported = repr(client.observations[0].start) + repr(client.observations[0].updates)
    assert "SENTINEL_PATIENT" not in exported
    assert "SENTINEL_MRN" not in exported
    assert client.observations[0].start["metadata"]["automatic_retry"] == 2


@pytest.mark.django_db
def test_observability_creation_outage_preserves_generation(monkeypatch):
    record = CarePlan.objects.create(status=CarePlan.STATUS_PENDING, payload={"x": "synthetic"})
    broken_client = type("BrokenClient", (), {"start_observation": lambda self, **kwargs: (_ for _ in ()).throw(RuntimeError("telemetry down"))})()
    monkeypatch.setattr(observability, "get_observability_client", lambda: broken_client)
    with patch(
        "careplans.generation_service.generate_care_plan",
        return_value={"problem_list": [], "goals": [], "pharmacist_interventions": [], "monitoring_plan": []},
    ):
        completed = run_care_plan_generation_once(str(record.id))
    assert completed.status == CarePlan.STATUS_COMPLETED
