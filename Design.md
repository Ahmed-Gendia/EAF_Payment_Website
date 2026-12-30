# EAF | SRS and implementation baseline

Stakeholder-specification.txt is the normative stakeholder specification. Section numbers below are trace identifiers. Target acceptance is distinct from delivered coverage. See README for gaps.

|Phase / sections|Actor, preconditions and acceptance test|
|---|---|
|1 • 1–4,18–19,23–25|Independent portal sessions. Reject staff without MFA and every unauthorized object read or mutation. Audit denials without credentials.|
|2 • 5,10–11|Secretariat verifies authority before granting tenant membership. Season manager controls three windows in Cairo. Fee manager changes exactly four prices with no retroactive effect.|
|3 • 6–9,12|Owner or active tenant submits one atomic basket of validated athletes. Block duplicates. Preserve UUID and aliases. Allocate at approval only, including collision 12.|
|4 • 13–14|Bank reconciliation and document review proceed independently. Reject finalization without distinct reviewers, exact EGP, receipt and reviewed identity including guardian where required.|
|5 • 15–17,20|Deliver only issued cards. Separate custody events. Change affiliation only by recorded decision. Notify affected accounts.|
|6 • 21–22|Reconcile reports against immutable items. Count a transfer of funds once per batch and exclude unverified claims from revenue.|
|7 • 26–29|Rehearse rollback and isolation at 45k historical and 5k current. Require DPO, security, finance and EAF signoff before live use.|

## Architecture and API plan
Two same-origin web applications on distinct hosts, shared relational service layer. Server-rendered HTML and session-authenticated /api/v1/ endpoints with CSRF on writes. Use Django auth, ORM, migrations and permission groups to reduce custom security code. Local SQLite for synthetic work, PostgreSQL for row locks in staging. Keep keys outside database. Private encrypted blobs behind authorization. Future timing, competition, ranking and coach services must consume versioned approved registration projections keyed by UUID and season with scoped service identities. No direct DB access or national IDs in results. Add SMS via notification outbox.

```mermaid
erDiagram
 Organization ||--o{ User : authorizes
 Organization o|--o{ Athlete : current
 Athlete ||--o{ Identifier : preserves
 Athlete ||--o{ Transfer : changes
 User ||--o{ Batch : submits
 Season ||--o{ Batch : prices
 Batch ||--|{ Item : freezes
 Athlete ||--o{ Item : enters
 Item ||--o{ Document : requires
 Batch ||--o{ Payment : evidence
 Item ||--o| Card : issues
 Shipment o|--o{ Card : includes
 User ||--o{ Event : performs
 User ||--o{ Notice : receives
```

## Target permission matrix
|Principal|Allowed domain|Explicit boundary|
|---|---|---|
|Free|Own single submission, evidence, receipt, card|Never select another owner|
|Organization|Own roster, baskets, transfers out, delivery|Approved active delegation only|
|Secretariat|Authority, identity, document review, corrections, final, card upload|No reconciliation|
|Finance|Evidence, bank verification, receipt|No final decision|
|Cards|Upload, dispatch, confirm|No finance or identity review|
|System administrator|Seasons, prices, staff, grants, audit|Separate named accounts for decisions|
|Analyst|Aggregate reports, export separately granted|No file access implied|

## STRIDE review
Trust boundaries are browser to application, application to database and scanner, and worker to mail relay. Initial risks high unless noted. Owners must record residual risk and evidence.
* Spoofing and elevation — staff phishing, stolen sessions or self-grants. MFA, portal binding, revoke sessions and deny default access. Require hardware keys, dual control of grants and independent negative tests before release.
* Tampering — simultaneous number issuance, stale quotes or evidence reuse. Unique reservations, transactional locks and fixed prices. Finance must test races on staging with bank-specific normalization.
* Repudiation — insiders altering decisions. Record actor, time, object and reason. Operations must stream to append-only independent storage and alert on gaps.
* Disclosure — cross-club reads, minors' documents, exports, logs and backups. Scope before fetch, encrypt, restrict downloads, test post-transfer access. DPO approves retention and access logs.
* Denial of service — image bombs and oversized batches. Bound input, isolate scanner, enforce edge limits, load test and monitor queue latency.

Verification target [ASVS 5.0](https://asvs.owasp.org/downloads/) L2 plus L3 for staff authentication, key custody and audit. Require control-by-control evidence. Legal baseline for counsel review is Law 151/2020 and implementing regulations. Verify current [PDPC](https://www.pdpc.gov.eg/) guidance and [Ministry interview](https://mcit.gov.eg/Upcont/MediaCenter/MCIT%20in%20Press928202600Interview_with_Advisor_to_ICT_Minister_on_Personal_Data_Protection_24092026.pdf) before processing.

