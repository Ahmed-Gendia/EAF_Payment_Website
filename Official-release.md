**Current release** • [Historical registration and club delegation](Legacy-release.md) supersedes earlier import counts and delegation guidance.

# EAF • Official directory and payment-first release

**Local implementation. No permission to go live implied.** The offline official store is separate from both test databases. It cannot be reached by public or demo accounts. The previous approval-before-payment release is superseded.

## Workbook reconciliation

| Measure | Result |
| --- | ---: |
| Player data rows excluding formatting | 4,962 |
| Unique registration numbers | 4,962 |
| Independent players in source | 47 |
| Club-affiliated players in source | 4,915 |
| Listed clubs including those with no players | 139 |
| Athletics regions excluding summary rows | 13 |
| Imported 2026 registrations | 3,405 |
| Imported club players | 3,361 |
| Imported independent players | 44 |
| Players held for Federation review | 1,557 |
| Repeated import additions | 0 |
| Imported user accounts, modern registration numbers, applications, payments | 0 |

The directory has 139 data rows. EAF-0140 appears in player row 4889 without a directory entry. No synthetic club was created. The region summary and Sheet1 were not used to invent missing relationships. Player records use the directory's code and region. Official organizations have one type نادي. Independent players have no organization. Geographic governorate is separate and remains blank when absent. Region formulas were read from cached Excel results and compared with the directory. Excel text-marker apostrophes were removed from identifiers for comparison. No missing digits were filled. Numeric registration cells use their stored value with no invented padding. The original workbook is unchanged.

| Review category | Rows, potentially overlapping |
| --- | ---: |
| Invalid national ID format or encoded date | 1,416 |
| Missing national ID | 1 |
| Gender differs from encoded value | 112 |
| Birth date differs from encoded value | 15 |
| Invalid birth date | 1 |
| Club name differs from both mapped names | 17 |
| Club code absent from directory | 1 |

1,381 ID values contain zero month and day. Do not substitute guessed dates. Two repeated name pairs have different identifier values. Names alone were not used to merge identities. No duplicate nonempty identity values or duplicate registration numbers were found. Identity checks validate consistency only. The Federation must verify source exceptions, correct the master, recalculate formulas and authorize a new dry run. The original remains the source for rejected rows. 1,556 held identity fingerprints prevent matching new registrations. One missing ID cannot be protected by an ID match. Corrected identifiers that differ from the previous value require separate reconciliation of held entries. Do not open registration until cleared.

## Storage, migrations and verification

The ordinary development database was copied and encrypted before migrations. The new official target was independently backed up before import. The read-only workbook was loaded into an in-memory Django SQLite database, dry-run writes rolled back, eligible records committed in a transaction and re-imported. The restored encrypted snapshot returned SQLite integrity OK and zero foreign key violations. Counts were independently read back from that snapshot. No real records were used in tests. Credentials and database files are excluded from the ZIP.

The private local directory is EAF_HOME/official-vault under the workspace work folder. It contains official.enc, exceptions.enc, key material wrapped with Windows user DPAPI and backup snapshots. Keep the folder restricted to its custodian. It is account-bound, not a portable disaster-recovery copy. On this installation open **Review exceptions.cmd** or the local review script using the same Windows identity and the project environment. Run python offline_registry.py --review to view worksheet row numbers by category. Do not redirect the output into logs. Use python offline_registry.py PRIVATE_WORKBOOK_PATH for dry mode. --apply performs a fresh dry run, import, repeat and restore validation. Never run on an untrusted workbook.

- Migrations 0011_official_directory and 0012_reserve_pending_identities add Region, the organization relationship, HistoricalRegistration, Delegation and HeldIdentity. An imported registration has a legacy Identifier and historical season metadata. It has no artificial paid Item or fee. Existing numbering and collision checks remain in the approved renewal path.
- registry/official.py, offline_registry.py and registry/management/commands/import_official.py cover local migration and a separately gated PostgreSQL cutover. The PostgreSQL command has not been run.
- registry/delegation.py, guard.py, views.py, sessions UI and templates/delegations.html cover season access and private letter review. A representative has 24 hours to replace the temporary credential. Suspension, revocation or reissue invalidates sessions. For replacement revoke the former mandate and approve a new personal account. Contact and identity verification are manual. Additional-information requests are communicated out of band.
- registry/services.py, clearance.py, workflow.py, portal_workflows.py, wording.py, storage.py and payment templates implement payment on submission, post-payment completion, bank confirmation, validation and removal of refresh. Existing draft fees are retained and new drafts use the configured rate. Finance compares evidence against bank records manually. A verified payment survives administrative correction.
- registry/analytics.py, seasonal.py, details.py, operations.py, roster and filters distinguish submitted dues, verified payments, potential renewals, issued cards and Federation handover. Imported missing profile fields require authorized completion before final approval. The existing employee correction workflow handles these fields. The application does not derive education from age.
- settings.py, deployment templates, requirements, regenerated openapi.json, tests, browser_test.cjs and verify_demo.py complete the release.

## Access matrix

| Role | Allowed | Restrictions |
| --- | --- | --- |
| Super Administrator | Delegations, people, configuration, audit, all reports | Staff MFA and recent verification for sensitive actions |
| Finance | Administrative review and corrections, payment matching, receipt, both reports | No delegation issuance, account or bank administration |
| Office / Secretariat | Administrative review, corrections, final registration and authorized card operations | No Finance data, files, reports or payment approval |
| Club delegate | Own club roster, transfers, registration, renewals, evidence and receipts | Approved active season, changed password, no permanent deletion |
| Independent player | Own linked registration and payments | Historical identity requires staff verification |

## Testing and release gates

See [test log](Tests.txt), [local scenarios](Demo-guide.md), [dependencies](Dependencies.txt) and [deployment and rollback](Deployment.md). Test the isolated demo at http://localhost:8100/ and http://127.0.0.1:8101/. Open /club/ and /delegations/ to test seasonal approval. Submit /do/new/0/, /do/renew/0/ or /do/multi/0/. Choose سداد الرسوم from the dashboard. /do/payment/<batch-uuid>/ serves all three. Staff use /?view=payments and /?view=review independently.

52 Django tests passed. Clean synthetic login, MFA, payment before document upload, completion, duplicate and partial payment rejection, correction, receipt, final approval, card handover, transfer, exclusion and reports passed in verify_demo.py. Chrome automation checked public and staff flows, desktop and mobile and session recovery. Manual local checks covered portal responses, the demo club list, missing public password field, blocked staff and removed fee refresh URLs, and restoration counts. No human bank matching, live deployment or PostgreSQL concurrency exercise was performed.

**Production blocks** • Reconcile source exceptions. Sign off privacy, retention, migration and bank beneficiary. Confirm all four rates, policy templates and season windows. Approve representative verification, temporary credential handoff, incident response and recovery. Deploy separate staging and validate backups off-host. Review the remaining [Pillow advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) before release. The application restricts image decoding to JPEG and PNG and does not use ImageMath. pypdf was upgraded to 7.4.2 after scanning. The direct-pin PyPI check completed. A separate pip-audit run stalled. Re-run full dependency and infrastructure scans in the target environment. Django check --deploy with example host settings had two HSTS scope warnings, W005 and W021, left for domain-owner review. No production bank account was activated. No real notifications or payments were sent.
