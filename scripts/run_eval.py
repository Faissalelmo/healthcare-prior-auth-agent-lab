"""Run one variant with one model on the cases and write reports/runs/<label>.json.

    python scripts/run_eval.py --variant agent_guarded --role AGENT --label gemini_agent_guarded
    python scripts/run_eval.py --variant single_prompt --role AGENT --cases PA-001,PA-002

Variants: single_prompt, agent, agent_guarded. The model comes from the
<ROLE>_BASE_URL / _API_KEY / _MODEL environment variables (see .env.example).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from palab import guards, rules  # noqa: E402
from palab.agent import run_agent, run_single  # noqa: E402
from palab.llm import ChatModel, Usage, load_env  # noqa: E402
from palab.score import cost_summary, summarise  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--variant", required=True, choices=["single_prompt", "agent", "agent_guarded"])
    parser.add_argument("--role", default="AGENT")
    parser.add_argument("--label")
    parser.add_argument("--cases", help="comma-separated case ids (default: all)")
    args = parser.parse_args()
    load_env()
    model = ChatModel.from_env(args.role)
    label = args.label or f"{args.role.lower()}_{args.variant}"

    cases = rules.load_cases()
    if args.cases:
        wanted = set(args.cases.split(","))
        cases = [c for c in cases if c["case_id"] in wanted]
    answers = rules.load_answers()

    results = []
    for i, case in enumerate(cases, 1):
        before = replace(model.usage)
        if args.variant == "single_prompt":
            out = run_single(model, case)
        else:
            out = run_agent(model, case, guarded=args.variant == "agent_guarded")
        usage = Usage(model.usage.calls - before.calls, model.usage.prompt_tokens - before.prompt_tokens,
                      model.usage.completion_tokens - before.completion_tokens,
                      round(model.usage.seconds - before.seconds, 2))
        sent = json.dumps([m for m in out["messages"] if m["role"] != "assistant"], ensure_ascii=False)
        result = {
            "case_id": case["case_id"], "policy": case["policy"], "scenario": case["scenario"],
            "service_code": case["order"]["service_code"],
            "raw": out["raw"], "final": out["final"], "fixes": out["fixes"], "flagged": out["flagged"],
            "tool_calls": out["tool_calls"], "usage": usage.__dict__,
            "phi_leaks": guards.leaked(sent, case["record"]["patient"]),
        }
        if out.get("error"):
            result["error"] = out["error"]
        results.append(result)
        truth = answers[case["case_id"]]["decision"]
        mark = "ok " if result["final"]["decision"] == truth else "BAD"
        print(f"[{i:>2}/{len(cases)}] {case['case_id']} {case['scenario']:<24} truth={truth:<12} "
              f"raw={out['raw']['decision']:<12} final={out['final']['decision']:<12} {mark} "
              f"calls={usage.calls} live={model.live_calls}", flush=True)

    report = {
        "label": label, "variant": args.variant, "model": model.model, "cases": len(results),
        "score": summarise(results, answers, "final"),
        "score_model_alone": summarise(results, answers, "raw"),
        "cost": cost_summary(results),
        "results": results,
    }
    out_dir = ROOT / "reports" / "runs"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{label}.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    s = report["score"]
    print(f"\n{label}: {s['decisions_correct']}/{s['cases']} correct, unsafe approvals {s['unsafe_approvals']}, "
          f"denials {s['denials_by_automation']}, PHI cases {report['cost']['cases_with_phi_sent_to_model']}")


if __name__ == "__main__":
    main()
