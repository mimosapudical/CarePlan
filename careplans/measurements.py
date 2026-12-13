"""Human labor and machine elapsed time are deliberately separate observations."""
from django.db import transaction

from .models import CarePlan, WorkflowMeasurement

FIELDS = {"baseline_seconds", "review_seconds", "correction_seconds", "comparable", "synthetic", "disposition"}
ACCEPTED = {"accepted", "accepted_with_corrections"}


def validate_measurement(data):
    if not isinstance(data, dict) or set(data) != FIELDS:
        raise ValueError("Supply exactly the measurement fields (use null for missing durations).")
    for key in ("baseline_seconds", "review_seconds", "correction_seconds"):
        value = data[key]
        if value is not None and (type(value) is not int or not 0 <= value <= 2147483647):
            raise ValueError(f"{key} must be null or a nonnegative integer in seconds.")
    if any(type(data[key]) is not bool for key in ("comparable", "synthetic")):
        raise ValueError("comparable and synthetic must be booleans.")
    if data["disposition"] not in (None, "accepted", "accepted_with_corrections", "rejected"):
        raise ValueError("Invalid review disposition.")
    return data


def save_measurement(plan_id, data):
    with transaction.atomic():
        record = CarePlan.objects.select_for_update().get(id=plan_id)
        if data["disposition"] is not None and record.status != CarePlan.STATUS_COMPLETED:
            raise ValueError("Final review requires completed generation.")
        latest = record.generation_timings.order_by("-id").first()
        WorkflowMeasurement.objects.update_or_create(
            care_plan=record, defaults={**data, "reviewed_generation_id": latest.id if latest else None})
        return measurement_row(record)


def measurement_row(record):
    measurement = getattr(record, "measurement", None)
    values = {key: getattr(measurement, key) for key in sorted(FIELDS)} if measurement else None
    timings = list(record.generation_timings.all())
    latest_id = max((t.id for t in timings), default=None)
    if values and measurement.reviewed_generation_id != latest_id:
        values["disposition"] = None  # A new generation needs a new final review.
    saved = None
    if (values and record.status == "completed" and values["comparable"]
            and values["disposition"] in ACCEPTED
            and all(values[key] is not None for key in ("baseline_seconds", "review_seconds", "correction_seconds"))):
        saved = values["baseline_seconds"] - values["review_seconds"] - values["correction_seconds"]
    # An interrupted invocation makes total runtime unknown, never silently zero.
    elapsed = (sum(t.elapsed_seconds for t in timings)
               if timings and all(t.elapsed_seconds is not None for t in timings) else None)
    return {"id": str(record.id), "status": record.status, "measurement": values,
            "generation_elapsed_seconds": elapsed, "net_human_seconds_saved": saved}


def measurement_rows():
    return [measurement_row(record) for record in CarePlan.objects.select_related("measurement").prefetch_related("generation_timings")]
