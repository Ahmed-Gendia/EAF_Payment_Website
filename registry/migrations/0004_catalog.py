from django.db import migrations


def seed(apps, editor):
    Option = apps.get_model("registry", "Option")
    places = "القاهرة:Cairo|الجيزة:Giza|الإسكندرية:Alexandria|الدقهلية:Dakahlia|البحر الأحمر:Red Sea|البحيرة:Beheira|الفيوم:Fayoum|الغربية:Gharbia|الإسماعيلية:Ismailia|المنوفية:Monufia|المنيا:Minya|القليوبية:Qalyubia|الوادي الجديد:New Valley|السويس:Suez|أسوان:Aswan|أسيوط:Assiut|بني سويف:Beni Suef|بورسعيد:Port Said|دمياط:Damietta|الشرقية:Sharqia|جنوب سيناء:South Sinai|كفر الشيخ:Kafr El Sheikh|مطروح:Matrouh|الأقصر:Luxor|قنا:Qena|شمال سيناء:North Sinai|سوهاج:Sohag"
    stages = "ابتدائي:Primary|إعدادي:Preparatory|ثانوي:Secondary|تعليم فني:Technical|جامعي:University|دراسات عليا:Postgraduate|خريج:Graduate|غير طالب:Non-student"
    for category, values in [("place", places), ("stage", stages)]:
        for idx, pair in enumerate(values.split("|")):
            ar, en = pair.split(":")
            Option.objects.get_or_create(
                category=category,
                name=ar,
                defaults={"english": en, "student": category == "stage" and idx < 6},
            )
    User = apps.get_model("registry", "User")
    Approval = apps.get_model("registry", "Approval")
    for u in User.objects.filter(
        is_staff=False, authority__isnull=False, org__isnull=False
    ).select_related("org"):
        status = (
            "approved"
            if u.is_active and u.org.active
            else "pending" if not u.is_active and not u.org.active else "suspended"
        )
        Approval.objects.get_or_create(
            applicant=u, defaults={"organization": u.org, "status": status}
        )


class Migration(migrations.Migration):
    dependencies = [("registry", "0003_workflow")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
