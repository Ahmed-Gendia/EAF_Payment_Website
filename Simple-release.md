# EAF local release • Operations and registration

## What changed

- Staff now have up to eight main sections, with permission-based tabs, clickable totals, three dashboard charts and six reports. Historical account claims appear inside administrative review. Organization profiles explain pending decisions and show totals once.
- Omar was a first-time draft. The old registry counted internal athlete records and the queue counted only submissions. The new applications list includes labelled drafts. The registry requires a number and the seasonal count requires approval. The preserved demo has 9 accounts including the legacy case, 9 athlete records, 8 registered athletes, 3 organizations, 7 payment attempts and 2 seasons.
- Registration, payment and custody are calculated separately. Replaced evidence contributes zero. Club A has EGP 285 projected renewals, EGP 114 submitted, EGP 57 verified and EGP 57 due. Three future renewals add EGP 171, bringing the remaining projection to EGP 228. All clubs and free athletes together have EGP 171 submitted and EGP 114 currently due.
- Delivery ends when the federation releases the card. The previous final confirmation action is disabled. Historical deliveries are retained. One issued, one delivered, zero awaiting handover in the opening season.
- Identity display uses the scoped roster or application, staff review permission and recent staff MFA. Fee-neutral corrections preserve payment. Fee-changing edits are blocked. A separate repricing process would require financial revalidation.

## Verification

41 Django tests passed, 0 failed. System checks passed. No migration or demo reset was required. Chrome passed MFA, approval, navigation, report filters, mobile width, Arabic ID extraction and batch selection. The isolated demo run passed repeat seeding, all six report views, Arabic and English PDFs, access controls, registration, legacy linking, renewals, payment checks, correction, card handover, transfer and exclusion. See [test log](Tests.txt).

Use synthetic data only. Official documents, thresholds, verification rules, bank details, retention and hosting approvals remain launch dependencies. Testing covered the local environment. No production or load test was performed.

## Seven-step walkthrough

Start **Demo Access** and **Open EAF Demo** from the installed EAF folder. Follow [MFA and account instructions](Demo-guide.md). Use [public](http://localhost:8100/) and [staff](http://127.0.0.1:8101/) in separate windows. Check the opening balances before making changes.

1. Try demo.pending. As demo.admin review its letter in الأندية والمؤسسات → طلبات اعتماد الهيئات and approve. Retry the original login.
2. As demo.new enter the synthetic identity from the guide. Download the test application, upload the completed example and required files, then submit. Check the new applications queue.
3. As demo.clubA select آدم and منى for batch renewal. Expect two athletes and EGP 114. Complete each document list and submit.
4. Upload one full payment per request using unique test references. In demo.finance compare proof against the test scenario and upload the stamped test receipt. TEST-TXN-0007 is intentionally short.
5. As demo.office open طلبات القيد والتجديد → المراجعة الإدارية. Check each identity and document, approve review and finalize. Check the registration number and retained coach and education.
6. Under الكارنيهات upload sample 08 and record one release to the authorized recipient. The delivered count should increase once.
7. In التقارير والإحصائيات compare season, organization, payments and card totals. Use demo.admin for exports.

## Files

- registry/seasonal.py, analytics.py, details.py, operations.py, portal_workflows.py, services.py and views.py
- templates/home, dashboard, graphs, projection, analytics, queue, claims, organization, roster_table, athlete, review, selection, finance, payment_row, pay_state and card_row (.html), plus assets/style.css
- registry/test_portals.py, registry/tests.py, verify_demo.py, browser_test.cjs, Tests.txt, README.md, Demo-guide.md and this report

