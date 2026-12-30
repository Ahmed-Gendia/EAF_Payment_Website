# Operations, migration and acceptance

## Deployment boundary
Local development allows synthetic uploads without antivirus when SCANNER is unset. Set SCANNER to a trusted local clamscan-compatible absolute executable that reads stdin. Files are processed in memory before encrypted DB insertion. Staging rejects uploads on missing scanner or failure. Do not use public scanning services. Set MAX_BYTES and enforce a smaller total request ceiling at ingress. Current parser checks are preliminary. Isolate parsers, scan originals before parsing, implement quarantine, sandboxed rendering, content disarm, test malformed inputs and restrict temporary storage before accepting genuine documents.

Staging skeleton only. Use wsgi:application behind a TLS terminating server with trusted HTTPS scheme handling, fixed Host allowlist, private PostgreSQL with psycopg, verify-full and a trusted CA. Install and pin server and DB driver after environment approval. Set EAF_STAGE=1, PUBLIC_HOST, STAFF_HOST, EAF_HOME, PGDATABASE, PGHOST, PGUSER and secret-managed database credentials. Restrict staff host to managed devices and approved networks. Serve only collectstatic output at /static/. Never expose EAF_HOME. Mount secret and key from separate vault entries with least privilege. Encrypt volumes and backups. Default local key and SQLite co-location is exclusively for disposable testing. Keep independent environments, secrets and email routes. Run migrations once under a separate migration principal. Verify deployment settings using manage.py check --deploy. Do not promote this build to production.

Mail is queued in Notice. After approval set SMTP_HOST, SMTP_FROM, SMTP_USER and SMTP_PASSWORD for a private TLS relay. Run a single scheduled mailqueue worker and remind DAYS with a policy-selected lead time. Test retries and idempotency on a private sink before enabling. No email was sent in development.

## Legacy migration gate
1. Obtain read-only inventory approval. Record actual engine and version, schema, encoding, collation, keys, constraints and dependencies including historical results. No source writes. No assumed MySQL schema.
2. Prepare mapping rows with source table, column, type, null semantics, transformation, target, lineage, owner and reconciliation rule. Profile missing IDs, unsupported dates, duplicate people and ambiguous aliases in an isolated authorized environment.
3. Approve a consistent encrypted backup and restore drill. Map each verified person to one UUID. Load historical strings including leading zeros before enabling issuance. Quarantine cross-person collisions for authorized resolution. Preserve source IDs and results references. Block concurrent legacy writes during cutover.
4. Implement engine-specific extraction only after mapping approval. Dry-run twice on separate targets, check row counts, distinct people, all alias associations, season totals, rejected rows and financial balances. Require zero unexplained differences. Verify first renewal issues one permanent number and notice.
5. Obtain written release. Freeze source, reconcile delta, change routing and monitor. On discrepancy stop intake, preserve target changes for reconciliation, return routing to intact source under incident command. Never silently discard new writes.

## Backup and recovery
Require signed RPO, RTO and retention by data class. Use PostgreSQL base backups and WAL archiving into immutable encrypted storage with separately escrowed key versions. Include documents and configuration. Monitor freshness and failed jobs. For each drill restore to an isolated network with mail disabled, verify integrity, sample decryption, key availability, counts, role boundaries, latest committed approvals and unique references. Reapply approved deletion ledger. Record elapsed recovery and data loss. Obtain DBA and service owner signoff before switch. rehearsal.py only exercises a disposable encrypted local snapshot.

## Privacy and incidents
Document purposes and lawful authority for identity, minors, eligibility, billing, delivery and audit processing separately. Publish approved bilingual notices and controller contacts before collection. Verify subject or guardian authority through a separate channel. Register requests, limit searches to relevant records, obtain DPO review, redact third-party data and record secure delivery or refusal within counsel-confirmed deadlines. Restrict sharing by agreement and prohibit cross-border replication pending approval. Retention metadata does not perform deletion. Approve holds, disposal jobs, evidence and backup expiry before processing.

On suspected exposure disable affected accounts and downloads, isolate systems, preserve access evidence under chain of custody, notify incident lead, security and DPO immediately. Inventory affected people including children, fields and processors. Counsel determines applicable regulator and individual notices and deadlines using current PDPC rules. Rotate impacted secrets under recovery control, restore from verified copies, reconcile finances and document corrective action.

## Release checklist | all open until independently evidenced
- [ ] Resolve every policy register entry, obtain hosting, processing, transfer and retention approvals and complete privacy impact review.
- [ ] Close README gaps. Verify all roles including individual grants, staff enrollment and recovery, phishing-resistant factors, tenant changes, inactive users, stale sessions, post-transfer history and revoked access.
- [ ] Map ASVS 5.0 L2 and selected L3 controls to evidence. Review threat model, SBOM, dependency locks, SAST, DAST, image scans and independent penetration test findings. Retest fixes.
- [ ] Deny audit update/delete to application principal. Stream immutable copies externally. Alert on authentication bursts, unusual downloads, permission changes, numbering faults, duplicate payments, scanner failures, backup drift and queue delays. Rehearse escalation.
- [ ] Validate exact matching against approved bank statements, concurrent settlement, legacy ambiguity, frozen totals, receipt provenance, correction and approval segregation using non-superusers.
- [ ] Rehearse production-sized concurrent submissions and restores on approved infrastructure. Test network outages, scanner failure, mail recovery and rollback.
- [ ] Verify browser RTL, English translations, mobile and keyboard interaction, accessible validation, exports and official document handling with federation users. Obtain written QA, security, DPO, finance and federation acceptance.

