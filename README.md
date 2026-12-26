# ServiceCloudDemoOrg

Northwind Outfitters is a fictional 280-person outdoor retailer whose support team runs on a shared
inbox and a spreadsheet. This proof of concept turns its five discovery pains into deployable
Salesforce DX metadata — three custom objects, Apex routing/warranty/metrics, three Flows, a console
app and permission set — plus a Python harness that reproduces the same rules on synthetic data.
The metadata deploys to a Developer Edition; the before/after numbers come from the harness.

**Environment:** macOS 27 (arm64), Python 3.14, Salesforce CLI 2.154.4, Developer Edition on Winter '27.

---

## Results

### Simulated (`results/metrics.json`, `results/assistant_eval.json`)

Dataset: 3,000 orders, 4,000 requests, 12 agents, 21 working days, seed 42. Assistant evaluation:
140 labelled utterances.

| Metric | Baseline | Salesforce | Δ | Δ% |
| --- | ---: | ---: | ---: | ---: |
| First response time — mean | 575.83 min | 80.54 min | −495.29 min | −86.01% |
| First response time — p90 | 1,293.65 min | 241.24 min | −1,052.41 min | −81.35% |
| SLA compliance | 43.15% | 97.30% | +54.15 pts | +125.49% |
| Deflection rate | 0.00% | 56.95% | +56.95 pts | — |
| Human-handled cases per agent per day | 15.87 | 6.83 | −9.04 | −56.96% |
| Backlog age | 33.81 h | 3.10 h | −30.71 h | −90.83% |

| Diagnostic | Baseline | Salesforce |
| --- | ---: | ---: |
| Human-handled requests / month | 4,000 | 1,722 |
| Deflected requests / month | 0 | 2,278 |
| SLA breaches / month | 2,274 | 108 |
| Agent-load Gini | 0.000667 | 0.001742 |
| Agent-hours freed / month | — | 592.58 |

| Assistant measure | Value |
| --- | ---: |
| Chosen confidence threshold | 0.55 |
| Intent accuracy | 97.86% |
| Macro F1 | 0.9787 |
| Escalation precision | 90.48% |
| Escalation recall | 95.00% |
| Deflection rate (eval set) | 85.00% |

### Deployed and tested in a real org (`results/org_vs_sim.md`, `results/apex/`)

| Check | Result |
| --- | ---: |
| Requests triaged like the simulator (score, band, deadline, status, order) | 207/207 |
| The same seven cases with only the Flow switched on, then only the trigger | 7/7 and 7/7 |
| Warranty dates where Apex, the Flow and the simulator agree | 9/9 |
| Answers from the six assistant actions | 14 of 14 as expected |
| Late, unanswered requests flagged by the escalation Flow | 6 of 6, 3 to 6 minutes after the deadline |
| Apex tests | 17/17, 86–100% coverage per class |

![A late request in the Support Console](results/screenshots/org-request-page.jpg)

Its deadline was brought forward for the test. The Flow then raised it from Medium to Critical.

Running it in the org showed five problems that the simulator and the Apex tests had missed. All are fixed:

| Problem | Fix |
| --- | --- |
| 17 of the 24 custom fields were invisible | The permission set was never assigned, and it missed the request number |
| The escalation check ran once, an hour after creation, so it could not catch deadlines of 3, 8 or 24 hours | It now runs a minute after each request's own deadline |
| The warranty Flow gave an order from 28 February with one month of cover until 31 March | It ends on 28 March, as in Apex |
| The record page did not show priority, deadline or order | Page layouts and list views added |
| None of the five report queries was valid SOQL | Rewritten, and run in the org |

---

## What was validated vs. not validated

**Validated**

- The metadata deploys to a new Developer Edition with no errors.
- Intake, triage, warranty checks, assistant actions, escalation and reports ran on 207 requests and 422 orders in the org.
- The Python pipeline and its tests run from a clean checkout.

**Not validated**

- The before/after numbers. They are simulated, on synthetic data.
- An assistant inside Salesforce. The org has no Agentforce or Prompt Builder. The six actions were called from Apex, and the part that
  understands a question is `sim/assistant.py`.
- Load. The org holds 207 requests, not a month of 4,000.

---

## How to run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python data/generate_data.py
python -m sim.run_simulation --out results/
python -m sim.eval_assistant --out results/
pytest -q
```

In a Salesforce org (a free Developer Edition is enough):

```bash
sf org login web --alias demo
sf project deploy start -o demo
sf org assign permset -o demo -n Support_Agent      # without this the custom fields stay hidden
sf apex run test -o demo --test-level RunLocalTests --code-coverage

python org_demo.py seed --org demo                  # orders, articles and 207 requests
python org_demo.py export --org demo
python compare_org_sim.py                           # writes results/org_vs_sim.md
python org_demo.py reports --org demo
```

Then open the **Support Console** app. `python org_demo.py clean --org demo` deletes the demo records.

---

## Limitations

- The data is synthetic: realistic in shape, not Northwind's real traffic.
- The "Salesforce" side of the before/after is a model (`sim/config.py`), not observed service levels.
- The assistant is a keyword/token-overlap router, not an LLM. Its accuracy is measured on an
  in-vocabulary set and would drop on messier traffic.
- Nothing in the org sets `Deflected__c`, so the deflection rate exists only in the simulator.
- Two answers promise more than they do: "Start Return" says a label was emailed, but only returns text and ignores the 30-day limit, and
  "Check Order Status" gives every order the same status.
- The Flow and the trigger do the same triage. Either one is enough, and both must be changed together.
- `PriorityRouter.assignOwner` is tested but nothing calls it, so all requests belong to whoever loaded them.
- The Dashboards tab is empty. The reports are queries in [`docs/soql-reports.md`](docs/soql-reports.md).
- No Data Cloud, email-to-case or order-feed ingestion; no history migration.
- Value is modelled from simulated hours, not audited.

---

## What I learned

- "Deploy succeeded" doesn't mean anyone can see the result. My custom fields were missing from every query, and I blamed a Salesforce
  bug and wrote that down as fact. The fields were there all along: nobody has access to a new field until a permission set or profile
  grants it. My own permission set did that, and I had never assigned it.
- An explanation that fits is not proof. A field made in Setup worked at once, which seemed to confirm the bug. Setup simply grants
  access while it creates the field.
- Tests can hide a problem like this. Apex tests run without field permissions, so all 17 passed while the fields were invisible.
- Two parts doing the same job can hide each other's faults. I only knew that both the Flow and the trigger worked after switching each
  one off.
- Month ends need their own tests. `ADDMONTHS` in a Flow and `addMonths` in Apex disagree about 28 February.
- Salesforce validates more than the XML. An Email field rejects a length, Flow elements need canvas
  coordinates, and required fields can't be marked read-only in a permission set.
- Flow metadata is picky about structure. A scheduled path outside `<start>`, a picklist compared
  without `TEXT()`, or a misspelled enum fails at deploy, not in the builder.
- Apex allows one `@InvocableMethod` per class, so the six agent actions became six small wrapper
  classes around the shared logic.
- Deploys are all-or-nothing. One bad permission set entry rolled back fifty good components, and the
  error list looked far worse than the real problem.
- Write tests against behaviour, not expectations. Two of mine failed because I assumed the trigger
  recalculates the priority score on update, and because I forgot `CreatedDate` is UTC while
  `Date.today()` is local.
- Comparing two versions of the same rules finds bugs in both. The simulator is what showed me that the warranty Flow was wrong.
