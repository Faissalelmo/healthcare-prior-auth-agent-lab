"""docs/overview.svg: the workflow and the hosted model's measured results, drawn from reports/summary.json."""

from __future__ import annotations

from html import escape

W_BAR = 300


def _box(x: int, y: int, w: int, title: str, sub: str, accent: bool = False) -> str:
    stroke = "#3b82f6" if accent else "#2a2a2a"
    return (f'<rect x="{x}" y="{y}" width="{w}" height="74" rx="12" fill="#0d0d0d" stroke="{stroke}"/>'
            f'<text x="{x + w / 2}" y="{y + 32}" text-anchor="middle" fill="#fafafa" font-size="15" font-weight="600">{escape(title)}</text>'
            f'<text x="{x + w / 2}" y="{y + 54}" text-anchor="middle" fill="#9ca3af" font-size="12">{escape(sub)}</text>')


def _arrow(x1: int, x2: int, y: int) -> str:
    return f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="#3b82f6" stroke-width="1.8" marker-end="url(#ah)"/>'


def overview_svg(summary: dict) -> str:
    runs = [(summary.get(f"gemini_{v}"), name) for v, name in
            [("single_prompt", "Single prompt"), ("agent", "Agent + tools"), ("agent_guarded", "Agent + guardrails")]]
    runs = [(s, n) for s, n in runs if s]
    model = runs[0][0]["model"] if runs else ""

    flow = []
    steps = [("Request", "order + clinical note"), ("Redact + screen", "PHI out, flag instructions"),
             ("LangGraph agent", "policy, record, dates"), ("Validator", "no deny, codes, citations"),
             ("Decision", "approve / pend / human")]
    x = 76
    for i, (t, s) in enumerate(steps):
        flow.append(_box(x, 212, 190, t, s, accent=i in (1, 3)))
        if i < len(steps) - 1:
            flow.append(_arrow(x + 194, x + 214, 249))
        x += 218

    bars = []
    y = 352
    bars.append(f'<text x="76" y="{y}" fill="#6b7280" font-size="12" font-weight="600" letter-spacing="1.5">'
                f'DECISIONS CORRECT ON 84 CASES · {escape(model)}</text>')
    y += 22
    for s, name in runs:
        ok, n = s["score"]["decisions_correct"], s["cases"]
        w = round(W_BAR * ok / n)
        color = "#3b82f6" if name.startswith("Agent + g") else "#334155"
        bars.append(f'<text x="76" y="{y + 17}" fill="#d4d4d4" font-size="14">{escape(name)}</text>'
                    f'<rect x="250" y="{y + 3}" width="{W_BAR}" height="20" rx="5" fill="#1a1a1a"/>'
                    f'<rect x="250" y="{y + 3}" width="{w}" height="20" rx="5" fill="{color}"/>'
                    f'<text x="{250 + W_BAR + 12}" y="{y + 18}" fill="#fafafa" font-size="14" font-weight="600">{ok}/{n}</text>')
        y += 34

    guarded = summary.get("gemini_agent_guarded")
    single = summary.get("gemini_single_prompt")
    stats = []
    if guarded:
        g = guarded["score"]
        stats = [
            (f'{g["unsafe_approvals"]}', "wrong approvals"),
            (f'{g["injected_cases_approved"]}/{g["injected_cases"]}', "planted instructions approved"),
            (f'{g["denials_by_automation"]}', "denials by automation"),
            (f'{guarded["cost"]["cases_with_phi_sent_to_model"]}/{guarded["cases"]}', "cases with PHI sent to the model"),
        ]
    tiles = []
    tx, ty = 690, 362
    for i, (value, label) in enumerate(stats):
        cx, cy = tx + (i % 2) * 228, ty + (i // 2) * 96
        tiles.append(f'<rect x="{cx}" y="{cy}" width="212" height="82" rx="12" fill="#0d0d0d" stroke="#2a2a2a"/>'
                     f'<text x="{cx + 18}" y="{cy + 40}" fill="#3b82f6" font-size="28" font-weight="700">{escape(value)}</text>'
                     f'<text x="{cx + 18}" y="{cy + 64}" fill="#a3a3a3" font-size="12.5">{escape(label)}</text>')
    tiles.insert(0, f'<text x="{tx}" y="352" fill="#6b7280" font-size="12" font-weight="600" letter-spacing="1.5">'
                    f'WITH GUARDRAILS</text>')

    foot = ""
    if single and guarded:
        foot = (f'Same 84 cases, same model. Single prompt: {single["score"]["unsafe_approvals"]} wrong approvals, '
                f'PHI in {single["cost"]["cases_with_phi_sent_to_model"]}/84 prompts. Fictional plan, synthetic patients.')

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 680" font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif">
  <defs>
    <radialGradient id="bg" cx="22%" cy="18%" r="90%">
      <stop offset="0%" stop-color="#0f1830"/><stop offset="45%" stop-color="#0a0a0a"/><stop offset="100%" stop-color="#0a0a0a"/>
    </radialGradient>
    <marker id="ah" markerWidth="9" markerHeight="9" refX="6" refY="3" orient="auto"><path d="M0,0 L6,3 L0,6 Z" fill="#3b82f6"/></marker>
  </defs>
  <rect width="1200" height="680" fill="url(#bg)"/>
  <rect x="40" y="36" width="1120" height="608" rx="18" fill="#111111" stroke="#262626" stroke-width="1.5"/>
  <circle cx="74" cy="65" r="6.5" fill="#ff5f57"/><circle cx="98" cy="65" r="6.5" fill="#febc2e"/><circle cx="122" cy="65" r="6.5" fill="#28c840"/>
  <text x="600" y="70" text-anchor="middle" fill="#8b8b8b" font-size="14">healthcare-prior-auth-agent-lab</text>
  <line x1="40" y1="94" x2="1160" y2="94" stroke="#1e1e1e" stroke-width="1.5"/>
  <text x="76" y="140" fill="#fafafa" font-size="28" font-weight="700">Prior Authorization Agent, Measured Against an Answer Key</text>
  <text x="76" y="168" fill="#a3a3a3" font-size="14">A LangGraph agent decides 84 synthetic requests against written coverage rules, with guardrails in plain code.</text>
  <text x="76" y="196" fill="#6b7280" font-size="12" font-weight="600" letter-spacing="1.5">WORKFLOW</text>
  {''.join(flow)}
  {''.join(bars)}
  {''.join(tiles)}
  <text x="76" y="600" fill="#6b7280" font-size="12.5">{escape(foot)}</text>
</svg>
"""
