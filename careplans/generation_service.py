from __future__ import annotations

import logging

from .generator import generate_care_plan
from .models import CarePlan
from .observability import workflow_observation

logger = logging.getLogger(__name__)


def _append_status(record: CarePlan, status: str) -> None:
    history = list(record.history or [])
    if not history or history[-1] != status:
        history.append(status)
    record.history = history
    record.status = status


def run_care_plan_generation_once(careplan_id: str, *, automatic_retry: int | None = None, execution_backend: str = "direct") -> CarePlan:
    record = CarePlan.objects.get(id=careplan_id)

    _append_status(record, CarePlan.STATUS_PROCESSING)
    record.error = None
    record.save(update_fields=["status", "history", "error", "updated_at"])
    logger.info("run_care_plan_generation_once: processing careplan_id=%s", careplan_id)

    with workflow_observation(careplan_id=str(record.id), backend=execution_backend, automatic_retry=automatic_retry, manual_retry_count=record.manual_retry_count) as observation:
        try:
            care_plan = generate_care_plan(record.payload, observation=observation)
        except Exception as exc:
            logger.exception("run_care_plan_generation_once: generation failed careplan_id=%s", careplan_id)
            record.error = str(exc)
            record.save(update_fields=["error", "updated_at"])
            raise

        _append_status(record, CarePlan.STATUS_COMPLETED)
        record.care_plan = care_plan
        record.error = None
        record.save(update_fields=["status", "history", "care_plan", "error", "updated_at"])
    logger.info("run_care_plan_generation_once: completed careplan_id=%s", careplan_id)
    return record

