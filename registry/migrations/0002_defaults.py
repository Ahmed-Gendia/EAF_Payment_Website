from django.db import migrations


def seed(apps, editor):
    Policy = apps.get_model("registry", "Policy")
    Retention = apps.get_model("registry", "Retention")
    for kind, label in [
        ("new", "استمارة / Form"),
        ("new", "ميلاد / Birth"),
        ("new", "صورة / Photo"),
        ("guardian", "هوية وموافقة ولي الأمر / Guardian ID and consent"),
        ("school", "إثبات دراسة / School enrollment"),
        ("identity", "بطاقة / Identity"),
    ]:
        Policy.objects.create(applies=kind, name=label)
    for name in [
        "Athletes",
        "Identity",
        "Birth",
        "Guardian",
        "Evidence",
        "Receipts",
        "Cards",
        "Audit",
        "Backups",
    ]:
        Retention.objects.create(name=name)


class Migration(migrations.Migration):
    dependencies = [("registry", "0001_initial")]
    operations = [migrations.RunPython(seed)]
