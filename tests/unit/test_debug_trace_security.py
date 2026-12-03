"""Regression checks for the opt-in debugging output, using synthetic data."""

from unittest.mock import patch

from careplans.debug_trace import debug_break


def test_debug_trace_disabled(monkeypatch, capsys):
    monkeypatch.delenv("CAREPLAN_DEBUG_BREAKPOINTS", raising=False)
    with patch("builtins.breakpoint") as pause:
        debug_break("synthetic request", raw_body="SYNTHETIC_MRN_001")
    pause.assert_not_called()
    assert capsys.readouterr().out == ""


def test_debug_trace_redacts_sensitive_watch_values(monkeypatch, capsys):
    monkeypatch.setenv("CAREPLAN_DEBUG_BREAKPOINTS", "1")
    with patch("builtins.breakpoint") as pause:
        debug_break(
            "synthetic request",
            method="POST",
            status="pending",
            queued=True,
            raw_body="SYNTHETIC_MRN_001",
            payload={"patient_first_name": "SYNTHETIC_NAME"},
            error="SYNTHETIC_TOKEN",
            path="/api/patient/SYNTHETIC_PATH",
            careplan_id="SYNTHETIC_ID",
        )
    pause.assert_called_once_with()
    out = capsys.readouterr().out
    assert "method: POST" in out
    assert "status: pending" in out
    assert "queued: True" in out
    assert out.count("[REDACTED]") == 5
    for secret in ("SYNTHETIC_MRN_001", "SYNTHETIC_NAME", "SYNTHETIC_TOKEN",
                   "SYNTHETIC_PATH", "SYNTHETIC_ID"):
        assert secret not in out


def test_debug_trace_does_not_repr_unknown_objects(monkeypatch, capsys):
    monkeypatch.setenv("CAREPLAN_DEBUG_BREAKPOINTS", "1")

    class Sensitive:
        def __repr__(self):
            raise AssertionError("unsafe repr invoked")

    with patch("builtins.breakpoint"):
        debug_break("synthetic request", status=Sensitive(), method="SYNTHETIC",
                    queued=1, arbitrary=Sensitive())
    assert capsys.readouterr().out.count("[REDACTED]") == 4
