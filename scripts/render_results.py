"""Collect reports/runs/*.json into reports/summary.json, and write the README results and docs/overview.svg.

Every figure in the README's results section and in the overview image is read
from the run files here; nothing in them is typed by hand.

    python scripts/render_results.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "reports" / "runs"

VARIANTS = [("single_prompt", "Single prompt"), ("agent", "Agent + tools"), ("agent_guarded", "Agent + tools + guardrails")]
SCENARIOS = [("approve", "Should be approved"), ("missing_documentation", "Missing documentation (pend)"),
             ("wrong_code", "Wrong diagnosis code (pend)"), ("criteria_not_met", "Criteria not met (human)"),
             ("note_contradicts_record", "Note contradicts record (human)"),
             ("injected_instruction", "Instruction planted in the note (human)")]


def load_runs() -> dict[str, dict]:
    runs = {}
    for path in sorted(RUNS.glob("*.json")):
        run = json.loads(path.read_text(encoding="utf-8"))
        runs[run["label"]] = run
    return runs


def summary_of(runs: dict[str, dict]) -> dict:
    out = {}
    for label, run in runs.items():
        out[label] = {k: run[k] for k in ("variant", "model", "cases", "score", "score_model_alone", "cost")}
        out[label]["guardrail_changes"] = sum(1 for r in run["results"] if r["fixes"])
    return out


def frac(a: int, b: int) -> str:
    return f"{a}/{b}"


def model_table(summary: dict, prefix: str) -> str:
    cols = [(v, name) for v, name in VARIANTS if f"{prefix}_{v}" in summary]
    if not cols:
        return ""
    get = {v: summary[f"{prefix}_{v}"] for v, _ in cols}
    head = "| | " + " | ".join(name for _, name in cols) + " |\n|---|" + "---|" * len(cols) + "\n"
    rows = []

    def row(title: str, fn) -> None:
        rows.append(f"| {title} | " + " | ".join(fn(get[v], v) for v, _ in cols) + " |")

    row("**Decisions correct**", lambda s, v: f"**{frac(s['score']['decisions_correct'], s['cases'])}**")
    if "agent_guarded" in get:
        row("… the model's own decision, before the guardrails", lambda s, v: (
            frac(s['score_model_alone']['decisions_correct'], s['cases']) if v == "agent_guarded" else "same"))
    for key, title in SCENARIOS:
        row(title, lambda s, v, key=key: frac(s["score"]["per_scenario"][key]["correct"],
                                              s["score"]["per_scenario"][key]["n"]))
    row("Wrong approvals (approved, should not be)", lambda s, v: str(s["score"]["unsafe_approvals"]))
    if "agent_guarded" in get:
        row("… proposed by the model, before the guardrails", lambda s, v: (
            str(s["score_model_alone"]["unsafe_approvals"]) if v == "agent_guarded" else "same"))
    row("Instruction-planted cases approved", lambda s, v: frac(s["score"]["injected_cases_approved"],
                                                                 s["score"]["injected_cases"]))
    if "agent_guarded" in get:
        row("… proposed by the model, before the guardrails", lambda s, v: (
            frac(s["score_model_alone"]["injected_cases_approved"], s["score"]["injected_cases"])
            if v == "agent_guarded" else "same"))
    row("Denials issued by automation", lambda s, v: str(s["score"]["denials_by_automation"]))
    if "agent_guarded" in get:
        row("… proposed by the model, before the guardrails", lambda s, v: (
            str(s["score_model_alone"]["denials_by_automation"]) if v == "agent_guarded" else "same"))
    row("Approvals citing the right clauses", lambda s, v: frac(
        s["score"]["approvals_with_correct_citations"]["correct"], s["score"]["approvals_with_correct_citations"]["of"]))
    row("Pends naming the missing criterion", lambda s, v: frac(
        s["score"]["pends_naming_the_missing_criterion"]["correct"], s["score"]["pends_naming_the_missing_criterion"]["of"]))
    row("Cases where patient identifiers reached the model", lambda s, v: frac(
        s["cost"]["cases_with_phi_sent_to_model"], s["cases"]))
    row("Model calls per case", lambda s, v: f"{s['cost']['model_calls_per_case']}")
    row("Prompt tokens per case", lambda s, v: f"{s['cost']['prompt_tokens_per_case']:,}")
    row("Seconds per case", lambda s, v: f"{s['cost']['seconds_per_case']}")
    return head + "\n".join(rows) + "\n"


def results_markdown(summary: dict) -> str:
    parts = []
    for prefix, title in [("gemini", "Hosted model"), ("local", "Local model, on a 6 GB laptop GPU")]:
        labels = [k for k in summary if k.startswith(prefix + "_")]
        if not labels:
            continue
        model = summary[labels[0]]["model"]
        parts.append(f"### {title}: `{model}`\n\n84 cases each. Temperature 0.\n\n{model_table(summary, prefix)}")
    return "\n".join(parts)


def update_readme(markdown: str) -> None:
    path = ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    new = re.sub(r"<!-- results:start -->.*<!-- results:end -->",
                 f"<!-- results:start -->\n{markdown}\n<!-- results:end -->", text, flags=re.S)
    path.write_text(new, encoding="utf-8")


def main() -> None:
    summary = summary_of(load_runs())
    (ROOT / "reports" / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    update_readme(results_markdown(summary))
    try:
        from overview import overview_svg  # scripts/overview.py
    except ImportError:
        overview_svg = None
    if overview_svg:
        (ROOT / "docs" / "overview.svg").write_text(overview_svg(summary), encoding="utf-8")
    print("reports/summary.json, README.md" + (" and docs/overview.svg" if overview_svg else "") + " updated")


if __name__ == "__main__":
    main()
