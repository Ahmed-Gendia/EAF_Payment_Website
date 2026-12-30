# Earlier EAF implementation and test report

This is the historical report for migration 0006. See [the current operations release](Operations-release.md) for current counts, configuration and results.

Updated the existing Django application in place. [Manual testing and account guide](Demo-guide.md) describes the prepared installation. This release is for synthetic local use.

## Changes and evidence

|Problem and cause|Implemented behavior|Verification|
|---|---|---|
|A generic upload name and separate template links obscured the registration form.|New registration, the draft and signed-form upload show instructions and a PDF download or missing-configuration notice. Only a Super Administrator may replace the template. Existing files were preserved. Training uses an explicitly marked unofficial form.|Django checked missing configuration, replacement, old-link invalidation, authorization and PDF response. Seeded flow checked the signed-form upload screen.|
|A fixed birth-document baseline applied to adults. Conditional fields could remain from older requirements.|The service evaluates the season's guardian threshold, birth date, stage, document audience, age range, request type and eligible earlier documents. It filters displayed fields and rechecks presence and acceptance on the server. Guardian review stays separate. Optional stage age hints never block submission.|Adult, child, applicant flag tampering, rule changes, reuse, missing documents, minor confirmation and final approval tested.|
|Plain organization entries had no scoped details.|Clickable organizations, nine permission-dependent sections, season selection, operational counts, payments, receipts, cards, delivery, moves, contacts and history. Verified amounts are summed by payment and expected totals by submitted batch.|All nine sections and calculated figures tested, including denied tabs and archived versus active transaction selection.|
|The roster lacked profile navigation and actionable filters.|Search, sex, status, renewal and season filters, pagination, linked rows, current and former numbers, masked identity, scoped photo, documents, registrations, transfers, payments, cards and corrections. Profile edits use existing employee actions. A correction decision alone does not rewrite records.|Owner, employee and both club boundaries tested. Transfer preserved number and past items. Pending coach correction retained verified payment.|
|There was no controlled end-of-affiliation workflow.|A case records requester, club, notes, reason, optional or required evidence, decisions, employee and date. Reviewers can request clarification, refuse with a reason or approve. Paid cases require a different finance reviewer. Unresolved applications must be completed first. Exclusion blocks competing renewal and transfer. Approval ends the current link without deleting or reclassifying the athlete. Notices and audit events are stored.|Submission, missing evidence, unauthorized decisions, clarification, rejection, independent clearance, removal, historical identifiers, retained payments and prior seasons checked. No ordinary athlete delete route or Django Admin delete page.|
|CSS always highlighted the first link.|URL and view determine the active section. The server renders aria-current, native links and visible focus styles in both reading directions.|Django checked the active links. Chrome checked organization and athlete pages, refresh, back, forward and batch navigation.|

## Local data and safety

- Created an encrypted backup of the original SQLite database. Tested migration on a copy before applying it to the existing local database. Integrity and foreign key checks passed. Each of the 28 original registry tables retained its row count. Two new tables were added. Existing organization creation dates and codes remain blank where unknown.
- Migration **registry/0006_profiles_and_cases.py** in the migrations directory adds organization metadata, age bounds, audience, education suggestions, cases, evidence rules, the exclusion permission and a constraint against duplicate open cases. No pending model changes.
- The two training portals share their own sandbox.sqlite3 database. Host checks, distinct training cookies, CSRF middleware, active-organization checks, staff MFA and recent-MFA checks remain in place. Private evidence uses existing encrypted storage and authenticated delivery. Enrollment information is generated locally and encrypted outside source, accessible to the local installation. Do not share the work folder.
- Verified the initial manual generation contains **8 users, 8 athletes, 3 organizations, 2 seasons, 7 batches and 7 transactions**. Four transactions are verified, two pending and one invalid. Eleven marked sample uploads are supplied. Three Club A athletes are initially eligible. The manual data was kept separate from test mutations.
- The launcher copied only the four test prices and guardian threshold from the active local configuration, with fictional defaults for fresh installations without that configuration. Demo reset rotates the private generation after explicit confirmation. It does not remove the previous directory.

## Verification results

|Run|Result|
|---|---|
|Django check and migration drift check|Passed, no issues or pending changes|
|Django test suite on isolated SQLite|34 passed, 0 failed. See [output](Tests.txt).|
|verify_demo.py with a fresh seed and Django HTTP clients|Passed. Repeated seed preserved counts. All eight accounts exercised with actual credentials and staff TOTP. Covered all eleven workflow groups in the guide, including actual uploads, full payments, administrative approval, delivery, corrections, transfer, exclusion and access denials.|
|Headless Chrome and Playwright on a temporary installation|Passed staff MFA, approval, login, empty roster, Arabic ID extraction, sidebar history, persistent batch selections, mobile width and draft creation. Other workflows above used Django clients.|
|Local launcher and controls|Both loopback pages responded 200 with the demo marker. Verified shortcut targets, credential display counts without retaining values, refusal under regular settings and stage mode, cancelled reset and confirmed rotation in disposable storage. Servers stopped after verification.|

An initial assertion confused a historical number with the current number. The test now checks the historical row. The duplicate-renewal test expects the observed HTTP 403. Test launchers wait for a fresh authenticator interval near expiry. Application MFA validation was unchanged.

## File inventory

- Business logic and security in registry/models.py, migrations/0006_profiles_and_cases.py, admin.py, workflow.py, services.py, guard.py, details.py, portal_workflows.py, views.py, wording.py and templatetags/portal.py under registry.
- Interface in assets/style.css and templates/home.html, dashboard.html, selection.html, form_download.html, directory.html, roster_table.html, season_select.html, organization.html, athlete.html, cases.html, warning.html, payment_row.html and card_row.html.
- Demo and QA in demo_settings.py, demo_local.py, registry/management/commands/seed_demo_data.py, demo_uploads, registry/tests.py, registry/test_portals.py, browser_test.py, browser_test.cjs and verify_demo.py. The three demo shortcuts are machine-specific and excluded from the portable archive.
- Documentation in README.md, Demo-guide.md, Improvements.md, Policy-register.md and Tests.txt.

## Limits and launch blockers

- The adult rule assumes an ID card upload and human validity review. No civil registry check or automatic signature verification is performed. The federation must confirm age, guardian, school, reuse, renewal and exception rules. Keep built-in document names stable. Existing disabled baseline switches need explicit Requirement configuration as described in the guide.
- Active roster totals use numbered affiliated athletes. Active registrations require approval for the selected season. Historical membership is reconstructed from season requests, transfers and exclusions. Organization history and moves span seasons. Missing historical affiliations cannot be inferred. Financial totals exclude unsubmitted drafts and count only verified payments as paid.
- Exclusion dates run from the request date through today. Future scheduling, automatic refunds, reclassification and legal erasure are outside this workflow. Supporting-document requirements and handling of unresolved applications need approval. Notifications are in-app and demo email stays in memory.
- Testing was local on SQLite and Chrome. Production hosting, PostgreSQL concurrency, security assessment, privacy and retention approval, migration sign-off, genuine templates, official accounts and receipts, TLS, monitoring, backup restoration and disaster recovery remain unverified or pending. No real athletes or payments should be entered. See [Policy register](Policy-register.md).

