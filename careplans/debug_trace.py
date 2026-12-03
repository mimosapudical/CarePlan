"""Optional request-flow breakpoints for local, synthetic-data learning.

Enable with CAREPLAN_DEBUG_BREAKPOINTS=1 under a debugger.
Watch values are redacted by default; debugger locals remain visible to the
operator. Never enable interactive breakpoints in a deployed service.
"""

import os


def _safe_preview(name, value):
    # Strict allowlist: never repr arbitrary objects or user-controlled data.
    if name == "method" and type(value) is str and value in {
        "GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS",
    }:
        return value
    if name == "status" and type(value) is str and value in {
        "pending", "processing", "completed", "failed",
    }:
        return value
    if name == "queued" and type(value) is bool:
        return str(value)
    return "[REDACTED]"


def debug_break(label, **watch):
    if os.environ.get("CAREPLAN_DEBUG_BREAKPOINTS") != "1":
        return

    print(f"\n{'=' * 60}")
    print(f"BREAKPOINT: {label}")
    for name, value in watch.items():
        print(f"  {name}: {_safe_preview(name, value)}")
    print("=" * 60)
    breakpoint()
