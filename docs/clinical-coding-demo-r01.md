# Clinical coding evidence audit (r01)

This is an offline, synthetic-only demonstration, not a clinical coding system.
It reads the existing `payload["patient_records"]` and
`care_plan["problem_list"]` shapes without changing either. It is intentionally
not invoked by the live generation service: the dev branch has no adequate
authentication boundary for a new clinical review API. No database, cloud
model, external data, credentials, schema changes or new dependencies are needed.

## Reproduce

```sh
python -m careplans.clinical_coding_demo
python -m careplans.clinical_coding_demo --case mixed
python -m careplans.clinical_coding_demo --case negated --decision reject --code I10
python -m careplans.clinical_coding_demo --case missed --decision correct --code I10
python -m pytest -q tests/unit/test_clinical_coding_demo.py
```

The CLI accepts only built-in synthetic case IDs and enumerated decisions.
Review output is a JSON record (not an authenticated or persisted audit trail).
A supported candidate is still a suggestion; unsupported candidates cannot
be accepted by the demo. Omitted supported evidence can be selected as a
correction. There is no automatic billing, diagnosis or HCC mapping.

## Evaluation

20 hand-authored notes and simulated problem lists, 3 illustrative ICD-10-CM
codes, 60 case/code pairs. Raw = proposed recognized codes; gated = only
proposed codes with exact supporting evidence. Omitted evidence is flagged
but is not counted as automatically recovered. Unmapped proposals are shown
separately and not included in the restricted-code confusion matrix.

| Variant | TP | FP | FN | TN | Precision | Recall | FPR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Raw | 8 | 12 | 2 | 38 | 0.40 | 0.80 | 0.24 |
| Evidence gate | 8 | 0 | 2 | 50 | 1.00 | 0.80 | 0.00 |

These are constructed regression examples, not independent validation or
measured performance on real medical records. Exact phrase matching deliberately
abstains on unfamiliar wording; it does not resolve cross-sentence section scope,
clinical coding conventions, combinations or all negation/experiencer cases.
The three-code vocabulary is illustrative, not a full versioned terminology
service. It uses FY2026 code descriptions rather than asserting current billing
eligibility. Do not run this demo on real patient data.

Design reference: Harkema et al., ConText, J Biomed Inform (2009),
https://pubmed.ncbi.nlm.nih.gov/19435614/ (negation, temporality, experiencer).
Code descriptions: CMS ICD-10-CM MS-DRG definitions manual
https://www.cms.gov/icd10m/FY2026-fr-v43.1-fullcode-cms/fullcode_cms/P0766.html
and https://www.cms.gov/icd10m/fy2025-version42.1-fullcode-cms/fullcode_cms/P0116.html.

Before live integration: authenticated access and authorization, privacy and
logging review, clinician-reviewed independent dataset, terminology versioning,
calibration/coverage evaluation, persistence with concurrency control, and
full backend/browser regression testing. No production readiness or HIPAA
compliance is claimed.

## Offline browser interface

```sh
python -m careplans.clinical_review_demo /tmp/clinical-review.html
python -m pytest -q tests/unit/test_clinical_coding_demo.py tests/unit/test_clinical_review_demo.py
```

Open the exported HTML in a browser. It includes 20 synthetic scenarios and
precomputed permitted reviewer decisions from the same Python audit. Select
a case, inspect spans, accept/reject/defer/correct, and export a JSON review.
No server, external resources, real patient data, or browser storage is used.

Local focused verification: 24 tests passed, 98% combined coverage for the two
new modules (rounded). Chromium/Playwright smoke using set_content on the
generated HTML verified rejection, missing-code correction, JSON download,
selection reset and supported acceptance. Local file navigation was blocked by
the execution environment. Full repository Django/Next/Spring/Go CI and
live pipeline integration have not been verified. Existing application files
were intentionally left unchanged.
