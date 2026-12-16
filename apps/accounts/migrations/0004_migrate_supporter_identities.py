import re

from django.db import migrations
from django.db.models import F


SUPPORTER_CODE = r"^[A-Z0-9][A-Z0-9_.-]{0,63}$"


def migrate_supporters(apps, schema_editor):
    database = schema_editor.connection.alias
    users = apps.get_model("accounts", "User").objects.using(database)
    profiles = apps.get_model("accounts", "SupporterProfile").objects.using(database)
    if profiles.exclude(user__role="PROFESSOR").exists():
        raise RuntimeError("Review migrated profile ownership before changing account roles.")

    # Existing staff accounts previously used an unprefixed login. Retain the
    # original account key and give each of them an allowlisted supporter code.
    # Codes from the renamed profiles take precedence in a collision.
    claimed = set(profiles.values_list("supporter_code", flat=True))
    legacy_supporters = users.filter(role="SUPPORTER").order_by("pk")
    reserved = claimed | {name.upper() for name in legacy_supporters.values_list("login_name", flat=True)}
    for user in legacy_supporters.iterator():
        code = user.login_name.upper()
        if code in claimed or not re.fullmatch(SUPPORTER_CODE, code):
            fallback = f"LEGACY-{user.pk.hex.upper()}"
            code = fallback
            suffix = 1
            while code in reserved:
                code = f"{fallback}-{suffix}"
                suffix += 1
        profiles.create(user_id=user.pk, supporter_code=code)
        claimed.add(code)
        reserved.add(code)

    for user in users.filter(role="PROFESSOR").iterator():
        fields = {"role": "SUPPORTER", "auth_version": F("auth_version") + 1}
        if user.login_name.startswith("professor:"):
            new_name = "supporter:" + user.login_name.removeprefix("professor:")
            if users.exclude(pk=user.pk).filter(login_name=new_name).exists():
                raise RuntimeError("Resolve a conflicting internal supporter login before migration.")
            fields["login_name"] = new_name
        users.filter(pk=user.pk).update(**fields)

    # Django's RenameModel preserves the content type. Rename its existing
    # permissions in place so their group and user relationships are retained.
    content_types = apps.get_model("contenttypes", "ContentType").objects.using(database)
    permissions = apps.get_model("auth", "Permission").objects.using(database)
    content_type = content_types.filter(app_label="accounts", model="supporterprofile").first()
    if content_type is None:
        content_type = content_types.filter(app_label="accounts", model="professorprofile").first()
        if content_type is not None:
            content_types.filter(pk=content_type.pk).update(model="supporterprofile")
    if content_type is not None:
        for action in ("add", "change", "delete", "view"):
            permissions.filter(
                content_type_id=content_type.pk, codename=f"{action}_professorprofile",
            ).update(codename=f"{action}_supporterprofile", name=f"Can {action} supporter profile")


class Migration(migrations.Migration):
    dependencies = [("accounts", "0003_rename_supporter_profile")]

    operations = [migrations.RunPython(migrate_supporters)]
