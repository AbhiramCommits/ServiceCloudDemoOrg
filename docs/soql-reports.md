# SOQL Reports — Northwind Outfitters Support Console

Five named queries behind the leadership view and the agent console. Each one is written against the
metadata in `force-app/main/default/objects/` and answers a question Dana (VP CX) could not answer
during discovery. Run them in the Developer Console, or all at once with
`python org_demo.py reports --org <alias>`.

---

## 1. Backlog by priority (P2, P4)

**Business question:** *How much work is open right now, and is the high-value work moving?*
Groups the open backlog by priority band and counts breaches, so leadership can see whether
priority-1 work is actually being worked.

```sql
SELECT Priority__c, Escalated__c, COUNT(Id) requests, MIN(CreatedDate) oldest
FROM Support_Request__c
WHERE Status__c != 'Resolved'
GROUP BY Priority__c, Escalated__c
ORDER BY Priority__c, Escalated__c
```

---

## 2. First-response-time cohort (P2, P4)

**Business question:** *Are we hitting our first-response target, and where is the tail?*
Reports the mean and the slowest response per priority, so a slow group cannot hide inside a healthy
average.

```sql
SELECT Priority__c, COUNT(Id) responses, AVG(First_Response_Minutes__c) meanMinutes,
       MAX(First_Response_Minutes__c) slowestMinutes
FROM Support_Request__c
WHERE First_Response_At__c != null AND CreatedDate = LAST_N_DAYS:30
GROUP BY Priority__c
ORDER BY Priority__c
```

> SOQL cannot subtract two dates, so the query uses the formula field `First_Response_Minutes__c`.
> The 90th percentile comes from `SupportMetricsService.firstResponseTime()`, as SOQL has no percentiles.

---

## 3. Deflection by topic (P3)

**Business question:** *Which of the six recurring questions are we actually deflecting, and which
articles are earning their keep?*
Counts answered-without-an-agent and other requests per topic. SOQL has no conditional sums, so each topic
has one row for each.

```sql
SELECT Topic__c, Deflected__c, COUNT(Id) requests
FROM Support_Request__c
WHERE CreatedDate = THIS_MONTH
GROUP BY Topic__c, Deflected__c
ORDER BY Topic__c, Deflected__c
```

---

## 4. SLA breaches by agent (P2, P4)

**Business question:** *Who is carrying breached work, and is load balanced fairly?*
Late requests per owner, so the team lead can see whether the routing is distributing risk evenly.

```sql
SELECT OwnerId, COUNT(Id) lateRequests
FROM Support_Request__c
WHERE Escalated__c = true AND CreatedDate = LAST_N_DAYS:30
GROUP BY OwnerId
ORDER BY COUNT(Id) DESC
```

---

## 5. Warranty claims by product family (P5)

**Business question:** *Which product families generate entitlement questions, and how many are
still covered?*
Joins requests to their related order to break volume down by product family.

```sql
SELECT Related_Order__r.Product_Family__c family, COUNT(Id) requests
FROM Support_Request__c
WHERE Topic__c = 'Warranty' AND CreatedDate = LAST_N_DAYS:90
GROUP BY Related_Order__r.Product_Family__c
ORDER BY COUNT(Id) DESC
```

> The authoritative in-org eligibility verdict comes from `WarrantyService.checkEntitlement()`
> (`Warranty_Months__c` vs `Order_Date__c`), not from this aggregate. This query is the report view.

---

The simulator computes the matching figures in `sim/metrics.py`. The before/after numbers in `results/` come from
there, not from these queries.
