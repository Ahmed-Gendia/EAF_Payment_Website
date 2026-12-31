# Renewal and payment page map

Open `outputs/EAF` in VS Code. Paths below start in that folder. Django routes are in `registry/views.py` under `urlpatterns`. Portal pages share `templates/home.html`, `assets/style.css` and `assets/session.js`.

| Page and route | View and form | Templates and scripts |
|---|---|---|
| Player roster · `/roster/` | `registry/details.py` directory and directory_context, GET filters | `templates/directory.html`, `templates/roster_table.html`, `templates/pagination.html` |
| Club renewal · `/do/multi/0/` | `registry/views.py` change, `registry/portal_workflows.py` selection, `registry/services.py` renew_to_payment. One selected athlete creates an individual renewal. | `templates/selection.html`, `assets/selection.js` |
| Independent athlete · `/do/new/0/` or `/do/renew/0/` | `registry/views.py` change, `registry/workflow.py` free_state, `registry/portal_workflows.py` configure | `templates/home.html`, `templates/details.html`, `assets/registration.js` |
| Player · `/athletes/<uuid>/` and `/athletes/<uuid>/correction/` | `registry/details.py` athlete, request_case and RequestForm | `templates/athlete.html`, `templates/profile_edit.html` |
| Changes · `/cases/` and `/cases/<key>/` | `registry/details.py` cases, case_view, Decision and cancellation POST | `templates/cases.html` |
| Request details · `/?view=requests&request=<ref>` | `registry/views.py` home and timeline, `registry/clearance.py` cancel_renewal POST at `/renewals/<uuid>/cancel/` | `templates/dashboard.html`, `templates/payment_action.html` |
| Official receipts · `/?view=receipts`, `/file/<uuid>/` | `registry/views.py` home and download. Use `?preview=1` for inline PDF. | `templates/official_receipt.html` |
| Finance · `/finance/<ref>/`, `/do/receipt/<payment-id>/` | `registry/operations.py` finance, `registry/views.py` change, `registry/services.py` receipt action | `templates/finance.html`, `templates/details.html` |
| Notices and membership · `/?view=notices`, `/?view=cards` | `registry/views.py` home, activity, mark-read POST | `templates/dashboard.html`, `templates/card_row.html` |
| Payment · `/do/payment/<batch-uuid>/` | change, dynamic form in `registry/views.py` from actions["payment"] in `registry/services.py`, require_payment in `registry/clearance.py` | `templates/home.html`, `templates/payment.html`, `templates/pay_lines.html`, `assets/payment.js` |
| Group unpaid requests · `/payments/select/` | `registry/clearance.py` selection, POST items | `templates/payment_select.html` |
| Payment account · `/control/registry/bank/` | `registry/admin.py` BankSettings and BankForm, `registry/models.py` Bank | Django Admin change form and built-in admin styling |
| Dashboard · `/`, `/?view=requests`, `/?view=payments` | `registry/views.py` home, `registry/portal_workflows.py` dashboard, GET filters and resume POST | `templates/home.html`, `templates/dashboard.html`, `templates/payment_action.html` |

## Manual edits

Change the beneficiary without editing code in [Super Admin → Payment accounts → Banque Misr](http://127.0.0.1:8001/control/registry/bank/4/change/). Edit **اسم المستفيد المعتمد** (`Bank.beneficiary`) and save. Keep only one bank active. The account belongs to this installation's database.

Edit Arabic and English text in the templates above, action labels in `registry/wording.py`, transfer field labels in `registry/views.py` and styling in `assets/style.css`. Use the existing static collection step for asset changes. Restart the local launcher after Python edits. Keep form names, CSRF tokens and server-side fee checks intact.
