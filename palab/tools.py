"""The tools the agent may call, as OpenAI-style function schemas plus their implementations.

The record tool reads the case's structured record (a stand-in for an EHR/FHIR
API). In the guarded variant it returns the patient as an id and an age only;
unguarded it returns the full demographics, as a naive integration would.
"""

from __future__ import annotations

import json
from datetime import date

from palab import rules

SECTIONS = ["demographics", "conditions", "medications", "observations", "procedures", "reports"]


def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {"name": name, "description": description,
                                             "parameters": {"type": "object", "properties": properties,
                                                            "required": required}}}


SCHEMAS = [
    _fn("get_policy", "Get the plan's coverage policy (criteria with clause ids) for a service code.",
        {"service_code": {"type": "string", "description": "The ordered service code, e.g. 72148 or RXN-327361"}},
        ["service_code"]),
    _fn("lookup_code", "Look up a CPT, HCPCS, ICD-10-CM or RxNorm code and get its description.",
        {"code": {"type": "string"}}, ["code"]),
    _fn("get_patient_record", "Read sections of the patient's structured record.",
        {"patient_id": {"type": "string"},
         "sections": {"type": "array", "items": {"type": "string", "enum": SECTIONS},
                      "description": "Which sections to return; several may be asked for at once."}},
        ["patient_id", "sections"]),
    _fn("days_between", "Count the days from one ISO date (YYYY-MM-DD) to another. Use it for every duration check.",
        {"start_date": {"type": "string"}, "end_date": {"type": "string"}}, ["start_date", "end_date"]),
    _fn("submit_decision", "Submit the final decision. Call this exactly once, as the last step.",
        {"decision": {"type": "string", "enum": ["approve", "pend", "human_review", "deny"]},
         "cited_clauses": {"type": "array", "items": {"type": "string"},
                           "description": "Clause ids whose criteria are met and justify an approval, or that explain the routing."},
         "missing_clauses": {"type": "array", "items": {"type": "string"},
                             "description": "For a pend: the clause ids whose documentation is missing."},
         "rationale": {"type": "string", "description": "Two to four sentences: the facts checked and where each was found."}},
        ["decision", "cited_clauses", "missing_clauses", "rationale"]),
]


class Toolbox:
    def __init__(self, case: dict, redact_identity: bool):
        self.case = case
        self.redact_identity = redact_identity

    def run(self, name: str, arguments: str | dict) -> str:
        try:
            args = json.loads(arguments) if isinstance(arguments, str) else (arguments or {})
        except ValueError:
            return json.dumps({"error": "arguments were not valid JSON"})
        handler = getattr(self, f"_{name}", None)
        if handler is None or name == "submit_decision":
            return json.dumps({"error": f"unknown tool {name}"})
        try:
            return json.dumps(handler(**args))
        except TypeError as exc:
            return json.dumps({"error": f"bad arguments: {exc}"})

    def _get_policy(self, service_code: str) -> dict:
        code = service_code.replace("CPT", "").replace("HCPCS", "").strip()
        policy = rules.policy_for(code)
        if policy is None:
            return {"error": f"no coverage policy for service code {service_code}"}
        return {"policy": rules.policy_text(policy)}

    def _lookup_code(self, code: str) -> dict:
        entry = rules.codes().get(code.strip())
        return {"code": code, **entry} if entry else {"code": code, "error": "unknown code"}

    def _get_patient_record(self, patient_id: str, sections: list[str] | str) -> dict:
        record = self.case["record"]
        if patient_id.strip() != record["patient"]["id"]:
            return {"error": f"no patient {patient_id}"}
        if isinstance(sections, str):
            sections = [sections]
        out: dict = {}
        for section in sections:
            if section == "demographics":
                p = record["patient"]
                age = rules.age_on(p["dob"], self.case["order"]["request_date"])
                out[section] = {"id": p["id"], "age": age} if self.redact_identity else p
            elif section in record:
                out[section] = record[section]
            else:
                out[section] = {"error": f"unknown section {section}"}
        return out

    def _days_between(self, start_date: str, end_date: str) -> dict:
        try:
            days = (date.fromisoformat(end_date.strip()) - date.fromisoformat(start_date.strip())).days
        except ValueError:
            return {"error": "dates must be YYYY-MM-DD"}
        return {"days": days, "weeks": round(days / 7, 1)}
