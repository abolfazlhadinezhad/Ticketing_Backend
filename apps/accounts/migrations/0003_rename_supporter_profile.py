import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


SUPPORTER_CODE = r"^[A-Z0-9][A-Z0-9_.-]{0,63}$"


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_login_quota")]

    operations = [
        migrations.RemoveConstraint(model_name="professorprofile", name="professor_code_format"),
        migrations.RenameModel(old_name="ProfessorProfile", new_name="SupporterProfile"),
        migrations.RenameField(model_name="supporterprofile", old_name="professor_code", new_name="supporter_code"),
        migrations.AlterField(
            model_name="supporterprofile",
            name="supporter_code",
            field=models.CharField(max_length=64, unique=True, validators=[
                django.core.validators.RegexValidator(SUPPORTER_CODE),
            ]),
        ),
        migrations.AlterField(
            model_name="supporterprofile",
            name="user",
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="supporter_profile",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddConstraint(
            model_name="supporterprofile",
            constraint=models.CheckConstraint(
                condition=models.Q(supporter_code__regex=SUPPORTER_CODE), name="supporter_code_format",
            ),
        ),
    ]
