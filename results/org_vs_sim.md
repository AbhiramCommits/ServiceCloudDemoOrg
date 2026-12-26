# Org vs sim/ comparison

207 requests were loaded into the org and triaged there. 207 got the score, band, deadline, status and order that `sim/` computes. The tables show the seven named cases.

## Priority routing

| Case | Email | Channel | Topic | Org score | Sim score | Org band | Sim band | Org SLA | Sim SLA | Match |
|---|---|---|---|---|---|---|---|---|---|---|
| REQ-1 | alice@demo.example | Phone | Warranty | 85 | 85 | Critical | Critical | 15m | 15m | yes |
| REQ-2 | bob@demo.example | Chat | Return | 65 | 65 | High | High | 60m | 60m | yes |
| REQ-3 | carol@demo.example | Web | Shipping | 40 | 40 | Medium | Medium | 180m | 180m | yes |
| REQ-4 | dave@demo.example | Email | Sizing | 20 | 20 | Low | Low | 480m | 480m | yes |
| REQ-5 | erin@demo.example | Email | Other | 13 | 13 | Minimal | Minimal | 1440m | 1440m | yes |
| REQ-6 | alice@demo.example | Email | Order Status | 60 | 60 | High | High | 60m | 60m | yes |
| REQ-7 | bob@demo.example | Phone | Store Hours | 50 | 50 | High | High | 60m | 60m | yes |

## Warranty eligibility

| Check | Expected | Org | Sim | Match | Org message | Sim message |
|---|---|---|---|---|---|---|
| CheckWarranty:alice | True | True | True | yes | Order ORD-ALICE: Good news - this purchase is still under warranty through 6/1/2026. We can start a warranty claim for you. | Good news - this purchase is still under warranty through 2026-06-01. We can start a warranty claim for you. |
| CheckWarranty:bob | True | True | True | yes | Order ORD-BOB: Good news - this purchase is still under warranty through 1/15/2026. We can start a warranty claim for you. | Good news - this purchase is still under warranty through 2026-01-15. We can start a warranty claim for you. |
| CheckWarranty:carol | False | False | False | yes | Order ORD-CAROL: Your warranty window has ended. We can still help - here is our out-of-warranty repair option. | Your warranty window has ended. We can still help - here is our out-of-warranty repair option. |

### Dates

| Ordered | Months | Asked | Apex | Flow | Sim | Match |
|---|---|---|---|---|---|---|
| 2025-01-15 | 12 | 2026-01-15 | True | True | True | yes |
| 2025-01-15 | 12 | 2026-01-16 | False | False | False | yes |
| 2024-01-15 | 12 | 2026-01-15 | False | False | False | yes |
| 2024-02-29 | 12 | 2025-02-28 | True | True | True | yes |
| 2024-02-29 | 12 | 2025-03-01 | False | False | False | yes |
| 2025-01-31 | 1 | 2025-02-28 | True | True | True | yes |
| 2025-01-31 | 1 | 2025-03-01 | False | False | False | yes |
| 2025-02-28 | 1 | 2025-03-28 | True | True | True | yes |
| 2025-02-28 | 1 | 2025-03-30 | False | False | False | yes |

## Deflection

| Case | Topic | Utterance | Sim intent | Org deflected | Sim deflected | Same |
|---|---|---|---|---|---|---|
| REQ-1 | Warranty | where is my order | Order Status | True | True | yes |
| REQ-2 | Return | i want to return an item | Return | True | True | yes |
| REQ-3 | Shipping | how long does shipping take | Shipping | True | True | yes |
| REQ-4 | Sizing | what size should i order | Sizing | True | True | yes |
| REQ-5 | Other | something else entirely | escalate | False | False | yes |
| REQ-6 | Order Status | where is my order | Order Status | True | True | yes |
| REQ-7 | Store Hours | what are your store hours | Store Hours | True | True | yes |

## Differences

- No behavioural differences in score, band, SLA, warranty verdicts or deflection decisions.

### Content (same decision, different text)

- 4 cases answer with different wording. Cause: the org reads seeded `Deflection_Article__c` bodies, while sim/ uses its hard-coded `POLICY_TEXTS`; order-status text also differs (org returns the order Id + date, sim returns status prose).
- The org has no intent classifier or confidence threshold: the agent/action is chosen before Apex runs, so sim/'s `classify()` and 0.55 threshold have no org counterpart.
- The org trigger recomputes `SLA_Due__c` on insert and on triage-input updates; sim/ computes SLA per request at scoring time and has no update path.
- Agent assignment: `PriorityRouter.assignOwner` exists in Apex but nothing calls it in the org; sim/ assigns all 12 agents. Seeded org rows are owned by the deploying user.
