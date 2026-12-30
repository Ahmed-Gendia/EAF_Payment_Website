"""Time limits for authenticated portal sessions. Activity never renews MFA."""

import time
from django import forms
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.utils.crypto import salted_hmac, constant_time_compare
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST, require_http_methods
from .models import SessionPolicy
from .registration import tr


def now():
    return int(time.time())


def role(u):
    if u.is_staff:
        if u.is_superuser:
            return "admin"
        return (
            "finance"
            if any(
                u.has_perm("registry." + p) for p in ("finance", "receipt", "reconcile")
            )
            else "staff"
        )
    return "club" if u.org_id else "athlete"


def binding(u):
    # Also invalidate on changes to group grants outside the account editor.
    rights = (
        u.pk,
        u.epoch,
        u.is_staff,
        u.is_superuser,
        u.org_id,
        u.get_session_auth_hash(),
        sorted(u.get_all_permissions()),
    )
    return salted_hmac("eaf-session", repr(rights), algorithm="sha256").hexdigest()


def begin(session, u):
    stamp = now()
    session.update(
        dict(epoch=u.epoch, mfa=stamp, started=stamp, activity=stamp, rights=binding(u))
    )


def limits(u):
    p = SessionPolicy.objects.filter(pk=role(u)).first() or SessionPolicy()
    return p.idle_minutes * 60, p.lifetime_hours * 3600


def clock(r):
    idle, life = limits(r.user)
    stamp = now()
    return dict(
        idle=r.session["activity"] + idle - stamp,
        absolute=r.session["started"] + life - stamp,
        fresh=r.session["mfa"] + 300 - stamp,
        binding=r.session["rights"],
    )


def check(r):
    from .guard import operational

    u = r.user
    if not u.is_authenticated:
        if "_auth_user_id" in r.session:
            r.session.flush()
        return
    if (
        u.is_staff != r.staff
        or u.epoch != r.session.get("epoch")
        or not operational(u)
        or not constant_time_compare(binding(u), r.session.get("rights", ""))
        or not all(k in r.session for k in ("started", "activity", "mfa"))
    ):
        logout(r)
        return
    c = clock(r)
    if min(c["idle"], c["absolute"]) <= 0:
        logout(r)
        return
    # Only navigation or a deliberate POST counts as activity.
    if (
        r.method == "GET"
        and r.headers.get("Sec-Fetch-Dest", "document") == "document"
        and not r.path.startswith(("/static/", "/session/", "/api/", "/file/"))
    ):
        r.session["activity"] = now()


@require_POST
def extend(r):
    if not r.user.is_authenticated:
        return JsonResponse({}, status=401)
    if not constant_time_compare(r.POST.get("binding", ""), r.session["rights"]):
        raise PermissionDenied
    r.session["activity"] = now()
    return JsonResponse(clock(r))


@sensitive_post_parameters()
@require_POST
def resume(r):
    from .views import throttle, otp
    from .guard import operational, log

    if throttle(r):
        return JsonResponse({}, status=429)
    u = authenticate(
        r, username=r.POST.get("username", ""), password=r.POST.get("password", "")
    )
    if not (
        u
        and u.is_staff == r.staff
        and operational(u)
        and (not r.user.is_authenticated or r.user.pk == u.pk)
        and constant_time_compare(binding(u), r.POST.get("binding", ""))
        and (not r.staff or otp(u, r.POST.get("otp", "")))
    ):
        return JsonResponse({}, status=403)
    r.session.cycle_key()
    login(r, u)
    begin(r.session, u)
    log(r, "login")
    return JsonResponse(dict(clock(r), csrf=get_token(r)))


@require_http_methods(["GET", "POST"])
def security(r):
    from .guard import log

    if not r.user.is_authenticated or not r.staff or not r.user.is_superuser:
        raise PermissionDenied
    labels = dict(
        admin=tr("مدير النظام", "Super administrator"),
        finance=tr("المالية", "Finance"),
        staff=tr(
            "السكرتارية والكارنيهات والتقارير", "Secretariat, cards and reporting"
        ),
        club=tr("مفوض الهيئة", "Organization representative"),
        athlete=tr("اللاعب الحر", "Free athlete"),
    )
    existing = {p.role: p for p in SessionPolicy.objects.all()}
    form = forms.Form(r.POST if r.method == "POST" else None)
    rows = []
    for key, label in labels.items():
        p = existing.get(key, SessionPolicy(role=key))
        for field, lo, hi, unit in [
            ("idle_minutes", 5, 30, tr("دقائق الخمول", "Idle minutes")),
            ("lifetime_hours", 1, 8, tr("ساعات الجلسة", "Lifetime hours")),
        ]:
            form.fields[key + field] = forms.IntegerField(
                label=label + " — " + unit,
                min_value=lo,
                max_value=hi,
                initial=getattr(p, field),
            )
        rows.append((label, form[key + "idle_minutes"], form[key + "lifetime_hours"]))
    if form.is_valid():
        if now() - r.session["mfa"] > 300:
            raise PermissionDenied
        with transaction.atomic():
            for key in labels:
                p, _ = SessionPolicy.objects.select_for_update().get_or_create(role=key)
                old = (p.idle_minutes, p.lifetime_hours)
                p.idle_minutes = form.cleaned_data[key + "idle_minutes"]
                p.lifetime_hours = form.cleaned_data[key + "lifetime_hours"]
                new = (p.idle_minutes, p.lifetime_hours)
                if old != new:
                    p.full_clean()
                    p.save()
                    log(r, "session policy", p, f"{old} → {new}")
        messages.success(r, tr("تم تحديث مدد الجلسات.", "Session limits updated."))
        return redirect(r.path)
    return render(r, "security.html", dict(policies=rows))
