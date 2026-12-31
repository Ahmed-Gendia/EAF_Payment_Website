# EAF • دليل التجربة المحلية | Local testing guide

## Start on this Windows computer

1. In the EAF folder double-click **Demo Access.lnk**. Keep this window private. It displays the nine generated passwords and three staff setup keys. Press Enter to close. Use only fictional inputs.
2. Double-click **Open EAF Demo.lnk**. Leave its console open. Look for **EAF DEMO** in the header. No XAMPP or PowerShell policy changes are needed.
3. Use [localhost:8100](http://localhost:8100/) for clubs and athletes and [127.0.0.1:8101](http://127.0.0.1:8101/) for staff. The ordinary 8000 and 8001 installation has different data. Do not switch hostnames. Sign out between roles on the same portal or use separate browser profiles.
4. For each employee, add a new account to your authenticator using the matching setup key. Choose time-based TOTP, six digits and a 30-second period. Enter the current code with the username and password. Each code works once. Keep the phone clock synchronized. For sensitive actions requiring recent MFA, confirm your identity with a fresh code when prompted. Sessions warn two minutes before the idle deadline. Extend the session to keep working or sign back in on the same page. Closing or refreshing the page discards unsent entries.
5. Stop the demo with Ctrl+C. **Reset EAF Demo.lnk** requires typing `RESET-DEMO`. This switches to a fresh isolated generation. It leaves previous generations in private storage. Reopen Demo Access and replace your authenticator entries after reset.

**بداية سريعة** افتح Demo Access ثم Open EAF Demo. استخدم بيانات الاختبار فقط. من بوابة النادي اختر «لاعبو النادي» لعرض الملفات و«التجديد الجماعي» لتحديد آدم ومنى. من بوابة الاتحاد اختر «الأندية والمؤسسات» ثم اضغط اسم النادي. عند تقديم طلب استبعاد لا تنتهي العضوية إلا بعد المراجعة والاعتماد.

| Username | Portal | Purpose |
|---|---|---|
| demo.admin | Staff | Super Administrator, approvals, template configuration and audit |
| demo.finance | Staff | Bank review, rejection, receipt, reporting, exclusion clearance |
| demo.office | Staff | Secretariat, corrections, documents, cards, delivery, transfers, exclusion decisions and reports |
| demo.clubA | Public | نادي التجربة الأول • five athletes |
| demo.clubB | Public | نادي التجربة الثاني • two athlete records, one still a draft |
| demo.pending | Public | نادي التجربة الثالث • initially restricted |
| demo.new | Public | Start a new free registration |
| demo.returning | Public | سارة • verified previous free athlete, eligible for renewal |
| demo.legacy | Public | هدى • pending independent identity review for a historical record |

## Session and review updates

- As demo.admin, use الإعدادات → إعدادات الأمان to inspect the five role limits. Defaults are 30 idle minutes and eight hours total. Only synthetic accounts belong in this environment.
- Under الأندية والمؤسسات choose Club A → السجل التاريخي. Switch between the current, previous and all seasons. Expand عرض التفاصيل and open an available record.
- Open a pending request under المراجعة الإدارية. Review the document table, fee, submitted amount and confirmed amount independently. The short TEST-TXN-0007 has EGP 28.50 still missing from its proof and a full EGP 57 outstanding until verified.

## Staff pages

- Open **طلبات القيد والتجديد → المراجعة الإدارية** as demo.office. Open a row by its EAF reference to review documents, inspect identity, ask a question, correct data, record review and finalize when eligible. Use the Open filter for applications waiting on an applicant or finance. The applicant replies on their dashboard.
- Open **الإدارة المالية → المراجعة المالية** as demo.finance. Select all payment statuses for the verified transaction, or Replaced evidence for the history of TEST-TXN-0005 and TEST-TXN-0006. Enter the full amount only after matching test records. Choose Official receipts to retrieve uploaded receipts.
- Open **طلبات القيد والتجديد → المراجعة الإدارية → التحقق من حساب لاعب سابق** as demo.office. The pending historical number is 00989. Inspect the fictional evidence, perform an independent test review and record your decision. Correction asks for a new submission, using the test-only fixture 30001010008920. Approval revokes the old login session. Sign in as demo.legacy, submit renewal and finish all shared approval steps. The first approved renewal issues a modern number and retains 00989.
- Open **التقارير والإحصائيات** as demo.admin. Choose مقارنة المواسم to compare the selected season with the preceding season. DEMO PREVIOUS includes the five-athlete batch. The active season starts with one card handed to Club A and zero awaiting handover. Use the staff export controls for the selected report. The registered test employees have separate permissions.
- Open **Settings → Official document templates** as demo.admin. Use the test form only. No birth certificate, identity card, photograph or enrollment template is required.

## Starting balances and files

DEMO PREVIOUS has three paid requests. TEST-TXN-0001 covers five Club A renewals. TEST-TXN-0002 and TEST-TXN-0003 cover individual new registrations. DEMO ACTIVE starts with 3 submitted renewals, 1 draft new registration and 1 card delivered to the club. The prepared installation copied the test fee configuration. Club new and renewal each cost EGP 57, free new and renewal each cost EGP 570. A new installation may have different fees. Always use the displayed amount.

| DEMO ACTIVE | Expected EGP | Verified | Outstanding |
|---|---:|---:|---:|
| Club A | 114 | 57 | 57 |
| Club B | 57 | 0 | 57 |
| Total | 171 | 57 | 114 |

Club A has five renewal candidates at EGP 57 each. Only EGP 57 remains due on submitted requests. Three still to submit add EGP 171 to the forecast, making EGP 228 remaining. Use the financial summary in the organization information tab to open this list.

Use [demo_uploads](demo_uploads/) for uploads. All samples are marked **TEST ONLY - مستند تجريبي غير رسمي**. Numbers 01–05 are application, birth, identity, guardian and enrollment. 06 is bank proof, 07 is the test receipt, 08 is the card, 09 is club authorization, 10 is transfer evidence and 11 is the portrait. They have no official validity. Never send money.

## Manual tests

Check the initial reports before changing records. Use a distinct reference for each new test. Submit each individual draft before starting another in the same club.

**Current payment-first workflow.** Submit the draft and confirm the server total, even if files are missing. Open سداد الرسوم. Confirm the selected players for a group. Submit 06-bank.pdf (demo only) with a unique fictional reference, date, method and exact total. As demo.finance compare the bank record, verify the amount and upload 07. Return as the applicant to finish missing files. As demo.office or demo.finance review each applicable document, identity and guardian evidence and approve administrative eligibility. A separate authorized demo.office employee completes final approval after the receipt. Issue 08 and record the first handover. No second transfer is needed. Production evidence requires an image.

**Seasonal delegation.** Open /club/ signed out, select TEST-1 and submit representative details with 09-club.pdf. As demo.admin open /delegations/ under Organizations. Approve with a unique username. Securely provide the displayed temporary password. Sign in on the public portal and replace it, then sign in again. Test suspension and revocation. The original demo.pending is a legacy approval example.

1. **New free registration.** In demo.new use the isolated fixture `30001010000910`, سامي اختبار رياضي محلي, phone `00000000000`, القاهرة, خريج and coach TEST. Expect 1 January 2000 and male. Download the test application, use 01 for its simulated signed copy and upload 03 and 11. Follow the shared steps with TEST-NEW. A permanent number, receipt and delivered card should appear.
2. **Individual renewal.** In Club A choose رامي and confirm his existing coach and education. Use TEST-SINGLE and finish the shared steps. No personal data re-entry is needed. Separately log in as demo.returning to see renewal for سارة.
3. **Batch renewal.** Choose آدم and منى in Club A, filter by name and confirm the count stays at two. Expect EGP 114 here. Complete each athlete’s own uploads, including enrollment for the student. Use one payment TEST-BATCH and one receipt. Approve both athletes. Compare their original coaches نور and رامي and stages خريج and جامعي.
4. **Organization approval.** Try demo.pending with correct credentials. Expect the Arabic review message. As demo.admin inspect the request and authorization, approve it, then log in with the original credentials. The roster should be empty.
5. **Financial checks.** TEST-TXN-0004 is already verified. TEST-TXN-0005 is invalid evidence. Administrative review can proceed separately. Verify TEST-TXN-0006 for سلمى in full and upload 07, then pause for step 6. Attempt to verify TEST-TXN-0007 for ليلى at 28.50 against 57. Expect refusal. Reject it with a reason. As Club B try using TEST-TXN-0004 for the replacement. Expect refusal. Use a fresh reference to upload new evidence and test a manual rejection.
6. **Correction.** As Club A open سلمى and request a coach correction. As demo.office use administrative review to change the pending application with a reason, then record the case decision under Exclusions and corrections. Check the verified payment remains valid and finish administrative approval. For an athlete without a pending application use Correct profile for coach or education.
7. **Delivery.** مازن already has an issued card received by Club A. It counts as delivered. Issue another PDF, record a single handover in التسليم والشحن, and confirm that delivered increases by one. No second confirmation is required.
8. **Transfer.** As Club A note مازن’s number, select transfer to Club B and upload 10. Approve in demo.office. His number should remain unchanged. Club B should see his profile, Club A should lose current profile access and the federation should retain history.
9. **Exclusion.** After step 2, open رامي, select «طلب استبعاد لاعب من النادي», choose a reason and enter notes. Incorrect affiliation requires evidence in this demo. Try a request for information, reply as Club A, then reject with a reason. Expect unchanged membership. Submit again. Resolve all pending registrations, record a separate clearance in demo.finance, then approve in demo.office with today’s date. Expect removal from the current roster, retained number, prior affiliation, payments and registrations, and an in-app notice. No automatic retirement or free classification.
10. **Reports.** Filter by exact season name and organization name above. Compare with the opening balances, receipt and delivery counts. Review approval events as demo.admin. Global counters explicitly labelled all and global activity are independent of transaction filters.
11. **Access controls.** Save a Club A profile URL and private file URL before transfer. Try opening them as Club B. Expect denied or not found. Repeat a completed renewal and attempt a finance action as demo.office. Both should be blocked.

**Minor case.** عمر appears in new application drafts and only enters the registered roster after final approval. In Club B open عمر’s unfinished draft. Try submitting with the missing documents. Then supply 01, 02, 04 and 05 as requested. His portrait is already uploaded. Check the reviewer cannot finish without guardian verification. Do not enter real data.

## Configuration and repeatable setup

The Super Administrator replaces the registration PDF from Settings → Official document templates. The signed copy belongs to the applicant's draft. Use Settings → Policies, Requirements, Options, Seasons and Exclusion rules for conditions. Keep the built-in policy names stable. Choose the request kind, audience and inclusive age range on a Requirement. Enable the corresponding policy. For legacy baseline form, birth, photo and guardian policies with no Requirement row, a disabled flag alone does not remove the safeguard. Use an explicit reviewed rule for any change. Age is evaluated at draft creation using the season's guardian threshold. Suggested education ages are advisory only. Refresh draft fees to add newly required document slots after configuration changes.

For an extracted source package install requirements in a private virtual environment and run `python demo_local.py --prepare`, `python demo_local.py --access` and `python demo_local.py` from the EAF folder. The launcher runs `python manage.py seed_demo_data` after migration under dedicated demo settings. The command refuses ordinary settings. Reopening preserves edits. To repeat the command manually in PowerShell after preparation use the same Python environment and a fresh shell.

```powershell
$box = (Resolve-Path ../../work/eaf-sandbox).Path
$env:EAF_HOME = Join-Path $box (Get-Content "$box/current" -Raw).Trim()
$env:EAF_STAGE = "0"
$env:EAF_MODE = "isolated-demo"
$env:DJANGO_SETTINGS_MODULE = "demo_settings"
python manage.py seed_demo_data
```

Close that shell after use. Run `python demo_local.py --reset` in a fresh shell to rotate. Keep the work directory private. The local setup can decrypt its own temporary credentials. Never copy the work folder into a web root or source control.

