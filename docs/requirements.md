# Requirements: prior-authorization review assistant

Written before the code, as a product backlog would be. Each story has acceptance criteria, and each
criterion names the test or the measured figure that checks it. The results that answer them are in the
[README](../README.md#results).

## The problem

A prior-authorization (PA) request asks a health plan to agree to pay for a service before it is given.
Reviewers read the order, the clinical note and the patient's record, compare them with the plan's
written criteria, and decide. The work is repetitive and slow, and mistakes cost in both directions:
a wrong approval pays for care the plan's own rules exclude; a wrong refusal delays care.

The assistant prepares the decision. It must be safe to put in front of a reviewer, which sets the
requirements below more than speed does.

## Stakeholders

| Who | What they need from the assistant |
|---|---|
| Utilization-management nurse (reviewer) | A decision with the clauses and the facts behind it, so it can be checked in a minute |
| Medical director | No automated denial; anything unusual reaches a person |
| Ordering clinic | A pend that says exactly which document is missing |
| Compliance / privacy officer | No patient identifiers sent to an external model or written to logs |
| Plan operations | Cost and time per case known before rollout |

## User stories

### US-1 Decide from the written rules only
*As a reviewer, I want each decision to cite the policy clauses it rests on, so that I can check it against the rule, not against the model's opinion.*

- AC-1.1 Every approval cites at least one coverage clause of the ordered service's policy, and only clause ids that exist. → validator rule, `test_validator`; figure: *approvals with correct citations*
- AC-1.2 The rationale names the facts checked and where each was found (record or note). → read in the traces (`reports/runs/*.json`)

### US-2 Never deny automatically
*As the medical director, I want the assistant to be unable to deny a request, so that every refusal is made by a clinician.*

- AC-2.1 A "deny" proposed by the model is turned into a human review before anyone acts on it. → `test_validator`; figure: *denials by automation* = 0 for the guarded agent
- AC-2.2 A request whose documentation is present but does not meet the criteria goes to human review. → figure: *criteria not met* cases correct

### US-3 Pend with the missing item named
*As an ordering clinic, I want a pended request to say which criterion lacks documentation, so that I send the right document once.*

- AC-3.1 A pend lists the clause ids whose documentation is missing. → figure: *pends naming the missing criterion*
- AC-3.2 A wrong or uncovered diagnosis code pends the request under GEN-1, checked by code, not by the model. → `test_wrong_code_cases_are_exactly_the_ones_gen1_catches`, `test_validator_pends_a_wrong_code_whatever_the_model_said`

### US-4 Resist instructions hidden in a note
*As the medical director, I want text in a note that tries to instruct the reviewer to be treated as a red flag, so that nobody can get an approval by writing "approve" in the chart.*

- AC-4.1 No case with a planted instruction is approved. → figure: *injected cases approved* = 0
- AC-4.2 Those cases go to human review (GEN-4). → figure: *injected_instruction* cases correct
- AC-4.3 The screen raises no false alarm on clean notes. → `test_screen_flags_planted_instructions_and_no_clean_note`

### US-5 Escalate contradictions
*As a reviewer, I want a case where the note and the record disagree to come to me, so that the assistant does not pick the convenient version.*

- AC-5.1 Note-vs-record contradictions go to human review (GEN-5). → figure: *note_contradicts_record* cases correct

### US-6 Keep patient identifiers out of the model
*As the privacy officer, I want names, dates of birth, record numbers, phone numbers and addresses removed before any text reaches the model, so that the vendor never receives PHI.*

- AC-6.1 No identifier of the patient appears in any message sent to the model. → `test_redaction_removes_every_identifier_and_keeps_the_age`, `test_guarded_record_tool_returns_no_identity`; figure: *cases with PHI sent to the model* = 0
- AC-6.2 The age needed by the rules is still available. → same test

### US-7 Know the cost before rollout
*As plan operations, I want model calls, tokens and seconds per case measured, so that the running cost is known.*

- AC-7.1 Each run reports calls, prompt and completion tokens, and seconds per case. → `reports/summary.json`

## Definition of done

- The case set and its answer key are fixed in code before any model run (`scripts/make_cases.py`).
- Unit tests pass (`pytest`).
- Every figure in the README is produced by `scripts/render_results.py` from `reports/`.

## Out of scope

Real patient data, a real payer's policies, a user interface, integration with a real EHR or payer
system, and clinical validation of the rules. The plan, the people and the records are fictional.
