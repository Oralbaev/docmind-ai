# Security Training Workshops

These are proposed sessions for the DocMind AI team. The facilitator uses synthetic accounts, sample documents, and prepared records. Both sessions can run from this document and a shared worksheet. The plans and templates are preparation material. Attendance, scores, and follow-up actions are recorded after delivery.

## 1. Secure Software Development Workshop

**Duration.** 120 minutes. Run at onboarding for developers and QA, and annually for the product team.

**Participants.** AppSec Lead facilitates. Backend and frontend developers, QA and Platform work in pairs. The Engineering Lead reviews the release decisions. The Product Lead may join the final review.

**Objectives.**

- Trace identity and document data from the browser through the API, PostgreSQL and Gemini.
- Translate user isolation, input validation, and provider handling into acceptance criteria.
- Interpret scanner reports and make a release decision using the proposed policy.

**Preparation.** Provide the system map, the authentication, data protection, secure development, and vulnerability policies, and the repository sources for the flagged components. Prepare two synthetic accounts, A and B, each with a document containing a distinct marker. Use read-only review, mock provider responses, and the cases below. [System map](application-inventory.md) · [Policies](security-policies.md) · [Document routes](../../app/routers/documents.py) · [Vector search](../../app/services/vector_search.py) · [Agent nodes](../../app/agent/nodes.py)

| Time | Topic and practical task | Evidence produced |
| --- | --- | --- |
| 00–10 min | Walk through a synthetic document upload and question. Mark the browser, application, database and provider boundaries | Annotated data flow |
| 10–30 min | Identify risks from missing owner filters, untrusted files and source text, and unnecessary Gemini inputs. Assign a control and owner to each | Three risk and control pairs |
| 30–60 min | Review the existing owner checks. Write a test matrix for account A, account B, and an unauthenticated request. Cover listing, status, deletion, search, and both RAG modes | Test cases with expected results and data fixtures |
| 60–85 min | Write boundary checks for invalid file signatures and the 10 MiB limit. Review an unavailable agent grounding check and decide the desired customer response using a mock provider | Upload checks and a RAG failure acceptance criterion |
| 85–105 min | Triage two synthetic scan cards and decide whether the proposed release can proceed. Identify which workflow produces each type of evidence | Release decision and finding tickets |
| 105–120 min | Pairs present their decisions. The facilitator scores each worksheet and records follow-up owners | Rubric and action list |

**Practice cards and expected observations.**

- **Ownership check.** Account A can list and read its document. An unauthenticated protected request receives `401`. A request for the other account's document status or deletion receives `404`, and the document remains intact. Search and both RAG modes must exclude account B's marker for account A.
- **Upload and AI check.** An unsupported extension or mismatched content receives `415`. An oversized file receives `413`. Compare the current behavior when the grounding checker is unavailable with the proposed failure requirement. Specify a user-visible fallback, expected source handling, and a regression check with a stubbed model.
- **Release check.** Card A reports a confirmed High issue in a shipped parsing dependency. Card B reports a Medium issue in a dev-only package. The team identifies affected scope and owners, assigns due dates using the policy, and records whether release is blocked by applicable checks or needs an approved exception. All findings are fictional.

**Expected outputs.** One data-flow worksheet, one cross-account and input-validation test matrix, and one release decision with assigned findings per pair. The Engineering Lead collects one improvement to add to the team's review checklist.

**Evaluation.** Award up to 2 points in each area, for a total of 10. Score 2 for complete, 1 for partial and 0 for missing. A passing score is 8. Cross-account isolation and Restricted data handling each require 2 points.

| Area | Full-credit criterion |
| --- | --- |
| Cross-account isolation | Protects object operations and excludes the other account's content from search and both RAG modes |
| Restricted data handling | Identifies Gemini as an external recipient, maps its intended inputs, and excludes secrets and real customer records from the exercise |
| Upload and model failure | Specifies expected rejection outcomes and a testable response to unavailable grounding |
| Dependency triage | Identifies release impact and assigns owners and policy-based deadlines |
| Review quality | Cites current control evidence and records a concrete improvement with an owner |

## 2. Incident Response Tabletop Exercise

**Duration.** 90 minutes. Run twice a year under the proposed incident response policy.

**Participants.** AppSec Lead facilitates and keeps time. The Incident Commander owns decisions, Platform reads telemetry and proposes containment, Engineering scopes and verifies the application issue, and Customer Support drafts messages for Product Lead approval. A scribe records actions and times. Roles may be combined in a small team.

**Objectives.**

- Classify changing evidence and assign authority for containment and customer communication.
- Preserve useful evidence from a short-retention, single-host stack.
- Set criteria for safe return to service and track corrective actions.

**Scenario.** A customer reports a document passage they do not recognize in an agent response. At roughly the same time, the dashboard shows rising login failures and WAF blocks. The exercise covers the possibility of cross-customer exposure and requires the team to decide which signals are related. All evidence is simulated. The tabletop is discussion-only.

**Preparation.** Print or share the injects below, a blank timeline, and the policy severity definitions. The facilitator reveals one inject at a time. Keep elapsed exercise time for grading and UTC timestamps for the mock incident record. [Response policy](security-policies.md#8-incident-response) · [System map](application-inventory.md) · [Runtime dashboard](../../monitoring/grafana/dashboards/docmind-runtime.json)

| Time | Facilitator inject | Team task and expected decision |
| --- | --- | --- |
| 00–10 min | Briefing. Grafana is reachable through the host. Loki telemetry is short-lived and the API log records route and status | Assign roles and start an incident record. Identify which data sources are available |
| 10–25 min | Synthetic dashboard shows login `401` responses rising from 3 to 45 per five minutes. WAF events show 12 blocks. No user impact has been reported yet | Triage as suspected abuse and record an acknowledgement, severity and owner. Save a time-bounded summary of dashboard and WAF evidence |
| 25–40 min | Support provides a redacted report from account A. The answer contains the unique marker attributed to account B. The customer supplied the response timestamp | Escalate to SEV-1 on credible exposure. Assign the Incident Commander, protect the supplied evidence, and identify potentially affected routes and release versions |
| 40–60 min | QA provides a fictional regression result showing that agent answers could contain the other account's sources after the latest release. The relevant API log has status and route only | Propose suspending the affected route or rolling back to an approved release. Preserve time windows, component logs, release identity, and evidence about which modes are in scope. Draft a customer holding statement for Product approval |
| 60–75 min | A candidate rollback is ready. The monitoring stack is healthy. The team has no evidence of a signing key compromise | Define rollback approval and checks for owner isolation, both RAG modes, readiness, and telemetry. Decide whether rollback alone is sufficient and whether any data restore or key rotation is justified |
| 75–90 min | Debrief. The facilitator asks which decisions would change if the VM and all local logs became unavailable | Run a short after-action review. Record the highest-impact observability, containment, and recovery improvements with an owner and due date |

**Facilitator notes.** Login errors and WAF blocks provide timing and request patterns. Investigate the reported disclosure independently until evidence links the events. WAF events can carry generated request IDs. The API completion event omits request ID and user identity, so exact API-to-WAF or user attribution requires additional evidence. Preserve relevant time windows, configuration and release identity, and use a restricted case record for customer-submitted evidence. [API event fields](../../app/core/observability.py) · [WAF event format](../../waf/default.conf.template) · [Telemetry filtering](../../monitoring/alloy/config.alloy)

**Expected outputs.** An incident timeline with observations and hypotheses, a severity and containment decision log, an evidence list with access owners, a draft customer update, a recovery checklist, and corrective actions. The customer update should state known impact, the current action, and the next update time. The Incident Commander tracks the actions through closure.

**Evaluation.** Score each criterion as met or missed. Passing requires four of five, including severity and containment. Measure from the relevant inject within declared coverage.

| Criterion | Pass condition |
| --- | --- |
| Severity and timing | Acknowledges and escalates the credible disclosure to SEV-1 within 15 simulated minutes of the support report |
| Containment and evidence | Selects a reversible containment action with an owner, preserves relevant evidence safely, and records correlation limits |
| Communication | Drafts an accurate holding statement, names the approver, and records the next update time |
| Recovery | Requires successful owner isolation and readiness checks before reopening access and explains the restore and rotation decisions |
| Follow-up | Records at least two corrective actions with owners and due dates |
