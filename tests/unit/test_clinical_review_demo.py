import json
import re

from careplans import clinical_review_demo as demo
from careplans import clinical_coding_demo as audit


def test_review_choices_match_backend_and_export(tmp_path):
    data = demo.build_data()
    assert set(data) == set(audit.CASES)
    for case_id, case in data.items():
        assert case["report"] == audit.report(case_id)
        for choice in case["choices"]:
            review = choice["review"]
            assert choice == audit.review(case_id, review["decision"], review["code"])
    assert [x["review"]["decision"] for x in data["negated"]["choices"]] == ["defer", "reject"]
    assert [x["review"]["decision"] for x in data["missed"]["choices"]] == ["defer", "correct"]
    output = tmp_path / "review.html"
    demo.main([str(output)])
    html = output.read_text()
    assert json.loads(re.search(r'id="case-data">(.*?)</script>', html).group(1)) == data
    assert "Synthetic data only" in html
