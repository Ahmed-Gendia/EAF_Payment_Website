import os
import re
from datetime import date
from django import forms
from django.core.exceptions import ValidationError
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone, translation


def tr(ar, en):
    return en if translation.get_language() == "en" else ar


def decode_id(value):
    number = value.translate(
        str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
    )
    if not re.fullmatch("[0-9]{14}", number):
        raise ValidationError(
            tr(
                "أدخل الرقم القومي المكوّن من ١٤ رقمًا فقط، دون مسافات أو حروف.",
                "Enter exactly 14 digits without spaces or letters.",
            )
        )
    if number[0] not in "23":
        raise ValidationError(
            tr(
                "يجب أن يبدأ الرقم القومي بالرقم ٢ أو ٣.",
                "The ID must start with 2 or 3.",
            )
        )
    try:
        year = (1900 if number[0] == "2" else 2000) + int(number[1:3])
        birth = date(year, int(number[3:5]), int(number[5:7]))
    except ValueError:
        raise ValidationError(
            tr(
                "تاريخ الميلاد داخل الرقم القومي غير صالح. راجع أرقام السنة والشهر واليوم.",
                "The ID contains an invalid birth date.",
            )
        )
    if birth >= timezone.localdate():
        raise ValidationError(
            tr(
                "تاريخ الميلاد المستخرج من الرقم القومي يجب أن يسبق اليوم.",
                "The birth date in the ID must be before today.",
            )
        )
    return number, birth, "M" if int(number[12]) % 2 else "F"


class RegistrationForm(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = "organization" in self.fields
        self.fields["national"] = forms.CharField(
            widget=forms.TextInput(
                attrs={
                    "inputmode": "numeric",
                    "autocomplete": "off",
                    "dir": "ltr",
                    "data-today": timezone.localdate().isoformat(),
                }
            )
        )
        self.fields["national"].help_text = tr(
            "أدخل ١٤ رقمًا لعرض تاريخ الميلاد والنوع تلقائيًا.",
            "Enter 14 digits to display birth date and gender.",
        )
        if self.club:
            limit = int(os.getenv("MAX_BYTES", 5000000)) / 1000000
            self.fields["file"].help_text = tr(
                f"أرفق خطاب النادي الذي يفوّض المسؤول بإدارة قيد اللاعبين. الصيغ المقبولة PDF أو JPG أو PNG بحد أقصى {limit:g} ميجابايت.",
                f"Upload the club letter authorizing this administrator. PDF, JPG or PNG up to {limit:g} MB.",
            )
            self.fields["file"].widget.attrs["accept"] = ".pdf,.jpg,.jpeg,.png"
            self.fields["password"].help_text = tr(
                "استخدم ١٢ حرفًا على الأقل.", "Use at least 12 characters."
            )
        self.fields["birth"] = forms.DateField(
            required=False,
            widget=forms.DateInput(
                format="%Y-%m-%d", attrs={"type": "date", "readonly": True}
            ),
        )
        self.fields["gender"] = forms.ChoiceField(
            required=False,
            choices=[("", "—"), ("M", tr("ذكر", "Male")), ("F", tr("أنثى", "Female"))],
            widget=forms.Select(attrs={"disabled": True}),
        )
        names = list(self.fields)
        names.remove("birth")
        names.remove("gender")
        pos = names.index("national") + 1
        self.order_fields(names[:pos] + ["birth", "gender"] + names[pos:])

    def configure(self):
        specific = {
            "national": tr(
                "الرقم القومي للمسؤول المفوّض" if self.club else "الرقم القومي للاعب",
                "Administrator national ID" if self.club else "Athlete national ID",
            ),
            "file": tr(
                "خطاب التفويض الرسمي من النادي", "Official club authorization letter"
            ),
            "name": tr(
                "اسم المسؤول المفوّض" if self.club else "اسم اللاعب الرباعي بالعربية",
                (
                    "Administrator full name"
                    if self.club
                    else "Athlete’s four-part Arabic name"
                ),
            ),
            "organization": tr("اسم النادي أو الجهة", "Club or organization name"),
            "coach": tr("اسم المدرب", "Coach name"),
            "region": tr("منطقة ألعاب القوى", "Athletics region"),
            "birth": tr("تاريخ الميلاد", "Date of birth"),
            "gender": tr("النوع", "Gender"),
        }
        for k, field in self.fields.items():
            if k in specific:
                field.label = specific[k]
            if (
                isinstance(field, forms.CharField)
                and not field.max_length
                and k not in ("national", "password")
            ):
                field.max_length = 400 if k == "address" else 160
            if translation.get_language() != "en":
                field.error_messages.update(
                    required=f"أدخل {field.label}.",
                    invalid=f"راجع حقل {field.label} وأدخل قيمة صحيحة.",
                    max_length=(
                        f"يجب ألا يتجاوز حقل {field.label} {field.max_length} حرفًا."
                        if isinstance(field, forms.CharField)
                        else "تجاوزت الحد المسموح."
                    ),
                )
        if self.club and translation.get_language() != "en":
            self.fields["file"].error_messages.update(
                required="أرفق خطاب التفويض الرسمي من النادي.",
                empty="ملف خطاب التفويض فارغ. اختر ملفًا آخر.",
                invalid="اختر ملفًا صالحًا لخطاب التفويض.",
            )
            self.fields["email"].error_messages[
                "invalid"
            ] = "أدخل بريدًا إلكترونيًا صالحًا مثل name@example.org."
            self.fields["password"].error_messages[
                "min_length"
            ] = "يجب ألا تقل كلمة المرور عن ١٢ حرفًا."

    def clean_password(self):
        password = self.cleaned_data["password"]
        validate_password(password)
        return password

    def clean_phone(self):
        phone = self.cleaned_data["phone"]
        if not re.fullmatch(r"\+?[\d ()-]+", phone) or not any(
            c.isdecimal() for c in phone
        ):
            raise ValidationError(
                tr(
                    "أدخل رقم هاتف بالأرقام دون حروف.",
                    "Enter a phone number without letters.",
                )
            )
        return phone

    def clean_name(self):
        name = self.cleaned_data["name"]
        if not self.club and not re.fullmatch(r"[ء-ي]+(?: +[ء-ي]+){3}", name):
            raise ValidationError(
                tr(
                    "أدخل اسم اللاعب من أربعة أسماء عربية تفصل بينها مسافات.",
                    "Enter four Arabic names separated by spaces.",
                )
            )
        return name

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if upload.size > int(os.getenv("MAX_BYTES", 5000000)):
            raise ValidationError(
                tr(
                    "حجم خطاب التفويض يتجاوز الحد الموضّح أدناه.",
                    "Authorization letter exceeds the stated size limit.",
                )
            )
        if not upload.name.lower().endswith((".pdf", ".jpg", ".jpeg", ".png")):
            raise ValidationError(
                tr(
                    "اختر خطاب التفويض بصيغة PDF أو JPG أو PNG.",
                    "Choose PDF, JPG or PNG.",
                )
            )
        return upload

    def clean(self):
        data = super().clean()
        for key, value in list(data.items()):
            field = self.fields[key]
            if (
                isinstance(field, forms.CharField)
                and field.max_length
                and len(value) > field.max_length
            ):
                self.add_error(
                    key,
                    tr(
                        f"لا يتجاوز {field.label} {field.max_length} حرفًا.",
                        f"Maximum {field.max_length} characters.",
                    ),
                )
        if "national" in data:
            try:
                number, birth, gender = decode_id(data["national"])
            except ValidationError as exc:
                self.add_error("national", exc)
            else:
                data["national"] = number
                for key, expected, msg in [
                    (
                        "birth",
                        birth,
                        tr(
                            "تاريخ الميلاد لا يطابق الرقم القومي. راجع الرقم.",
                            "Birth date does not match the ID.",
                        ),
                    ),
                    (
                        "gender",
                        gender,
                        tr(
                            "النوع لا يطابق الرقم القومي. راجع الرقم.",
                            "Gender does not match the ID.",
                        ),
                    ),
                ]:
                    if key not in self.errors:
                        if data.get(key) and data[key] != expected:
                            self.add_error(key, msg)
                        else:
                            data[key] = expected
        return data
