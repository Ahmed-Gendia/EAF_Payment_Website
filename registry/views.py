from .services import *
from .portal_workflows import configure, selection, pending_login, dashboard
from .wording import localize, caption, success
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from .registration import RegistrationForm, tr
from django.contrib import admin, messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ObjectDoesNotExist
from django.core.paginator import Paginator
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, JsonResponse, Http404
from django.urls import path
from django.conf.urls.static import static
from django.db.models import Q, Sum, Count
from django.views.decorators.http import require_POST
from django.views.i18n import set_language
import pyotp, time
from .guard import operational
from django.views.decorators.debug import sensitive_post_parameters
from django.utils.translation import get_language

labels = dict(
    zip(
        "username password otp email name phone title national birth gender governorate coach stage consent school identity number file total method bank reference date amount received checked reason status guardian receiver confirmation recipient address tracking destination decision region organization".split(),
        "اسم_المستخدم كلمة_المرور رمز_التحقق البريد_الإلكتروني الاسم_الرباعي الهاتف المسمى_الوظيفي الرقم_القومي تاريخ_الميلاد النوع المحافظة المدرب المرحلة_الدراسية موافقة_ولي_الأمر شهادة_دراسية_مطلوبة بطاقة_هوية_مطلوبة رقم_القيد الملف الإجمالي وسيلة_الدفع الحساب مرجع_المعاملة التاريخ المبلغ المبلغ_المستلم أؤكد_التحقق السبب الحالة تحققت_من_ولي_الأمر المستلم تأكيد_الاستلام المستلم العنوان رقم_التتبع الجهة_الجديدة القرار المنطقة الجهة".split(),
    )
)


def form(r, fields, registration=False):
    obj = type("Entry", (RegistrationForm if registration else f.Form,), fields.copy())(
        r.POST if r.method == "POST" else None, r.FILES or None
    )
    for k, v in obj.fields.items():
        if get_language() != "en":
            v.label = labels.get(k, k).replace("_", " ")
        elif k in {
            "otp",
            "national",
            "checked",
            "stage",
            "guardian",
            "number",
            "reason",
            "file",
            "title",
        }:
            v.label = {
                "otp": "Authenticator code",
                "national": "National ID",
                "checked": "I confirm verification",
                "stage": "Education",
                "guardian": "Guardian verified",
                "number": "Registration number",
                "reason": "Reason",
                "file": "Document",
                "title": "Job title",
            }[k]
        if isinstance(v, T) and not v.max_length:
            v.max_length = 160
            v.widget.attrs["maxlength"] = 160
    if registration:
        obj.configure()
    return obj


def page(r, **kw):
    return render(r, "home.html", kw)


def throttle(r):
    ip = r.META["REMOTE_ADDR"]
    if settings.STAGE and ip == "127.0.0.1":
        ip = r.META.get("HTTP_X_REAL_IP", ip)
    Attempt.objects.create(ip=ip)
    return (
        Attempt.objects.filter(
            ip=ip, created__gt=timezone.now() - datetime.timedelta(minutes=5)
        ).count()
        > 20
    )


def otp(u, code):
    step = int(time.time()) // 30
    return (
        u.otp
        and pyotp.TOTP(cipher().decrypt(u.otp).decode()).verify(code)
        and User.objects.filter(pk=u.pk, last_step__lt=step).update(last_step=step)
    )


@sensitive_post_parameters()
def entry(r, kind="login"):
    if r.user.is_authenticated:
        return redirect("/")
    if r.staff and kind != "login":
        raise PermissionDenied
    fields = dict(
        username=T(max_length=150),
        password=T(min_length=1 if kind == "login" else 12, widget=f.PasswordInput),
    )
    if kind != "login":
        fields.update(email=f.EmailField(), name=T(max_length=150), phone=T())
    if r.staff:
        fields["otp"] = T()
    obj = form(r, fields, kind == "club")
    if obj.is_valid():
        d = obj.cleaned_data
        try:
            require(
                not throttle(r), tr("انتظر خمس دقائق.", "Try again in five minutes.")
            )
            if kind == "login":
                u = authenticate(r, username=d["username"], password=d["password"])
                if not u:
                    pending_login(r, d)
                require(
                    u
                    and u.is_staff == r.staff
                    and (not u.org_id or u.org.active)
                    and (not r.staff or otp(u, d["otp"])),
                    tr(
                        "تعذر تسجيل الدخول. راجع بياناتك.",
                        "Login failed. Check your credentials.",
                    ),
                )
                require(operational(u), tr("الحساب غير متاح.", "Account unavailable."))
                login(r, u)
                sessions.begin(r.session, u)
                log(r, "login")
                if hasattr(u, "delegation") and u.delegation.expires:
                    return redirect("/first-password/")
            else:
                validate_password(d["password"])
                with transaction.atomic():
                    u = User(
                        username=d["username"],
                        first_name=d["name"],
                        phone=d["phone"],
                        email=d["email"],
                        is_active=True,
                    )
                    u.set_password(d["password"])
                    u.full_clean()
                    u.save()
                    log(r, "apply", u)
                messages.success(
                    r,
                    (
                        tr(
                            "تم إنشاء الحساب. يمكنك تسجيل الدخول.",
                            "Account created. Sign in to continue.",
                        )
                    ),
                )
            return redirect("/")
        except (ValidationError, IntegrityError) as e:
            log(r, "authentication failed")
            if hasattr(e, "error_dict"):
                obj.add_error(None, tr("راجع بيانات الحساب.", "Check account details."))
            else:
                obj.add_error(
                    None,
                    (
                        " · ".join(e.messages)
                        if isinstance(e, ValidationError)
                        else tr("تعذر الحفظ.", "Conflict.")
                    ),
                )
    return page(
        r,
        form=obj,
        entry=kind,
        title=(
            {
                "login": "Sign in",
                "club": "Organization application",
                "free": "Free athlete account",
            }[kind]
            if get_language() == "en"
            else {
                "login": "تسجيل الدخول",
                "club": "طلب حساب جهة",
                "free": "حساب لاعب حر",
            }[kind]
        ),
    )


@require_POST
def leave(r):
    log(r, "logout")
    logout(r)
    return redirect("/")


def allowed(u, k):
    if k == "link" and can(u, "finance") and not u.is_superuser:
        return False
    if k == "template":
        return u.is_staff and u.is_superuser
    return can(u, actions[k][0]) if actions[k][0] else not u.is_staff


@sensitive_post_parameters()
def change(r, action, key):
    api = r.path.startswith("/api/")
    if (
        not r.user.is_authenticated
        or action not in actions
        or not allowed(r.user, action)
    ):
        raise PermissionDenied
    if api and r.method != "POST":
        return JsonResponse({}, status=405)
    perm, label, fields = actions[action]
    if action in {
        "review",
        "finalize",
        "ask",
        "answer",
        "correct",
        "issue",
        "deliver",
        "link",
        "document",
        "upload",
        "receipt",
        "verify",
        "reject",
        "returnproof",
        "authorize",
        "decide",
        "template",
    } and not re.fullmatch("[0-9]{1,18}", key):
        raise Http404
    s = Season.objects.filter(active=True).first()
    slot = None
    if not api and action == "renew" and r.user.org_id and r.method == "GET":
        return redirect("/do/multi/0/")
    if not api and action == "submit":
        prior = get_object_or_404(batches(r.user), pk=key)
        if prior.item_set.filter(kind="renew").exists():
            if r.method != "POST":
                return redirect("/")
            try:
                resumed = renew_to_payment(
                    r, "multi" if prior.org_id else "renew",
                    list(prior.item_set.values_list("athlete_id", flat=True)), prior.season
                )
            except (ValidationError, IntegrityError, ObjectDoesNotExist):
                raise PermissionDenied
            return redirect(f"/do/payment/{resumed.pk}/")
    if not api and (
        action == "multi"
        or (
            action == "renew"
            and r.user.org_id
            and r.method == "GET"
            and not r.GET.get("athlete")
        )
    ):
        outcome = selection(r, action, s)
        if not isinstance(outcome, tuple):
            return outcome
        selected, slot = outcome
    if not api and r.method == "POST" and action in ("renew", "multi"):
        try:
            if action == "renew":
                pk = r.POST.get("athlete")
                if not r.user.org_id and not pk:
                    pk = roster(r.user).get().pk
                selected = [pk]
            result = renew_to_payment(r, "renew" if len(selected) == 1 else action, selected, s)
        except (ValidationError, IntegrityError, ObjectDoesNotExist, ValueError):
            raise PermissionDenied
        if slot:
            r.session.pop(slot, None)
            r.session[slot + "-last"] = [r.get_full_path(), sorted(r.POST.getlist("athletes")), selected]
        return redirect(f"/do/payment/{result.pk}/")
    obj = form(r, fields, action == "new")
    extra = configure(r, action, obj, s, key)
    if not r.user.is_staff:
        try:
            if action in ("payment", "submit"):
                target = batches(r.user).get(pk=key)
                extra.update(price=target.total, season=target.season)
                if action == "payment":
                    if not clearance.inspect_batch(target).payable:
                        raise PermissionDenied
                    extra["request_batch"] = target
                    obj.initial.update(amount=target.total)
                    if len(target.lines) > 1 or hasattr(target, "selection"):
                        obj.fields["confirmed_items"] = f.MultipleChoiceField(
                            choices=[(str(i.pk), i.athlete.name) for i in target.lines],
                            widget=f.MultipleHiddenInput,
                            initial=[str(i.pk) for i in target.lines],
                        )
            if action == "upload":
                doc = Document.objects.get(pk=key, item__batch__in=batches(r.user))
                if (
                    not a_match(doc.item.athlete, r.user)
                    or doc.item.approved
                    or doc.label not in rules(doc.item)
                ):
                    raise PermissionDenied
                extra["signed_form"] = doc.label == FORM
                if (
                    doc.label == GUARDIAN
                    or Policy.objects.filter(
                        name=doc.label, applies="guardian"
                    ).exists()
                ):
                    extra["optional_forms"] = [
                        p
                        for p in Policy.objects.filter(
                            applies="guardian", enabled=True, template__isnull=False
                        )
                        if template_allowed(p)
                    ]
                from .templatetags.portal import language

                obj.fields["file"].label = language(doc.label)
            if action == "transfer" and (
                not r.user.org_id or not roster(r.user).filter(pk=key).exists()
            ):
                raise PermissionDenied
        except (ObjectDoesNotExist, ValueError, ValidationError):
            raise PermissionDenied
    if action == "template" and not any(
        template_allowed(p) for p in Policy.objects.filter(pk=key)
    ):
        raise PermissionDenied
    if (
        action == "answer"
        and not Item.objects.filter(pk=key, batch__in=batches(r.user))
        .exclude(question="")
        .exists()
    ):
        raise PermissionDenied
    localize(obj, action)
    if action in ("ask", "answer"):
        obj.fields["reason"].label = caption(action)
    if not api and action in ("verify", "reject", "returnproof", "receipt"):
        payment = get_object_or_404(Payment, pk=key, batch__submitted__isnull=False)
        extra.update(
            transaction_info=payment,
            parent="/finance/" + payment.batch.ref + "/",
            parent_label=payment.batch.ref,
        )
    if not api and action in ("review", "document", "ask", "correct", "finalize"):
        entry_item = (
            get_object_or_404(Item, pk=key, batch__submitted__isnull=False)
            if action != "document"
            else get_object_or_404(
                Document, pk=key, item__batch__submitted__isnull=False
            ).item
        )
        extra.update(
            review_info=entry_item,
            parent=f"/review/{entry_item.pk}/",
            parent_label=entry_item.batch.ref,
        )
    if action == "payment":
        obj.fields["reference"].label = tr(
            "الرقم المرجعي للمعاملة", "Transaction reference"
        )
        obj.fields["reference"].help_text = tr(
            "الرقم المرجعي هو الرقم التعريفي للمعاملة المالية الظاهر في تفاصيل تأكيد التحويل بجوار «رقم العملية» أو «الرقم المرجعي» بالبنك أو التطبيق، ويستخدم للتحقق من عملية السداد ومطابقتها بالسجلات البنكية.",
            "Enter the original reference issued by the bank or transfer app, including leading zeros.",
        )
        obj.fields["file"].label = tr("صورة إثبات التحويل", "Transfer evidence")
        obj.fields["file"].help_text = tr(
            "يجب أن يظهر الرقم المرجعي للمعاملة وقيمة المبلغ المحول بوضوح في صورة إثبات السداد.",
            "Show both the reference and transferred amount clearly.",
        )
        obj.fields["file"].widget.attrs["accept"] = ".png,.jpg,.jpeg"
        obj.fields["date"].label = tr("تاريخ التحويل", "Transfer date")
        obj.fields["amount"].label = tr(
            "المبلغ المحول بالجنيه المصري", "Transferred amount (EGP)"
        )
        bank = payment_bank()
    if action == "verify":
        obj.fields["checked"].label = tr(
            "طابقت العملية يدويًا مع كشف حساب الاتحاد",
            "I manually matched this transfer to federation bank records",
        )
    if action == "document":
        obj.fields["reason"].required = r.POST.get("status") == "correction"
        obj.fields["status"].choices = [
            ("accepted", tr("قبول المستند", "Approve document")),
            ("correction", tr("طلب مستند مصحح", "Request replacement")),
        ]
    if (
        action == "document"
        and r.method == "GET"
        and r.GET.get("status") in ("accepted", "correction")
    ):
        obj.initial["status"] = r.GET["status"]
    if action == "correct" and not key.isdigit():
        raise Http404
    if action == "correct" and key.isdigit():
        item = Item.objects.filter(
            pk=key, batch__submitted__isnull=False, approved=None
        ).first()
        if not item:
            raise Http404
        obj.initial.update(
            name=item.athlete.name,
            phone=item.athlete.phone,
            governorate=item.athlete.governorate,
            coach=item.coach,
            stage=item.stage,
        )
    if action == "submit":
        obj.initial["total"] = target.total
    if action == "transfer":
        from .templatetags.portal import language

        extra["optional_forms"] = Policy.objects.filter(
            applies="transfer", enabled=True, template__isnull=False
        )
        obj.fields["file"].help_text = "PDF · " + ", ".join(
            map(
                language,
                Policy.objects.filter(applies="transfer", enabled=True).values_list(
                    "name", flat=True
                ),
            )
        )
    if action == "multi":
        if not r.user.org_id:
            raise PermissionDenied
        if slot:
            obj.data = r.POST.copy()
            obj.data.setlist("athletes", selected)
        ids = obj.data.getlist("athletes") if obj.is_bound else []
        try:
            obj.fields["athletes"].choices = [
                (str(a.pk), a.name)
                for a in candidates(roster(r.user), s).filter(
                    pk__in=ids, eligibility="eligible"
                )
            ]
        except ValidationError:
            obj.fields["athletes"].choices = []
    if obj.is_valid():
        try:
            if perm and time.time() - r.session["mfa"] > 300:
                raise ValidationError(
                    tr(
                        "أعد تسجيل الدخول لتأكيد هويتك.",
                        "Sign in again to verify your identity.",
                    )
                )
            require(
                all(
                    not isinstance(v, str) or len(v) <= 160
                    for v in obj.cleaned_data.values()
                )
            )
            with transaction.atomic():
                result = process(r, action, key, obj.cleaned_data)
                log(
                    r,
                    action,
                    result,
                    obj.cleaned_data.get("decision", "")
                    + " "
                    + obj.cleaned_data.get("reason", ""),
                )
                if action=="new" and not api and not r.user.org_id:
                    b = process(r, "submit", result.batch_id, {"total":result.batch.total})
                    log(r,"submit",b)
                    return redirect(f"/do/payment/{b.pk}/")
            if api:
                return JsonResponse({"id": str(result.pk)})
            if slot:
                r.session.pop(slot, None)
            messages.success(r, success(action, obj.cleaned_data))
            if action == "submit":
                return redirect(f"/do/payment/{result.pk}/")
            if action in ["verify", "receipt", "reject", "returnproof"]:
                return redirect("/finance/" + result.batch.ref + "/")
            if action in ["review", "finalize", "correct", "ask", "document"]:
                return redirect(
                    "review-item",
                    pk=result.item_id if action == "document" else result.pk,
                )
            if action == "template":
                return redirect("/settings/templates/")
            if action == "link":
                return redirect("/?view=review")
            return redirect("/")
        except (ValidationError, IntegrityError, ObjectDoesNotExist, ValueError) as e:
            log(r, "blocked " + action)
            if action == "new" and isinstance(e, IntegrityError):
                obj.add_error(
                    "national",
                    tr(
                        "تعذر إنشاء قيد جديد. تحقق من الرقم القومي ومن وجود قيد سابق أو مسودة لهذا الحساب.",
                        "Check the ID and any previous registration or draft.",
                    ),
                )
            elif hasattr(e, "error_dict"):
                obj.add_error(None, e)
            else:
                obj.add_error(
                    None,
                    (
                        " · ".join(e.messages)
                        if isinstance(e, ValidationError)
                        else tr(
                            "تعذر التنفيذ، راجع البيانات والحالة.",
                            "Conflict or unavailable.",
                        )
                    ),
                )
    if api:
        return JsonResponse(obj.errors.get_json_data(), status=400)
    return page(
        r,
        title=caption(action),
        **extra,
        form=obj,
        key=key,
        action=action,
        banks=[bank] if action == "payment" and bank else [],
    )


def batches(u):
    q = (
        Batch.objects.filter(combined_into=None)
        .select_related("org", "season")
        .order_by("-created")
    )
    if not u.is_staff:
        return q.filter(**scope(u))
    if not any(
        can(u, p)
        for p in "roster review documents correct reconcile finance receipt finalize deliver issue".split()
    ):
        return q.none()
    return q.filter(submitted__isnull=False)


def timeline(b):
    lines = list(b.item_set.all())
    events = [(b.submitted or b.created, tr("تقديم طلب تجديد","Renewal submitted") if lines and lines[0].kind=="renew" else tr("طلب قيد جديد","New registration"))]
    for p in b.payment_set.all():
        if p.submitted:
            events.append((p.submitted,tr("إرسال إثبات السداد للمراجعة","Evidence submitted")))
        if p.verified_at and p.status=="verified":
            events.append((p.verified_at,tr("تم اعتماد السداد","Payment verified")))
        if p.receipt_id:
            stamp = Event.objects.filter(action="receipt",target=str(p.pk)).order_by("-pk").first()
            if stamp:
                events.append((stamp.created,tr("تم رفع إيصال السداد الرسمي","Official receipt uploaded")))
    for i in lines:
        if i.approved:
            events.append((i.approved,tr("اعتماد القيد","Registration approved")))
    return sorted(set(events), reverse=True)


def activity(u, q):
    recent = []
    for b in q.prefetch_related("item_set","payment_set")[:8]:
        for stamp,label in timeline(b):
            recent.append((stamp,label,b.ref,"/?view=requests&request="+b.ref,b.total,b.item_set.count()))
    for c in details.visible_cases(u)[:5]:
        label = tr("تقديم تعديلات اللاعب","Profile submitted")
        if c.status=="approved":
            label = tr("تم اعتماد تعديل بيانات اللاعب","Profile approved")
        elif c.status=="cancelled":
            label = tr("إلغاء طلب التعديل","Profile changes cancelled")
        elif c.status=="more":
            label = tr("مطلوب استكمال البيانات","Information requested")
        elif c.status=="declined":
            label = tr("رفض التعديلات","Changes declined")
        stamp = c.reviewed or c.submitted
        if c.status=="cancelled":
            stamp = Event.objects.filter(action="cancel profile changes",target=str(c.pk)).values_list("created",flat=True).first() or stamp
        recent.append((stamp,label,c.ref,f"/cases/{c.pk}/",0,1))
    for b in Batch._base_manager.filter(**scope(u),cancelled_at__isnull=False).order_by("-cancelled_at")[:5]:
        recent.append((b.cancelled_at,tr("إلغاء التجديد","Renewal cancelled"),b.ref,"/?view=requests&q="+b.ref,0,0))
    if u.org_id:
        for t in Transfer.objects.filter(source=u.org).order_by("-created")[:5]:
            recent.append((t.created,tr("طلب انتقال لاعب","Player transfer"),t.ref,f"/?view=transfers#transfer-{t.pk}",0,1))
    return sorted(recent,key=lambda x:x[0],reverse=True)[:6]


def home(r):
    u = r.user
    if not u.is_authenticated:
        return entry(r)
    s = Season.objects.filter(active=True).first()
    tab = r.GET.get("view", "home")
    if u.is_staff and tab == "claims":
        return redirect("/?view=review")
    if u.is_staff and tab in (
        "all",
        "transactions",
        "new",
        "renew",
        "multi",
        "review",
        "payments",
        "receipts",
        "cards",
        "delivery",
        "claims",
    ):
        return operations.queue(r, tab)
    q, extra = dashboard(r, batches(u), s)
    if not u.is_staff and tab=="home":
        extra["recent"] = activity(u,batches(u))
        if not u.org_id and extra.get("person"):
            member = Item.objects.filter(athlete=extra["person"],season=s, batch__in=batches(u),
                                         approved__isnull=False).select_related("batch","card").first()
            if member:
                operations.payments(member.batch)
                extra["membership"] = member
    selected = r.GET.get("request") if not u.is_staff and tab=="requests" else None
    if selected:
        q = q.filter(ref=selected)
        if not q.exists():
            raise Http404
        extra["detail"] = True
    term = r.GET.get("q", "")[:100]
    finance = (
        not u.is_staff or can(u, "reconcile") or can(u, "finance") or can(u, "receipt")
    )
    people = not u.is_staff or any(
        can(u, p)
        for p in [
            "roster",
            "review",
            "documents",
            "correct",
            "finalize",
            "deliver",
            "issue",
        ]
    )
    if term:
        cond = Q(org__name__icontains=term) | Q(ref__icontains=term)
        if people:
            cond |= Q(item__athlete__name__icontains=term) | Q(
                item__athlete__identifier__value=term
            )
        if finance:
            cond |= Q(payment__reference=term)
        q = q.filter(cond).distinct()
    if re.fullmatch("[0-9]{1,18}", r.GET.get("season", "")):
        q = q.filter(season_id=r.GET["season"])
    if r.GET.get("status"):
        q = q.filter(item__status=r.GET["status"]).distinct()
    rows = Paginator(
        q.prefetch_related(
            "item_set__athlete__identifier_set",
            "item_set__athlete__historicalregistration",
            "item_set__document_set",
            "item_set__card__shipment",
            "item_set__card__delivery_set",
            "payment_set__bank",
        ),
        10,
    ).get_page(r.GET.get("page"))
    if not u.is_staff:
        from .seasonal import custody

        for batch in rows:
            operations.payments(batch)
            batch.identity_item = next((i for i in batch.item_set.all()
                if batch.submitted and i.kind=="renew" and not i.approved
                and a_match(i.athlete,u) and getattr(getattr(i.athlete,"historicalregistration",None),"needs_update",False)),None)
            batch.missing = any(not i.approved and (i.question or any(
                not d.file_id or d.status=="correction" for d in applicable(i))) for i in batch.item_set.all())
            if selected:
                batch.timeline = timeline(batch)
                extra["title"] = tr("تفاصيل الطلب", "Request details")
            batch.renewal_draft = not batch.submitted and any(
                i.kind == "renew" for i in batch.item_set.all()
            )
            if batch.submitted and not batch.paid:
                clearance.inspect_batch(batch)
                batch.cancel_allowed = (batch.payable and not batch.attempts
                                        and all(i.kind == "renew" for i in batch.lines))
            for item in batch.item_set.all():
                item.hidden_row = (
                    tab == "cards"
                    and r.GET.get("custody") in ("ready", "delivered")
                    and custody(getattr(item, "card", None)) != r.GET["custody"]
                ) or (
                    tab == "requests"
                    and r.GET.get("approval") == "open"
                    and bool(item.approved)
                )
    transfers = (
        Transfer.objects.filter(decision="pending")
        if can(u, "move")
        else Transfer.objects.filter(source=u.org) if u.org_id else []
    )
    notices = list(u.notice_set.order_by("-pk")[:100 if tab == "notices" else 8]) if not u.is_staff or finance else []
    if not u.is_staff:
        refs = {n.pk: n.body.split("·")[-1].strip() for n in notices}
        links = {b.ref: ("/?view=requests&q=" if b.cancelled_at else "/?view=requests&request=")+b.ref for b in Batch._base_manager.filter(**scope(u), ref__in=refs.values())}
        if tab == "requests" and term:
            extra["archived"] = Batch._base_manager.filter(**scope(u), ref=term, cancelled_at__isnull=False).first()
        links.update({c.ref: f"/cases/{c.pk}/" for c in details.visible_cases(u).filter(ref__in=refs.values())})
        links.update({t.ref: f"/?view=transfers#transfer-{t.pk}" for t in (transfers.filter(ref__in=refs.values()) if u.org_id else [])})
        for n in notices:
            n.action_required = any(word in n.body for word in ("مطلوب","استكمال","تصحيح","رفض","يمكنك الآن"))
            n.link = links.get(refs[n.pk], f"/?view=notices#notice-{n.pk}")
        if tab == "notices" and r.method == "POST" and r.POST.get("read") == "yes":
            u.notice_set.filter(read_at=None).update(read_at=timezone.now())
            return redirect("/?view=notices")
        if tab == "home":
            transfers = []
    return page(
        r,
        rows=rows,
        **extra,
        people=people,
        finance=finance,
        term=term,
        season=s,
        seasons=Season.objects.all(),
        prices=[fee(s, u, k) for k in ["new", "renew"]] if s and not u.is_staff else [],
        available=[k for k in actions if allowed(u, k)],
        notices=list({n.body:n for n in reversed(notices)}.values())[::-1],
        transfers=transfers,
        events=(
            Event.objects.order_by("-pk")[:100]
            if can(u, "audit") and extra["tab"] == "audit"
            else []
        ),
        query=r.GET.urlencode(),
    )


def download(r, key):
    u = r.user
    if not u.is_authenticated:
        raise PermissionDenied
    q = batches(u)
    ok = any(
        template_allowed(p)
        for p in Policy.objects.filter(template_id=key, enabled=True)
    )
    if u.is_superuser and r.staff:
        ok |= Delegation.objects.filter(letter_id=key).exists()
    if (
        u.is_staff
        and can(u, "review")
        and can(u, "correct")
        and time.time() - r.session.get("mfa", 0) <= 300
    ):
        ok |= IdentityUpdate.objects.filter(proof_id=key).exists()
    if allowed(u, "link"):
        ok |= Claim.objects.filter(proof_id=key).exists()
    if can(u, "organizations"):
        ok |= User.objects.filter(authority_id=key).exists()
    if can(u, "move") or u.org_id:
        ok |= Transfer.objects.filter(
            file_id=key, **({} if u.is_staff else {"source": u.org})
        ).exists()
    for field, perms in [
        ("item__document__file", ["documents", "review"]),
        ("item__card__file", ["issue", "deliver"]),
        ("payment__proof", ["reconcile", "finance"]),
        ("payment__receipt", ["receipt", "finance", "reconcile"]),
    ]:
        if not u.is_staff or any(can(u, p) for p in perms):
            lookup = {field: key}
            if field.startswith("item__") and not u.is_staff:
                lookup["item__cancelled_at"] = None
                lookup["item__athlete__org_id"] = u.org_id
                if not u.org_id:
                    lookup["item__athlete__owner"] = u
            ok |= q.filter(**lookup).exists()
    if not ok:
        cases = details.visible_cases(u)
        if u.is_staff:
            kinds = [
                kind
                for kind, perm in (("exclude", "exclude"), ("correct", "correct"))
                if can(u, perm)
            ]
            cases = cases.filter(category__in=kinds)
        ok = cases.filter(evidence_id=key).exists()
    if not ok:
        raise PermissionDenied
    blob = Blob.objects.get(pk=key)
    log(r, "download", blob)
    inline = (
        r.GET.get("preview") == "1"
        and can(u, "organizations")
        and User.objects.filter(authority_id=key).exists()
    )
    inline = inline or (r.GET.get("preview")=="1" and Payment.objects.filter(
        batch__in=q, receipt_id=key, status="verified").exists())
    inline = inline or blob.kind == "jpeg" and r.GET.get("photo") == "1"
    return HttpResponse(
        cipher().decrypt(blob.payload),
        content_type="application/pdf" if blob.kind == "pdf" else "image/jpeg",
        headers={
            "Content-Disposition": ("inline" if inline else "attachment")
            + '; filename="EAF.'
            + blob.kind
            + '"'
        },
    )


def account(r):
    if not r.user.is_authenticated or r.user.is_staff:
        raise PermissionDenied
    obj = PasswordChangeForm(r.user, r.POST or None)
    if obj.is_valid():
        update_session_auth_hash(r, obj.save())
        r.session["rights"] = sessions.binding(r.user)
        log(r, "password changed")
        messages.success(r, tr("تم تغيير كلمة المرور.", "Password changed."))
        return redirect("/")
    return page(r, form=obj, title=tr("تغيير كلمة المرور", "Change password"))


from . import details, operations

from . import sessions, clearance

from . import delegation, legacy

urlpatterns = [
    path("renewals/<uuid:pk>/cancel/", clearance.cancel_renewal),
    path("payments/select/", clearance.selection),
    path("review/bulk/", clearance.approve_many),
    path("session/extend/", sessions.extend),
    path("session/resume/", sessions.resume),
    path("settings/security/", sessions.security),
    path("settings/", operations.configuration),
    path("settings/templates/", operations.configuration, {"templates": True}),
    path("review/<int:pk>/", operations.review, name="review-item"),
    path("finance/<str:ref>/", operations.finance),
    path("organizations/<int:pk>/", details.organization, name="organization"),
    path("athletes/<uuid:pk>/", details.athlete, name="athlete"),
    path(
        "athletes/<uuid:pk>/exclude/",
        details.request_case,
        {"category": "exclude"},
        name="exclude",
    ),
    path(
        "athletes/<uuid:pk>/correction/",
        details.request_case,
        {"category": "correct"},
        name="correction",
    ),
    path("cases/", details.cases, name="cases"),
    path("cases/<int:key>/", details.case_view, name="case"),
    path("account/", account),
    path("roster/", details.directory, name="roster"),
    path("", home),
    path("free/", entry, {"kind": "free"}),
    path("club/", delegation.apply),
    path("identity/<int:pk>/", legacy.update),
    path("delegations/", delegation.review),
    path("directory/", delegation.directory),
    path("first-password/", delegation.change_password),
    path("exit/", leave),
    path("language/", set_language),
    path("control/", admin.site.urls),
    path("file/<uuid:key>/", download),
    path("reports/", operations.reports),
    path("do/<str:action>/<str:key>/", change),
    path("api/v1/<str:action>/<str:key>/", change),
]
if not settings.STAGE:
    from django.views.static import serve

    urlpatterns.append(
        path("static/<path:path>", serve, {"document_root": settings.STATIC_ROOT})
    )
