# EAF • 2026 historical records and 2027 delegation

## Local result

The public XAMPP portal at http://localhost:8000/club/ returned HTTP 200 with 139 choices, the 2027 season, the region field and no obsolete code. The staff portal at http://127.0.0.1:8001/ returned HTTP 200. Use Open EAF.lnk if the server is stopped. The demo uses different data and ports 8100/8101. Submit synthetic details only when testing.

The original import populated an encrypted, offline SQLite snapshot. Port 8000 used a separate development SQLite database with three local organizations, zero official sporting-region links and an active 2027–2028 season. The page required an active organization with a region plus an active season. No eligible directory records existed there. The demo fallback only applied to its own isolated installation. This was a database and filtering issue. No cache flush or opening a player registration period was needed.

sync_directory.py projects only code, name, region and aggregate counts into the local directory. Its first run created 139 clubs, its second created zero. Season 2027 is the existing season starting in 2027. New registration, renewal, override and fees were left unchanged. Only delegation intake was explicitly enabled. The public view does not read player counts, contact lists, athlete documents or finance data into the page. It validates the selected code and reads the official region server-side. A club can be listed without a user account.

**Data boundary.** The ordinary development portal has the official directory and aggregate counts, not the 4,962 personal records. A local delegation does not release those records. A representative can access their own historical roster in an authorized installation containing the imported players. That integration was exercised with isolated synthetic records. No production database was connected.

## Review and operate

- Super Admin → Organizations → [directory](http://127.0.0.1:8001/directory/) shows the club code, region, 2026 count, approved representatives and application status. Filter by region, season or status. [Season administration](http://127.0.0.1:8001/control/registry/season/) has the separate فتح طلبات تفويض الأندية control. Only one season may accept new delegations at a time. Close the old intake before switching. Closing intake does not revoke an approved mandate. Operational access requires the mandate's active season. Its player windows can both be closed.
- On [the public page](http://localhost:8000/club/) search by code or name, choose a result and verify its region. Enter four-part name, role, phone and email and upload the official letter. Save the displayed EAF-DEL reference. Review it at [delegations](http://127.0.0.1:8001/delegations/). Approval creates an individual account. Deliver credentials through a verified channel. The 24-hour temporary password must be replaced at first login. Staff MFA is still mandatory. The representative does not need MFA.
- For a flagged athlete choose renewal, submit, use سداد الرسوم and complete evidence. Finance may reconcile and upload the stamped receipt before correction. From the application choose البيانات تحتاج إلى تحديث and submit the corrected name, valid national ID and evidence. Staff review the proposal from the application after recent MFA, check identity, record a reason and accept or return it. Conflicts with another athlete block acceptance. An independent player with mismatching historical details requires separate, explicit staff verification of the account claim. A registration number alone never links a login.
- A correction keeps the athlete key, archived original values, old number, request and payment. It records the original and changed identity values encrypted, proposal, evidence, decision, reviewer, reason and time. Required documents and guardian checks are reevaluated. Missing coach and education can be completed individually by authorized staff. Final approval requires verified identity, reviewed applicable documents, full verified payment and receipt. The existing renewal numbering and card workflows remain in place.

## Import and exception reconciliation

The latest supplied workbook has 4,962 historical 2026 players, 139 official clubs and 13 regions. The import reused 3,405 and added 1,557 previously held records. All 4,962 have legacy identifiers. No player was deleted or classified as renewed for 2027. There are 4,914 players mapped to clubs, 47 independent and one unresolved affiliation. A repeat added zero. No account, invoice or payment was manufactured.

H4889 contained a literal EAF-0140 in both formula and cached reads. The directory has no such code. The lookup in J4889 returned blank. The source club name المشروع القومى للموهبه lacks a city and several regional projects are possible. Following the instruction to delete the obsolete reference, the working relationship is empty and marked pending. No club was created, no valid code changed and no player was moved to a different organization. The archived source and original workbook remain unchanged. Confirm a valid project through an approved affiliation decision before granting a club access to this record. It is excluded from free-player claims.

| Finding | Count |
| --- | ---: |
| Invalid national ID | 1,416 |
| Missing national ID | 1 |
| Gender inconsistency | 112 |
| Birth date differs from ID | 15 |
| Unparseable birth date | 1 |
| Club name or alias mismatch | 17 |
| Unresolved affiliation | 1 |
| Total findings | 1,563 |
| Distinct flagged players | 1,557 |

The 1,416 invalid IDs include 1,381 with zero month and day, 26 with 13 digits, one with an unsupported century prefix and eight other invalid dates. No ID was reconstructed. The unreadable birth date is preserved in the encrypted source with a null operational date until verified. Excel text markers are excluded from matching and the raw flagged rows remain encrypted. The source club code controls the 17 alias differences, which still require review.

1,551 players had one finding. Six had two. Two had gender and birth mismatches, two invalid ID and alias, one invalid ID and unreadable birth date, and one gender and alias. The 1,381 zero-date IDs are a subset, not extra cases.

The encrypted Exceptions.xlsx lists source row numbers, categories and action without names or ID numbers. Match against the original unsorted worksheet. Use Report access.cmd on the importing Windows account to reveal the password privately. The separate DPAPI-protected password and encrypted database are excluded from the code archive. Reopening with password and integrity verification produced all 1,557 expected rows and 1,563 findings. Do not share the password with the workbook.

## Verification and release limits

- 55 Django tests passed with no final failures. Browser automation passed delegation selection, region, submission reference, staff MFA, roster and navigation, payment, mobile layout and session checks. The isolated demo passed registration, renewal, payments, receipts, reporting, transfers, exclusion and delivery. Earlier failures caught a template collision and an obsolete document upload expectation. The roster template was restored and the corrected test checks both applicable and rejected uploads.
- SQLite backups were encrypted before migration. In-memory restore, integrity, foreign keys and counts were verified. The local offline snapshot contains zero users. Demo data was preserved. Migrations 0013 and 0014 add correction and audit fields, nullable birth, independent delegation intake, the identity proposal model and aggregate directory counts. Django reported no outstanding migrations.
- Dependency metadata for the 16 Linux Python pins and transitives was checked against PyPI, and the three JS versions against npm. The separate pip-audit command timed out. [The Pillow advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) has no listed patch. EAF restricts image decoding to JPEG and PNG, rejects disguised TIFF and does not use the affected ImageMath operators. No dependency-level fix is claimed. Recheck at release and scan actual Linux system packages, browser, scanner and deployed environment. See Dependencies.txt and JS-scan.txt.
- The database engine has not changed. SQLite is used locally. A future PostgreSQL cutover requires approval, a private encrypted instance, separate service roles and TLS, migration and import in a clean environment, staging concurrency tests and verified PostgreSQL restore. The Linux deployment templates have not been exercised on a VPS. Django deployment checks retain W005 and W021 until HSTS scope is approved. Confirm Hostinger plan, domain controls, retention, privacy, identity procedures and banking details before launch. No website, DNS or production data was changed.

Primary changes are in registry/official.py, models.py, legacy.py, delegation.py, services.py, workflow.py, clearance.py, seasonal.py, details.py, guard.py, views.py, operations.py, portal_workflows.py, migrations, delegation and roster templates, identity_update.html, assets/delegation.js, session.js, offline_registry.py, sync_directory.py and automated tests. See Deployment.md for the staged rollout and rollback procedure. Earlier reports are historical.
