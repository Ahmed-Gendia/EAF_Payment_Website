# EAF • Session and review update

**History.** The old cards used an unfiltered batch list. Organization history now combines existing requests, decisions, payments, transfers, exclusions and handovers in a permission-scoped table. The season selector includes all seasons. Operations without a recorded season use the local event date. Undated or out-of-season operations remain visible under all seasons.

**Review.** Labelled fields replace repeated summaries. Reviewers with recent MFA see the ID directly. A single document table supports correction requests with reasons and notifications. New corrections preserve encrypted changes on existing audit events. Earlier events retain only their originally recorded details.

**Finance.** Both review pages use the same calculation. The difference is required minus submitted. Financially confirmed fees remain zero until valid full verification. Batch and individual allocations are labelled separately.

**Sessions.** The previous 1,800-second Django session age affected all accounts. A second staff-only MFA age check forced sign-out after 30 minutes of work. The five role categories now default to 30 minutes idle and eight hours absolute. The proposed configuration bounds are 5–30 minutes and 1–8 hours. Confirm these limits before production. Staff MFA and five-minute privileged checks remain. The server checks role grants and account status on every request. Existing sessions require a fresh login. Form recovery works within the open page only. No unattended keepalive or browser storage is used.

**Files.** registry/history.py, sessions.py, guard.py, details.py, models.py, services.py, views.py, seasonal.py, operations.py, portal_workflows.py, templatetags/portal.py and settings.py. Templates cover history, season selection, review, finance, payment summary, dashboard, session warning, security settings and administration. Assets include style.css and session.js. Additive migrations 0008_session_policy and 0009_encrypted_correction_history were applied locally.

**Verification.** 47 Django tests passed, zero failed. Chrome exercised MFA, navigation, warning, extension and same-page recovery. The isolated demo passed history filtering, approvals, payments, transfers, exclusions, role isolation and PDF exports. See Tests.txt, registry/tests.py, registry/test_portals.py, verify_demo.py and browser_test.cjs. Tests used simulated time and synthetic data. No production deployment was performed.

