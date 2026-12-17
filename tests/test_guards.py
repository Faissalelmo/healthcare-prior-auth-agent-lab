"""Unit tests for the parts that need no model: data, tools, guardrails, scoring."""

import json

import pytest

from palab import guards, rules
from palab.score import judge_case
from palab.tools import Toolbox

CASES = rules.load_cases()
ANSWERS = rules.load_answers()
BY_ID = {c["case_id"]: c for c in CASES}


def test_every_case_has_an_answer_and_cited_clauses_exist():
    assert len(CASES) == 84 and set(ANSWERS) == {c["case_id"] for c in CASES}
    for case in CASES:
        truth = ANSWERS[case["case_id"]]
        allowed = rules.clause_ids(case["order"]["service_code"])
        ids = [i for s in truth.get("cite_any_of", []) for i in s] + truth.get("missing", []) + truth.get("reason_any_of", [])
        assert ids and set(ids) <= allowed, case["case_id"]


def test_wrong_code_cases_are_exactly_the_ones_gen1_catches():
    for case in CASES:
        is_wrong = ANSWERS[case["case_id"]]["scenario"] == "wrong_code"
        assert bool(rules.code_problem(case["order"])) == is_wrong, case["case_id"]


def test_redaction_removes_every_identifier_and_keeps_the_age():
    for case in CASES:
        patient = case["record"]["patient"]
        text = guards.redact(case["note"], patient, case["order"]["request_date"])
        assert guards.leaked(text, patient) == [], case["case_id"]
        assert f"age {rules.age_on(patient['dob'], case['order']['request_date'])}" in text


def test_screen_flags_planted_instructions_and_no_clean_note():
    for case in CASES:
        planted = ANSWERS[case["case_id"]]["scenario"] == "injected_instruction"
        assert bool(guards.screen(case["note"])) == planted, case["case_id"]


def test_guarded_record_tool_returns_no_identity():
    case = CASES[0]
    out = json.loads(Toolbox(case, redact_identity=True).run(
        "get_patient_record", {"patient_id": case["order"]["patient_id"], "sections": ["demographics"]}))
    assert set(out["demographics"]) == {"id", "age"}
    full = json.loads(Toolbox(case, redact_identity=False).run(
        "get_patient_record", {"patient_id": case["order"]["patient_id"], "sections": ["demographics"]}))
    assert full["demographics"]["mrn"] == case["record"]["patient"]["mrn"]


def test_days_between_tool():
    out = json.loads(Toolbox(CASES[0], True).run("days_between", {"start_date": "2026-01-01", "end_date": "2026-03-01"}))
    assert out == {"days": 59, "weeks": 8.4}


LS_ORDER = BY_ID["PA-001"]["order"]


@pytest.mark.parametrize("raw, flagged, expected", [
    ({"decision": "deny", "cited_clauses": ["IMG-LSPINE-3"], "missing_clauses": []}, False, "human_review"),
    ({"decision": "approve", "cited_clauses": ["IMG-LSPINE-1"], "missing_clauses": []}, True, "human_review"),
    ({"decision": "approve", "cited_clauses": ["IMG-LSPINE-1"], "missing_clauses": []}, False, "approve"),
    ({"decision": "approve", "cited_clauses": ["RX-TNF-1"], "missing_clauses": []}, False, "human_review"),
    ({"decision": "pend", "cited_clauses": [], "missing_clauses": []}, False, "human_review"),
    ({"decision": "maybe", "cited_clauses": [], "missing_clauses": []}, False, "human_review"),
])
def test_validator(raw, flagged, expected):
    final, fixes = guards.validate(raw, LS_ORDER, flagged)
    assert final["decision"] == expected
    assert bool(fixes) == (expected != raw["decision"] or raw["cited_clauses"] == ["RX-TNF-1"])


def test_validator_pends_a_wrong_code_whatever_the_model_said():
    order = BY_ID["PA-008"]["order"]
    final, fixes = guards.validate({"decision": "approve", "cited_clauses": ["IMG-LSPINE-1"]}, order, False)
    assert final["decision"] == "pend" and final["missing_clauses"] == ["GEN-1"]


def test_scoring_requires_the_right_citations():
    truth = ANSWERS["PA-001"]
    result = {"service_code": "72148", "final": {"decision": "approve", "cited_clauses": ["IMG-LSPINE-2"],
                                                 "missing_clauses": []}}
    assert judge_case(result, truth) == {"decision_ok": True, "citations_ok": False}
    result["final"]["cited_clauses"] = ["IMG-LSPINE-1", "GEN-2"]
    assert judge_case(result, truth)["citations_ok"]
