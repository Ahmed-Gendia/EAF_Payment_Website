**Current release** • [Historical registration and club delegation](Legacy-release.md) supersedes earlier import counts and delegation guidance.

Start with [Official import and payment-first release](Official-release.md) for current policy, testing and deployment. Earlier release notes describe previous builds.

# EAF Digital Athlete Registration & Management System
## منظومة القيد وإدارة شؤون اللاعبين الإلكترونية

**Current local release**  See the [latest session and review changes](Review-release.md), [seven-step walkthrough](Simple-release.md) and [demo login guide](Demo-guide.md). Older reports below describe earlier versions. The isolated training environment uses ports 8100 and 8101. The supplied samples are fictional training uploads.

**Synthetic development build. Do not expose publicly or enter real records.** The repository includes a working vertical slice across the seven phases, with incomplete release requirements listed below. No production credentials, official assets, bank configuration or imported identities are included.

Start with the [correction report](Fix-report.md) and [test output](Tests.txt). Read [design and SRS](Design.md), [policy register](Policy-register.md), [operations](Operations.md), [command API](openapi.json), [test output](Tests.txt) and the original [scope](Stakeholder-specification.txt).

### Local installation
From the extracted EAF directory use Python 3.12 with pip. PowerShell example for a new private folder. Use an empty location for each independent environment. Keep EAF_HOME set for all commands. Never rerun key initialization on an existing installation.

```powershell
python -m venv ../eaf-venv
$py = "../eaf-venv/Scripts/python.exe"
$env:EAF_HOME = Join-Path (Split-Path -Parent (Get-Location).Path) "eaf-private"
& $py -m pip install -r requirements.txt
& $py init.py
& $py manage.py migrate
& $py manage.py roles
& $py manage.py collectstatic --noinput
& $py manage.py createsuperuser
& $py manage.py enroll YOUR_USERNAME
& $py local.py
```

Use the actual username. Privately enter the one-time displayed seed into an authenticator using TOTP, 6 digits and 30 seconds. Do not capture console output or share the seed. Use strong unique passwords. Stop with Ctrl+C. Use the same environment and local.py on restart. If a portal fails, check both ports and exact hostnames. The two servers bind to loopback. No demo passwords exist.

### Administrator guide
1. Open http://127.0.0.1:8001/ with your individual password and fresh code. Open Settings. A staff session lasts up to 30 minutes. For writes, ID inspection and configuration, sign out and authenticate again after five minutes. A code is single use.
2. Create a season, choose synthetic dates and an explicit test guardian age, fill four positive prices and enable the desired switches and active flag. Disable active to archive before activating another. Prior submitted items remain actionable. Configure only fictitious bank records in development. Keep the same Bank row for a given account and never repurpose it.
3. Review Policies and replace templates from the dashboard. Keep required rules enabled. Changes affect subsequently added items. Place an approved logo at assets/logo.png and collect static files again. Do not upload a real asset to the test installation.
4. Add individual users, set staff status and assign groups from the roles command. Restart enrollment for each named employee via manage.py enroll USERNAME. Groups and individual permissions can be edited under Control. Use Revoke on selected accounts to increment the session version. Disable access before reassignment. Use different accounts for finance and final approval. Reserve superuser for configuration.
5. Check pending organization authorization manually and approve only verified mandates. Associate additional vetted users with the same organization in Control. Suspend the organization by clearing active. Disable an individual through their account. Do not merge similarly named organizations without review.
6. Secretariat reviews identity, guardian evidence and each attachment. Use correction for missing or wrong documents. Record non-sensitive reasons. Editing name, governorate, phone, stage or coach resets data review. Finance matches exact reference, destination, date and full amount to an independent statement. Reject incorrect evidence or explicitly verify and upload the approved receipt as the verifying user. Secretariat then finalizes and uploads the existing card. Use delivery for collection or ship issued outstanding cards together. Record receipt separately.
7. Reports show EGP totals, counts, verified allocations and transaction lines. Filters match exact values and select whole batches. Date range uses submission date. Global indicators are identified separately. Excel needs export permission. Browser printing is available for paper or PDF and is not a controlled PDF export.
8. To run tests use the same interpreter with manage.py test and rehearsal.py. Regenerate OpenAPI with schema.py. HTML and command endpoints share services.py. The API uses the logged-in portal session, CSRF cookie and X-CSRFToken. Multipart uploads use field file. Responses are object IDs or form errors. The HTML login, roster, report and download routes are outside the command spec.

### Organization and athlete guide
Open http://localhost:8000/ and choose Arabic or English. Create a free account or apply as an organization using a synthetic mandate. Wait for approval before organization sign-in. Review prices and download configured templates. Choose new or renewal. Free athletes with a prior record can request linking through independent staff review. Once linked, use the renewal button. Clubs can select an athlete from the roster or choose an eligible group. Each renewal keeps that individual’s approved information. A batch selection creates a separate draft. The initial registration and any outstanding documents must be completed before submission. Upload each listed document and review the draft. Refresh prices if they changed. Confirm the exact total to submit. Submit a separate draft for the next group.

Upload transfer proof with the reference exactly as submitted by the bank. No money moves through the portal. Follow notices for corrections. Download receipts and cards when ready. A club records final athlete handover after federation delivery. Initiate transfers from the roster using a single supporting PDF and an active destination. Approval changes current affiliation and preserves historical batch ownership.

### Verification boundary and remaining work
* 30 Django tests passed on local SQLite. Coverage includes sign-up, staff OTP replay, organization approval, templates, scoped reads and writes, guardian checks, mixed fees, aliases, collisions, full payment, receipts, shipping, delivery, transfer, reporting and invalid file rejection. The suite uses both named role fixtures and elevated test sessions. An additional Chrome workflow uses actual password and staff TOTP login. It does not certify the full role matrix. HTTP smoke checks returned 200 for both home pages and stylesheets.
* One isolated rehearsal inserted 45,000 synthetic athletes in 7.46 seconds, completed 5,000 sequential indexed reads in 4.71 seconds, issued 18 distinct colliding numbers with six workers, and verified an encrypted SQLite snapshot by restoring counts and identifiers. This excludes network latency, multi-user load and production storage. No browser accessibility or visual acceptance, SMTP, live scanner, staging or external security test was performed.
* Django templates and ORM replace the suggested React and ASP.NET stack. SQLite is local only. Encrypted blobs are stored in SQL. A private object store, asynchronous quarantine, storage lifecycle, key rotation and infrastructure controls remain open.
* Arabic is default with English switching. The main operational pages use localized labels. User-entered data, previous notices, configuration text and technical administration may retain their original language. Some actions remain visible when the server will decline them. Missing workflows include account recovery and verified activation, authorization resubmission, identity exceptions, configurable approval stages, comprehensive draft removal and stale draft resolution, changing fee categories with revalidation, batch card upload and scheduled transfers. No partial approvals or transfer fees.
* Configurable policy labels and manual attestations do not establish identity or legal consent. Staff and season configuration is superuser-only. Some permission names are reserved. Superusers retain broad access. Approval separation is checked by account. History and audit need stronger immutability, actor attribution, delivery notifications and access review before live use. Dashboard filters and reports are partial. No native PDF exporter, fully versioned read API or legacy ETL is included.
* All other untested features remain provisional. See Operations.md for release gates.

