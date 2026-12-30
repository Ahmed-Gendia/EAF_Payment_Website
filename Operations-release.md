# EAF operations and analytics release

The existing Django application was updated in place. [Demo guide](Demo-guide.md) includes the launch procedure, MFA and test scenarios. Restart any older local server before testing. Demo servers are separate from the normal application database.

## What changed

|Original cause|Change|
|---|---|
|Template links were generated for every enabled upload policy.|Settings → Official document templates is restricted to Super Administrators. Registration PDF replacement is separate from required uploads. Optional configured consent and transfer PDFs can be supplied. Management and download routes enforce the allowed categories. No new official document was created.|
|Batch primary keys were printed in tables and notices.|Stored references identify requests, grouped renewals, transfers, exclusions and corrections. They use a sequence independent of bank references and athlete numbers. Existing UUIDs remain internal database keys and can still occur in technical URLs. Ordinary screens use public references.|
|Historical account ownership and number conversion were easy to confuse.|طلبات ربط حسابات اللاعبين السابقين displays the applicant, historical number, match, masked identity, evidence, date and decision. A reviewer must independently verify identity and ownership. A correction retains the earlier claim and allows resubmission. Linking alone does not allocate a new number. The first approved renewal keeps the historical identifier and allocates the permanent one.|
|Most staff menu entries rendered the same batch list and action set.|Administrative, payment, receipt, card and delivery views use scoped queues. Staff home shows summaries. Review and finance details have distinct actions and direct permission checks. Reviewers can request clarification, with a recorded applicant response. Unanswered questions block completion. Finance can return or reject evidence, verify a full matching payment and upload the stamped receipt.|
|The generic report used plain inputs and combined evidence, transaction and registration counts.|Seven report sections share filtered data, 12 responsive Chart.js charts, bilingual controls, numeric KPIs, an Excel workbook, printable HTML and a PDF export. Filters default to the active season. The comparisons include additional seasons when All seasons is selected. Printing and exports require export permission and are audited.|

## Financial reconciliation

The unit of payment is the submitted batch, including single-item requests. Each evidence upload is one attempt. Invalid uploads remain in history. An invalid attempt superseded by another is also marked replaced, a subset of rejected attempts. Approved bank references remain unique within the bank using their original exact text. Existing database constraints prevent two live payments for one batch or two live claims for one bank/reference pair.

The application verifies the full amount against the employee-entered received value, batch total and item fee sum. The reports allocate each verified batch across its original item fees. A filter selecting one athlete from a batch therefore counts only that athlete’s fee. All monetary arithmetic uses decimals. Receipt upload and administrative approval are separate from bank verification.

|Actual local demo scope|Expected EGP|Verified EGP|Outstanding EGP|Attempts|Verified transactions|Club deliveries|Final deliveries|
|---|---:|---:|---:|---:|---:|---:|---:|
|DEMO ACTIVE|171.00|57.00|114.00|4|1|1|0|
|DEMO PREVIOUS|912.00|912.00|0.00|3|3|1|1|
|All seasons|1,083.00|969.00|114.00|7|4|2|1|

TEST-TXN-0005 is rejected and replaced. TEST-TXN-0006 is awaiting review. TEST-TXN-0007 is short at EGP 28.50 against EGP 57.00. All three contribute zero verified revenue. The active collection rate is 33.33%. The draft is excluded. Club and final delivery are successive milestones and must not be added together as unique cards.

## Migration and preservation

Applied registry/migrations/0007_operations.py on a copy before the local installation. An encrypted backup was made for each local database. SQLite integrity and foreign-key checks passed. The 30 pre-existing application tables retained their row counts on the normal installation. The migration adds a sequence table, backfills existing public references and adds claim reason, clarification, payment note and submission fields. Earlier payment upload timestamps are unknown and remain null. Operational saves protect assigned references against edits. Privileged raw database writes are outside that safeguard.

The isolated seed was extended without resetting it. There are now nine users and nine athletes, three clubs, two seasons and seven original payment attempts. Eight existing athletes were either affiliated or already linked. One additional historical athlete and one applicant were needed to preserve those cases and keep demo.new usable for new registration. A prior-season card and handovers use an existing paid registration. No extra payment or organization was created.

## Verification

- Django system checks passed. No unapplied model changes were found. [Automated suite](Tests.txt) passed 40 tests with zero failures.
- Disposable seeded HTTP tests exercised login with actual TOTP, pending organization denial and subsequent approval, claim linking and first renewal, registration through card delivery, batch preservation, insufficient and duplicate payment denial, cross-club access, correction, transfer and exclusion.
- Headless Chrome covered the staff queue and detail routes, active navigation, 12 chart containers, chart rendering, filtering to an empty organization, the English financial section, mobile width, back and forward, mandatory approval and batch selection.
- Tests checked filtered Excel values, denied exports, audit events and print markup. Filtered Arabic and English financial PDFs were parsed and rendered for visual inspection. Both showed the selected club’s EGP 114 total and excluded Club B. The single-athlete batch filter allocated EGP 73.25 of a synthetic EGP 146.50 batch.
- Local credential display confirmed nine accounts without exposing credentials in logs. Both demo loopback endpoints passed startup checks. The check stopped the temporary servers.

## Changed files

- Domain and access logic in registry/models.py, registry/migrations/0007_operations.py, registry/services.py, registry/workflow.py, registry/views.py, registry/details.py, registry/portal_workflows.py, registry/wording.py and registry/templatetags/portal.py.
- New registry/operations.py and registry/analytics.py, templates/configuration.html, claims.html, filters.html, pay_state.html, queue.html, review.html, finance.html, analytics.html and print_report.html. Updated templates/home.html, dashboard.html, details.html, form_download.html, organization.html, athlete.html and cases.html.
- Local chart distribution and license in assets/chart.js and assets/chart-license.md. Added assets/analytics.js, filters.js, print.js and print_pdf.cjs. Updated assets/style.css.
- Seed and tests in registry/management/commands/seed_demo_data.py, registry/test_portals.py, registry/tests.py, browser_test.cjs, browser_test.py and verify_demo.py. README.md, Demo-guide.md, Improvements.md and Tests.txt were updated.

## Deployment limits

- Tested locally with SQLite and Chrome. No production data, bank connection, independent security certification or production-scale concurrency testing was used. Large report selections are processed in memory. Benchmark and tune before large deployments.
- The PDF engine requires Node, Playwright and Chrome. On this computer they are provided by the existing runtime. On a different installation install Node and Playwright alongside the project and provide Chrome. PDFs and Excel include the selected chart values as tables. Chart interaction is available in the browser.
- Date filters refer to request submission. Payment status describes the current batch, with separate filters for short and replaced evidence. A matching earlier reference opens its whole batch history. Across-season unique applicants count a person once, while season entries count each registration. Renewal comparisons use eligible prior records and renewal applicants, restricted to matching applications under request-specific filters.
- Fee allocation is derived from immutable submitted item amounts and full verification. There is no partial allocation, refund or live banking integration. Confirm federation templates, legacy verification procedures, deployment permissions, retention and privacy controls before live processing.

