from django.db import migrations, models


DEMO_NAMES = {
    ("student:0000000001", "دانشجوی آزمایشی"): "آرمان رضایی",
    ("student:0000000002", "دانشجوی دوم آزمایشی"): "مریم احمدی",
    ("supporter:DEMO-IT", "پشتیبان آزمایشی فناوری اطلاعات"): "سینا کریمی",
    ("supporter:DEMO-EDU", "پشتیبان آزمایشی آموزش"): "نرگس محمدی",
}


def fill_names(apps, schema_editor):
    users = apps.get_model("accounts", "User").objects.using(schema_editor.connection.alias)
    pending = []
    fields = ["first_name", "last_name", "display_name"]
    for user in users.filter(role__in=["STUDENT", "SUPPORTER"]).iterator(chunk_size=500):
        full_name = DEMO_NAMES.get((user.login_name, user.display_name), user.display_name)
        parts = full_name.split(maxsplit=1)
        if len(parts) < 2:
            continue
        user.first_name, user.last_name = parts
        user.display_name = full_name
        pending.append(user)
        if len(pending) == 500:
            users.bulk_update(pending, fields)
            pending.clear()
    if pending:
        users.bulk_update(pending, fields)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0006_supporterprofile_contact_email_and_more")]

    operations = [
        migrations.AddField("user", "first_name", models.CharField(blank=True, max_length=150)),
        migrations.AddField("user", "last_name", models.CharField(blank=True, max_length=150)),
        migrations.RunPython(fill_names, migrations.RunPython.noop),
    ]
