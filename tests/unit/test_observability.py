"""Offline tests for the metadata-only Langfuse boundary."""
from __future__ import annotations

from decimal import Decimal

import pytest

from careplans import observability


class FakeRawObservation:
    def __init__(self):
        self.updates = []
        self.children = []
        self.ended = False

    def update(self, **kwargs):
        self.updates.append(kwargs)

    def end(self):
        self.ended = True

    def start_observation(self, **kwargs):
        child = FakeRawObservation()
        child.start = kwargs
        self.children.append(child)
        return child


class FakeClient:
    def __init__(self):
        self.observations = []
        self.flushes = 0

    def start_observation(self, **kwargs):
        observation = FakeRawObservation()
        observation.start = kwargs
        self.observations.append(observation)
        return observation

    def flush(self):
        self.flushes += 1


@pytest.fixture(autouse=True)
def reset_observability(monkeypatch):
    monkeypatch.setenv("CAREPLAN_OBSERVABILITY_ENABLED", "false")
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    monkeypatch.delenv("CAREPLAN_TELEMETRY_CORRELATION_KEY", raising=False)
    observability._client = None
    observability._client_pid = None
    observability._initialization_attempted = False


def test_disabled_observability_does_not_initialize_client(monkeypatch):
    monkeypatch.setattr(observability, "_safe_sdk_call", lambda callback: pytest.fail("SDK called"))
    assert observability.get_observability_client() is None


def test_missing_credentials_is_safe_noop(monkeypatch):
    monkeypatch.setenv("CAREPLAN_OBSERVABILITY_ENABLED", "true")
    assert observability.get_observability_client() is None


def test_usage_extraction_preserves_provider_categories():
    usage = type("Usage", (), {
        "prompt_token_count": 100,
        "candidates_token_count": 20,
        "cached_content_token_count": 10,
        "thoughts_token_count": 7,
        "total_token_count": 137,
    })()
    response = type("Response", (), {"usage_metadata": usage})()
    assert observability.extract_gemini_usage(response) == {
        "input": 100, "output": 20, "cached_input": 10, "thinking": 7, "total": 137,
    }
    assert observability.extract_gemini_usage(type("Response", (), {"usage_metadata": None})()) is None


def test_cost_estimation_is_decimal_based_and_unknown_without_prices():
    usage = {"input": 1_000_000, "output": 500_000}
    assert observability.estimate_generation_cost(usage, {"input": Decimal("1.25"), "output": "2"}) == {
        "input": 1.25, "output": 1.0,
    }
    assert observability.estimate_generation_cost(usage, None) is None


def test_parent_child_lifecycle_and_sensitive_sentinel_exclusion(monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(observability, "get_observability_client", lambda: client)
    monkeypatch.setenv("CAREPLAN_TELEMETRY_CORRELATION_KEY", "separate-key")
    sentinel = "PATIENT_JANE_SECRET_MRN_123"
    with observability.workflow_observation(
        careplan_id=sentinel, backend="celery", automatic_retry=1, manual_retry_count=None
    ) as workflow:
        with observability.generation_observation(workflow, model="gemini-2.5-flash", temperature=0.2) as generation:
            generation.update(metadata={"outcome": "provider_succeeded"}, usage_details={"input": 3})
    root = client.observations[0]
    child = root.children[0]
    exported = repr(root.start) + repr(root.updates) + repr(child.start) + repr(child.updates)
    assert sentinel not in exported
    assert root.ended and child.ended
    assert root.start["metadata"]["workflow_correlation"] != sentinel


def test_sdk_update_end_and_flush_failures_do_not_escape(monkeypatch):
    raw = FakeRawObservation()
    raw.update = lambda **kwargs: (_ for _ in ()).throw(RuntimeError("secret"))
    raw.end = lambda: (_ for _ in ()).throw(RuntimeError("secret"))
    observability.SafeObservation(raw).update(metadata={"outcome": "x"})
    observability.SafeObservation(raw).end()
    client = FakeClient()
    client.flush = lambda: (_ for _ in ()).throw(RuntimeError("secret"))
    monkeypatch.setattr(observability, "get_observability_client", lambda: client)
    observability.safe_flush()
