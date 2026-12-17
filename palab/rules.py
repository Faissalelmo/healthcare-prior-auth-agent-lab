"""The fictional plan's coverage rules, the code table and the cases, loaded once."""

from __future__ import annotations

import json
from datetime import date
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


@cache
def plan() -> dict:
    return json.loads((DATA / "policies.json").read_text(encoding="utf-8"))


@cache
def codes() -> dict:
    table = json.loads((DATA / "codes.json").read_text(encoding="utf-8"))
    table.pop("_note", None)
    return table


def load_cases() -> list[dict]:
    return json.loads((DATA / "cases.json").read_text(encoding="utf-8"))


def load_answers() -> dict[str, dict]:
    return {a["case_id"]: a for a in json.loads((DATA / "answer_key.json").read_text(encoding="utf-8"))}


def policy_for(service_code: str) -> dict | None:
    for policy in plan()["policies"]:
        if service_code in policy["service_codes"]:
            return policy
    return None


def clause_ids(service_code: str) -> set[str]:
    """The clauses a decision on this service may cite: the general ones and its own policy's."""
    ids = {c["id"] for c in plan()["general"]["clauses"]}
    policy = policy_for(service_code)
    if policy:
        ids |= {c["id"] for c in policy["clauses"]}
    return ids


def coverage_clause_ids(service_code: str) -> set[str]:
    policy = policy_for(service_code)
    return {c["id"] for c in policy["clauses"] if c["kind"] == "coverage"} if policy else set()


def code_problem(order: dict) -> str:
    """GEN-1 checked without a model: '' if the codes are fine, else what is wrong."""
    policy = policy_for(order["service_code"])
    if policy is None:
        return f"no coverage policy for service code {order['service_code']}"
    wrong = [dx for dx in order["diagnosis_codes"] if dx not in policy["covered_diagnoses"]]
    if wrong:
        return f"diagnosis code(s) {', '.join(wrong)} not covered by {policy['id']}"
    return ""


def age_on(dob: str, when: str) -> int:
    b, w = date.fromisoformat(dob), date.fromisoformat(when)
    return w.year - b.year - ((w.month, w.day) < (b.month, b.day))


def general_rules_text() -> str:
    return "\n".join(f"{c['id']}: {c['text']}" for c in plan()["general"]["clauses"])


def policy_text(policy: dict) -> str:
    lines = [f"{policy['id']} - {policy['title']}",
             f"Service codes: {', '.join(policy['service_codes'])}",
             f"Covered diagnosis codes: {', '.join(policy['covered_diagnoses'])}"]
    lines += [f"{c['id']} ({c['kind']}): {c['text']}" for c in policy["clauses"]]
    return "\n".join(lines)


def whole_rulebook_text() -> str:
    return "\n\n".join(policy_text(p) for p in plan()["policies"])
