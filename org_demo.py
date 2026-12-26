"""Run the support flow in a Salesforce org and save what the org did.

    python org_demo.py seed   --org <alias>    delete old demo rows, then load orders, articles and requests
    python org_demo.py export --org <alias>    run the actions and the warranty Flow, then save results/org_*.json
    python org_demo.py reports --org <alias>   run every query in docs/soql-reports.md
    python org_demo.py clean  --org <alias>    delete the demo rows

The org needs the metadata and the Support_Agent permission set (see README). Only rows with an
@demo.example or @example.com email, and articles whose title starts with "Demo:", are touched.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import subprocess
import tempfile
from pathlib import Path

from compare_org_sim import AS_OF, CASES, ORDERS, RESULTS, WARRANTY_DATES
from sim.assistant import POLICY_TEXTS

DATA = Path(__file__).resolve().parent / "data"
SAMPLE = 200  # requests; a Developer Edition holds about 2,500 rows in total


def sf(*args: str) -> dict:
    out = subprocess.run(["sf", *args, "--json"], capture_output=True, text=True).stdout
    data = json.loads(out)
    if data.get("status"):
        raise SystemExit(f"sf {args[0]} {args[1]}: {data.get('message')}")
    return data["result"]


def query(org: str, soql: str) -> list[dict]:
    rows = sf("data", "query", "-o", org, "-q", soql)["records"]
    return [{k: v for k, v in row.items() if k != "attributes"} for row in rows]


def apex(org: str, code: str) -> list[dict]:
    """Run anonymous Apex and return what it logged as ``OUT|<json>``."""
    with tempfile.NamedTemporaryFile("w", suffix=".apex") as f:
        f.write(code)
        f.flush()
        result = sf("apex", "run", "-o", org, "-f", f.name)
    if not result["success"]:
        raise SystemExit(result.get("compileProblem") or result.get("exceptionMessage"))
    return [json.loads(m) for m in re.findall(r"DEBUG\|OUT\|(.*)", html.unescape(result["logs"]))]


def load(org: str, sobject: str, rows: list[dict]) -> None:
    """Insert rows with the REST tree API, 200 at a time (its limit)."""
    for start in range(0, len(rows), 200):
        records = [{"attributes": {"type": sobject, "referenceId": f"r{i}"}, **row}
                   for i, row in enumerate(rows[start:start + 200])]
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump({"records": records}, f)
            f.flush()
            sf("data", "import", "tree", "-o", org, "-f", f.name)
    print(sobject, len(rows), "loaded")


def order_row(o: dict) -> dict:
    return {
        "Name": o["order_id"], "Customer_Email__c": o["customer_email"], "Order_Date__c": o["order_date"],
        "Amount__c": o["amount"], "Product_Family__c": o["product_family"],
        "Warranty_Months__c": o["warranty_months"], "Lifetime_Value__c": o["lifetime_value"],
    }


def clean(org: str) -> None:
    where = "WHERE Customer_Email__c LIKE '%@demo.example' OR Customer_Email__c LIKE '%@example.com'"
    apex(org, f"""
        delete [SELECT Id FROM Support_Request__c {where}];
        delete [SELECT Id FROM Order_Record__c {where}];
        delete [SELECT Id FROM Deflection_Article__c WHERE Title__c LIKE 'Demo:%'];
    """)


def seed(org: str) -> None:
    clean(org)
    with open(DATA / "requests_baseline.csv") as f:
        requests = list(csv.DictReader(f))[:SAMPLE]
    emails = {r["customer_email"] for r in requests}
    with open(DATA / "orders.csv") as f:
        orders = [o for o in csv.DictReader(f) if o["customer_email"] in emails]
    orders += [o for rows in ORDERS.values() for o in rows]
    load(org, "Order_Record__c", [order_row(o) for o in orders])
    load(org, "Deflection_Article__c", [
        {"Name": t, "Title__c": f"Demo: {t}", "Topic__c": t, "Body__c": POLICY_TEXTS[t], "Helpful_Count__c": 1, "Views__c": 1}
        for t in POLICY_TEXTS])
    load(org, "Support_Request__c", [
        {"Name": f"{t}, {e.split('@')[0]}", "Customer_Email__c": e, "Channel__c": c, "Topic__c": t, "Status__c": "New"}
        for _, e, _, c, t, _, _, _ in CASES
    ] + [
        {"Name": f"{r['topic']}, {r['customer_email'].split('@')[0]}", "Customer_Email__c": r["customer_email"], "Channel__c": r["channel"], "Topic__c": r["topic"], "Status__c": "New"}
        for r in requests])


def export(org: str) -> None:
    fields = ("Request_Number__c, Customer_Email__c, Channel__c, Topic__c, Status__c, Priority_Score__c, Priority__c, "
              "SLA_Due__c, CreatedDate, Related_Order__r.Customer_Email__c, Related_Order__r.Lifetime_Value__c")
    rows = query(org, f"SELECT {fields} FROM Support_Request__c WHERE Customer_Email__c LIKE '%@demo.example' "
                      "OR Customer_Email__c LIKE '%@example.com' ORDER BY Request_Number__c")
    for row in rows:
        order = row.pop("Related_Order__r") or {}
        row["Related_Order_Email"] = order.get("Customer_Email__c")
        row["Related_Order_LTV"] = order.get("Lifetime_Value__c")
    (RESULTS / "org_requests.json").write_text(json.dumps(rows, indent=1) + "\n")

    people = ["alice", "bob", "carol", "dave", "erin"]
    calls = [("CheckOrderStatus", people), ("CheckWarranty", people), ("StartReturn", ["bob"]),
             ("GetSizingGuide", ["dave"]), ("GetShippingPolicy", ["carol"]), ("GetStoreHours", ["bob"])]
    day = f"Date.newInstance({AS_OF.year},{AS_OF.month},{AS_OF.day})"
    code = ["DeflectionAgentActions.AgentRequest q; DeflectionAgentActions.AgentResponse a;"]
    for action, names in calls:
        for name in names:
            code.append(
                "q = new DeflectionAgentActions.AgentRequest();"
                f"q.customerEmail='{name}@demo.example'; q.requestDate={day};"
                f"a = {action}Action.run(new List<DeflectionAgentActions.AgentRequest>{{q}})[0];"
                "System.debug('OUT|' + JSON.serialize(new Map<String,Object>{"
                f"'label'=>'{action}:{name}','deflected'=>a.deflected,'message'=>a.message}}));")
    responses = apex(org, "\n".join(code))

    code = []
    for key, (ordered, months, asked) in WARRANTY_DATES.items():
        code.append(
            "{ Map<String,Object> p = new Map<String,Object>{"
            f"'varOrderDate'=>Date.valueOf('{ordered}'),'varWarrantyMonths'=>{months},'varRequestDate'=>Date.valueOf('{asked}')}};"
            "Flow.Interview f = Flow.Interview.createInterview('Warranty_Eligibility_Check', p); f.start();"
            f"System.debug('OUT|' + JSON.serialize(new Map<String,Object>{{'key'=>'{key}',"
            "'flow'=>f.getVariableValue('varIsUnderWarranty'),"
            f"'apex'=>WarrantyService.isUnderWarranty(Date.valueOf('{ordered}'),{months},Date.valueOf('{asked}'))}})); }}")
    verdicts = apex(org, "\n".join(code))
    (RESULTS / "org_deflection.json").write_text(json.dumps({
        "responses": responses,
        "warrantyChecks": {v["key"]: v["apex"] for v in verdicts},
        "warrantyFlow": {v["key"]: v["flow"] for v in verdicts}}, indent=1) + "\n")
    print(len(rows), "requests,", len(responses), "action answers,", len(verdicts), "warranty checks saved")


def reports(org: str) -> None:
    text = (DATA.parent / "docs" / "soql-reports.md").read_text()
    for title, body in re.findall(r"## (\d\. .+?)\n.*?```sql\n(.*?)```", text, re.S):
        print(title)
        for row in query(org, body):
            print("  ", row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["seed", "export", "reports", "clean"])
    parser.add_argument("--org", required=True)
    args = parser.parse_args()
    {"seed": seed, "export": export, "reports": reports, "clean": clean}[args.step](args.org)
