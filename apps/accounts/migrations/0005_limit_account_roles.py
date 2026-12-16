from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0004_migrate_supporter_identities")]

    operations = [
        migrations.RemoveConstraint(model_name="user", name="account_known_role"),
        migrations.AlterField(
            model_name="user",
            name="role",
            field=models.CharField(
                max_length=12, default="SUPPORTER",
                choices=[("ADMIN", "Administrator"), ("STUDENT", "Student"), ("SUPPORTER", "Supporter")],
            ),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.CheckConstraint(
                condition=models.Q(role__in=["ADMIN", "STUDENT", "SUPPORTER"]),
                name="account_known_role",
            ),
        ),
    ]
