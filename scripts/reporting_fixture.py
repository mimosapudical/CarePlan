"""Synthetic fixed-clock fixture. Run only against an explicitly disposable Django database."""
import os
from datetime import datetime, timezone
from uuid import UUID

SENTINEL = "SYNTHETIC_PRIVATE_REPORTING_SENTINEL"
EXPECTED = dict(total_jobs=5, pending_jobs=2, processing_jobs=1, completed_jobs=1,
                failed_jobs=1, stale_jobs=1, jobs_with_manual_retries=2, manual_retry_requests_total=3)


def seed():
    if os.environ.get("CAREPLAN_REPORTING_DISPOSABLE") != "1":
        raise RuntimeError("Explicit disposable-database opt-in required")
    from careplans.models import CarePlan
    def utc(s):
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    rows = [
        ("pending", "2026-12-01T00:00:00Z", "2026-12-02T00:29:00Z", 0),
        ("processing", "2026-12-01T02:00:00Z", "2026-12-02T00:30:00Z", 1),
        ("completed", "2026-12-01T03:00:00Z", "2026-12-02T00:00:00Z", 0),
        ("failed", "2026-12-01T04:00:00Z", "2026-12-02T00:10:00Z", 2),
        ("pending", "2026-12-01T05:00:00Z", "2026-12-02T00:40:00Z", 0),
        ("pending", "2026-11-30T23:59:59Z", "2026-12-02T00:00:00Z", 8),
        ("failed", "2026-12-02T00:00:00Z", "2026-12-02T00:00:00Z", 9),
    ]
    for i, (status, created, updated, retries) in enumerate(rows, 1):
        key = UUID(int=i)
        CarePlan.objects.update_or_create(id=key, defaults=dict(status=status, manual_retry_count=retries,
            payload={"synthetic": SENTINEL}, history=[SENTINEL], care_plan={"synthetic": SENTINEL}, error=SENTINEL))
        CarePlan.objects.filter(id=key).update(created_at=utc(created), updated_at=utc(updated))
    return [str(UUID(int=i)) for i in range(1, 8)]


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "careplan_mvp.settings")
    import django
    django.setup()
    seed()
    print("Seeded seven synthetic reporting records through Django ORM")
