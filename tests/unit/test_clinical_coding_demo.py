import copy
import json

import pytest

from careplans import clinical_coding_demo as demo


@pytest.mark.parametrize("case_id", sorted(demo.CASES))
def test_expected_evidence_gate(case_id):
    note, _, expected = demo.CASES[case_id]
    result = demo.report(case_id)
    supported = {r["code"] for r in result["candidates"] + result["missed_evidence"] if r["status"] == "supported"}
    assert supported == set(expected)
    for row in result["candidates"] + result["missed_evidence"]:
        for span in row["evidence"]:
            assert note[span["start"]:span["end"]] == span["text"]


def test_no_mutation_and_invalid_types():
    payload = {"patient_records": "Assessment: essential hypertension.", "other": 1}
    plan = {"problem_list": ["hypertension"], "goals": ["unchanged"]}
    before = copy.deepcopy((payload, plan))
    demo.audit(payload, plan)
    assert (payload, plan) == before
    with pytest.raises(ValueError):
        demo.audit(payload, {"problem_list": "hypertension"})


def test_review():
    assert demo.review("confirmed", "accept", "I10")["review"]["code"] == "I10"
    assert demo.review("missed", "correct", "I10")["review"]["decision"] == "correct"
    assert demo.review("negated", "reject", "I10")["review"]["decision"] == "reject"
    assert demo.review("unknown", "defer")["unmapped"] == ["unmapped disease"]
    for args in [("negated", "accept", "I10"), ("confirmed", "correct", "I10"), ("confirmed", "reject", "E11.9"), ("confirmed", "defer", "I10"), ("confirmed", "invalid", None)]:
        with pytest.raises(ValueError):
            demo.review(*args)


def test_metrics_and_cli(capsys):
    result = demo.evaluate()
    assert result["case_code_pairs"] == 60
    assert result["metrics"]["raw"] == {"tp": 8, "fp": 12, "fn": 2, "tn": 38, "precision": 0.4, "recall": 0.8, "fpr": 0.24}
    assert result["metrics"]["evidence_gate"] == {"tp": 8, "fp": 0, "fn": 2, "tn": 50, "precision": 1.0, "recall": 0.8, "fpr": 0.0}
    demo.main([])
    assert json.loads(capsys.readouterr().out) == result
    demo.main(["--case", "confirmed"])
    assert json.loads(capsys.readouterr().out)["case_id"] == "confirmed"
    demo.main(["--case", "missed", "--decision", "correct", "--code", "I10"])
    assert json.loads(capsys.readouterr().out)["review"]["decision"] == "correct"
    with pytest.raises(SystemExit):
        demo.main(["--decision", "defer"])
    with pytest.raises(SystemExit):
        demo.main(["--case", "negated", "--decision", "accept", "--code", "I10"])
