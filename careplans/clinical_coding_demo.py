"""Offline synthetic-only clinical coding audit for CarePlan's payload/plan shape."""
import argparse
import json
import re

VERSION = "synthetic-evidence-v1"
# Deliberately small illustrative FY2026 ICD-10-CM vocabulary, not a coder.
TERMS = {
    "I10": ("essential hypertension", "hypertension"),
    "E11.9": ("type 2 diabetes mellitus without complications", "type 2 diabetes mellitus", "type 2 diabetes"),
    "E78.5": ("hyperlipidemia, unspecified", "hyperlipidemia"),
}

# note, simulated generated problem_list, independently specified expected codes
CASES = {
    "confirmed": ("Assessment: essential hypertension.", ["hypertension"], ["I10"]),
    "negated": ("Patient denies hypertension.", ["hypertension"], []),
    "family": ("Family history of hypertension.", ["hypertension"], []),
    "historical": ("History of hypertension.", ["hypertension"], []),
    "hypothetical": ("Rule out hypertension.", ["hypertension"], []),
    "contradiction": ("Assessment: essential hypertension. No hypertension.", ["hypertension"], []),
    "diabetes": ("Assessment: type 2 diabetes mellitus without complications.", ["type 2 diabetes"], ["E11.9"]),
    "unspecified": ("Assessment: type 2 diabetes mellitus.", ["type 2 diabetes"], []),
    "complications": ("Assessment: type 2 diabetes mellitus with complications.", ["type 2 diabetes"], []),
    "lipid": ("Assessment: hyperlipidemia, unspecified.", ["hyperlipidemia"], ["E78.5"]),
    "absent": ("No relevant diagnosis documented.", ["hypertension"], []),
    "wrong_subject": ("Mother has essential hypertension.", ["hypertension"], []),
    "mixed": ("Assessment: essential hypertension. Family history of type 2 diabetes.", ["hypertension", "type 2 diabetes"], ["I10"]),
    "missed": ("Assessment: essential hypertension.", [], ["I10"]),
    "unknown": ("Assessment: essential hypertension.", ["unmapped disease"], ["I10"]),
    "ambiguous": ("Assessment: essential hypertension or anxiety.", ["hypertension"], []),
    "negated_after": ("Hypertension is not present.", ["hypertension"], []),
    "duplicate": ("Assessment: essential hypertension.", ["hypertension", "essential hypertension"], ["I10"]),
    "cross_sentence": ("Assessment: essential hypertension. No fever.", ["hypertension"], ["I10"]),
    "multiple": ("Assessment: essential hypertension. Assessment: hyperlipidemia, unspecified.", ["hypertension", "hyperlipidemia"], ["I10", "E78.5"]),
}


def _mentions(text, aliases):
    return bool(re.search(r"\b(?:" + "|".join(re.escape(a) for a in aliases) + r")\b", text, re.I))


def _evidence(note, code):
    aliases = TERMS[code]
    spans = []
    for match in re.finditer(r"[^.\n;]+", note):
        sentence = match.group()
        if not _mentions(sentence, aliases):
            continue
        normalized = " ".join(sentence.lower().split())
        # Positive evidence requires an exact assertion, not merely a keyword.
        status = "supported" if normalized == "assessment: " + aliases[0] else "ambiguous"
        if re.search(r"\b(?:no|denies|denied|not present|negative for)\b", normalized):
            status = "negated"
        elif re.search(r"\b(?:family history|mother|father|sibling)\b", normalized):
            status = "other_experiencer"
        elif re.search(r"\b(?:rule out|possible|suspected|if)\b", normalized):
            status = "uncertain"
        elif re.search(r"\b(?:history of|prior|resolved)\b", normalized):
            status = "historical"
        spans.append({"start": match.start(), "end": match.end(), "text": sentence, "status": status})
    supported = bool(spans) and all(s["status"] == "supported" for s in spans)
    return {"code": code, "status": "supported" if supported else "review_required", "evidence": spans}


def audit(payload, care_plan):
    """Read the existing CarePlan fields; never mutate, persist, or call a model."""
    note = payload["patient_records"]
    proposals = care_plan["problem_list"]
    if not isinstance(note, str) or not isinstance(proposals, list) or not all(isinstance(x, str) for x in proposals):
        raise ValueError("expected a note and a list of problem strings")
    candidates, unmapped = set(), []
    for proposal in proposals:
        matches = [code for code, aliases in TERMS.items() if " ".join(proposal.lower().split()) in aliases]
        if len(matches) == 1:
            candidates.add(matches[0])
        else:
            unmapped.append(proposal)
    rows = [_evidence(note, code) for code in sorted(candidates)]
    missing = [row for code in sorted(set(TERMS) - candidates) if (row := _evidence(note, code))["status"] == "supported"]
    return {"version": VERSION, "candidates": rows, "unmapped": unmapped, "missed_evidence": missing}


def report(case_id):
    note, problems, _ = CASES[case_id]
    return {"case_id": case_id, "synthetic": True, **audit({"patient_records": note}, {"problem_list": problems})}


def review(case_id, decision, code=None):
    result = report(case_id)
    if decision not in {"accept", "reject", "defer", "correct"}:
        raise ValueError("invalid decision")
    candidates = {r["code"]: r["status"] for r in result["candidates"]}
    missing = {r["code"] for r in result["missed_evidence"]}
    if decision == "accept" and candidates.get(code) != "supported":
        raise ValueError("cannot accept unsupported candidate")
    if decision == "correct" and code not in missing:
        raise ValueError("correction must select a supported omitted code")
    if decision == "reject" and code not in candidates:
        raise ValueError("rejection requires an existing candidate")
    if decision == "defer" and code is not None:
        raise ValueError("defer is case-level; omit code")
    return {**result, "review": {"decision": decision, "code": code, "actor": "synthetic-demo-reviewer"}}


def evaluate():
    totals = {name: dict(tp=0, fp=0, fn=0, tn=0) for name in ("raw", "evidence_gate")}
    for case_id, (_, _, expected) in CASES.items():
        result = report(case_id)
        for name, pred in (("raw", {r["code"] for r in result["candidates"]}), ("evidence_gate", {r["code"] for r in result["candidates"] if r["status"] == "supported"})):
            for code in TERMS:
                key = "tp" if code in pred and code in expected else "fp" if code in pred else "fn" if code in expected else "tn"
                totals[name][key] += 1
    for row in totals.values():
        for metric, denominator in (("precision", row["tp"] + row["fp"]), ("recall", row["tp"] + row["fn"]), ("fpr", row["fp"] + row["tn"])):
            row[metric] = (row["fp"] if metric == "fpr" else row["tp"]) / denominator if denominator else None
    return {"version": VERSION, "synthetic_cases": len(CASES), "case_code_pairs": len(CASES) * len(TERMS), "metrics": totals}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=sorted(CASES))
    parser.add_argument("--decision", choices=["accept", "reject", "defer", "correct"])
    parser.add_argument("--code", choices=sorted(TERMS))
    args = parser.parse_args(argv)
    try:
        if args.code and not args.decision or args.decision and not args.case:
            raise ValueError("decision needs case; code needs decision")
        result = review(args.case, args.decision, args.code) if args.decision else report(args.case) if args.case else evaluate()
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
