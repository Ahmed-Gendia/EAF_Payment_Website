from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import *
from .guard import log


class Control(admin.ModelAdmin):
    def save_model(self, r, obj, form, change):
        super().save_model(r, obj, form, change)
        log(r, "configure " + obj._meta.model_name, obj, form.changed_data)

    def has_delete_permission(self, r, obj=None):
        return False


class Accounts(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("EAF", {"fields": ("org", "code", "title", "department", "phone")}),
    )
    actions = ["revoke"]

    def get_readonly_fields(self, request, obj=None):
        if obj and hasattr(obj, "approval"):
            return (
                ("org", "is_active") if obj.approval.status != "approved" else ("org",)
            )
        return super().get_readonly_fields(request, obj)

    def revoke(self, r, queryset):
        for u in queryset:
            u.epoch += 1
            u.save()
            log(r, "revoke", u)

    def save_model(self, r, obj, form, change):
        obj.epoch += 1
        super().save_model(r, obj, form, change)
        log(r, "account", obj, form.changed_data)

    def has_delete_permission(self, r, obj=None):
        return False


admin.site.register(User, Accounts)
admin.site.register([Retention, Organization], Control)

from django import forms


class BankForm(forms.ModelForm):
    def clean(self):
        data = super().clean()
        if data.get("active") and not data.get("beneficiary"):
            self.add_error("beneficiary", "يجب تأكيد اسم المستفيد قبل تفعيل الحساب.")
        return data


@admin.register(Bank)
class BankSettings(Control):
    form = BankForm
    list_display = ("name", "active")

    def get_readonly_fields(self, request, obj=None):
        return ("account", "name") if obj and obj.payment_set.exists() else ()

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        for key, label in dict(
            name="اسم البنك",
            account="رقم الحساب",
            beneficiary="اسم المستفيد المعتمد",
            instructions="تعليمات السداد",
            instructions_en="Payment instructions (English)",
            active="متاح للسداد",
        ).items():
            if key in form.base_fields:
                form.base_fields[key].label = label
        return form


@admin.register(Season)
class Seasons(Control):
    def save_model(self, r, obj, form, change):
        super().save_model(r, obj, form, change)
        log(
            r,
            "prices",
            obj,
            [
                str(getattr(obj, k))
                for k in ["free_new", "free_renew", "club_new", "club_renew"]
            ],
        )


@admin.register(Policy)
class Rules(Control):
    exclude = ["template"]


admin.site.site_header = "EAF | إدارة المنظومة"
admin.site.register([Option, Requirement], Control)
admin.site.register(ExclusionRule, Control)
