from .models import *
from . import sessions
from django.contrib.auth import logout
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.utils.translation import get_language
from django.middleware.locale import LocaleMiddleware
import time, re


class PortalLocale(LocaleMiddleware):
    def process_request(self, request):
        if request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME) not in {"ar", "en"}:
            request.META["HTTP_ACCEPT_LANGUAGE"] = "ar"
        return super().process_request(request)


def operational(user):
    if not user.org_id:
        return not hasattr(user, "approval")
    if not user.org.active:
        return False
    if settings.STAGE or user.org.sporting_region_id or hasattr(user, "delegation"):
        from django.utils import timezone

        d = getattr(user, "delegation", None)
        return bool(
            d
            and d.org_id == user.org_id
            and d.status == "approved"
            and d.season.active
            and (not d.expires or d.expires > timezone.now())
        )
    if hasattr(user, "approval") and (
        user.approval.status != "approved"
        or user.approval.organization_id != user.org_id
    ):
        return False
    return (
        not Approval.objects.filter(organization_id=user.org_id).exists()
        or Approval.objects.filter(
            organization_id=user.org_id, status="approved"
        ).exists()
    )


def can(u, p):
    if not u.is_staff:
        return False
    if (
        not u.is_superuser
        and p in ("finance", "reconcile", "receipt", "audit", "export", "fees")
        and u.groups.filter(name__in=["Secretariat", "Office"]).exists()
    ):
        return False
    return u.is_staff and u.has_perm("registry." + p)


def log(r, action, obj="", detail=""):
    u = r.user if r.user.is_authenticated else None
    Event.objects.create(
        actor=u,
        roles=",".join(u.groups.values_list("name", flat=True))[:500] if u else "",
        action=action,
        changes=getattr(obj, "_changes", None),
        target=str(getattr(obj, "pk", obj)),
        detail=re.sub(r"\d{14,}", "***", str(detail))[:2000],
    )


def context(r):
    from .portal_workflows import menu

    return dict(
        **menu(r),
        unread=r.user.notice_set.filter(read_at=None).values("body").distinct().count() if r.user.is_authenticated and not r.user.is_staff else 0,
        show_money=not r.user.is_staff
        or any(can(r.user, k) for k in ("finance", "receipt", "reconcile")),
        session_clock=sessions.clock(r) if r.user.is_authenticated else None,
        staff=r.staff,
        demo=getattr(settings, "DEMO", False),
        en=get_language() == "en",
        logo=(settings.BASE / "assets" / "logo.png").exists(),
    )


class Gate:
    def __init__(self, get_response):
        self.next = get_response

    def __call__(self, r):
        host = r.get_host().lower()
        r.staff = (
            host.split(":")[0] == settings.ALLOWED_HOSTS[1]
            if settings.STAGE
            else host == settings.LOCAL_PORTALS[1]
        )
        if not settings.STAGE and host not in settings.LOCAL_PORTALS:
            return HttpResponseForbidden()
        sessions.check(r)
        if (
            r.user.is_authenticated
            and hasattr(r.user, "delegation")
            and r.user.delegation.expires
            and r.path not in ("/first-password/", "/exit/", "/language/")
            and not (
                r.method in ("GET", "HEAD")
                and r.path in ("/static/style.css", "/static/logo.png", "/static/session.js")
            )
        ):
            return (
                redirect("/first-password/")
                if r.method == "GET"
                else HttpResponseForbidden()
            )
        if r.path.startswith("/control/") and not (r.staff and r.user.is_superuser):
            return redirect("/")
        if (
            r.path.startswith("/control/")
            and time.time() - r.session.get("mfa", 0) > 300
        ):
            response = render(r, "challenge.html", status=403)
        else:
            response = self.next(r)
        if (
            r.user.is_authenticated
            and r.method == "POST"
            and response.status_code < 400
        ):
            r.session["activity"] = sessions.now()
        if response.status_code in [403, 404]:
            log(r, "denied")
        response["Cache-Control"] = "no-store"
        response["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
        )
        return response
