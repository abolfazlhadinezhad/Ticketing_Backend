from uuid import uuid4

from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class RoleMigrationTests(TransactionTestCase):
    def test_legacy_accounts_profiles_and_group_permissions_are_preserved(self):
        schema = connection.ops.quote_name(f"role_migration_{uuid4().hex}")
        with connection.cursor() as cursor:
            cursor.execute("SHOW search_path")
            original_path = cursor.fetchone()[0]
            cursor.execute(f"CREATE SCHEMA {schema}")
            cursor.execute(f"SET search_path TO {schema}")
        try:
            self.check_migration()
        finally:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('search_path', %s, false)", [original_path])
                cursor.execute(f"DROP SCHEMA {schema} CASCADE")

    def check_migration(self):
        before = [("accounts", "0002_login_quota")]
        after = [("accounts", "0005_limit_account_roles")]
        executor = MigrationExecutor(connection)
        executor.migrate(before)
        old = executor.loader.project_state(before).apps

        old_user = old.get_model("accounts", "User")
        old_profile = old.get_model("accounts", "ProfessorProfile")
        password = make_password("fixture-only-pw")
        former = old_user.objects.create(
            login_name="professor:00-DUAL", display_name="Legacy roster account",
            role="PROFESSOR", password=password, is_active=False, auth_version=3,
        )
        previous_profile = old_profile.objects.create(user=former, professor_code="00-DUAL")
        supporter = old_user.objects.create(
            login_name="00-dual", display_name="Legacy staff", role="SUPPORTER", password=password,
        )
        normal_supporter = old_user.objects.create(
            login_name="help.desk", display_name="Help desk", role="SUPPORTER", password=password,
        )
        orphan = old_user.objects.create(
            login_name="professor:ORPHAN", display_name="Unlisted", role="PROFESSOR", password=password,
        )
        admin = old_user.objects.create(
            login_name="admin", display_name="Administrator", role="ADMIN",
            is_staff=True, is_superuser=True, password=password,
        )
        student = old_user.objects.create(
            login_name="student:" + str(51).zfill(10), display_name="Student",
            role="STUDENT", password=password,
        )
        old.get_model("accounts", "StudentProfile").objects.create(user=student, student_number=str(51).zfill(10))
        content_type = old.get_model("contenttypes", "ContentType").objects.create(
            app_label="accounts", model="professorprofile",
        )
        permission = old.get_model("auth", "Permission").objects.create(
            name="Can view professor profile", codename="view_professorprofile", content_type=content_type,
        )
        group = old.get_model("auth", "Group").objects.create(name="Account reviewers")
        group.permissions.add(permission)

        executor = MigrationExecutor(connection)
        executor.migrate(after)
        new = executor.loader.project_state(after).apps
        users = new.get_model("accounts", "User").objects
        profiles = new.get_model("accounts", "SupporterProfile").objects
        self.assertEqual(users.count(), 6)
        self.assertEqual(set(users.values_list("role", flat=True)), {"STUDENT", "SUPPORTER", "ADMIN"})
        self.assertEqual(set(users.values_list("password", flat=True)), {password})
        converted = users.get(pk=former.pk)
        self.assertEqual(converted.login_name, "supporter:00-DUAL")
        self.assertEqual(converted.auth_version, 4)
        self.assertFalse(converted.is_active)
        self.assertEqual(profiles.get(pk=previous_profile.pk).user_id, former.pk)
        self.assertEqual(profiles.get(pk=previous_profile.pk).supporter_code, "00-DUAL")
        self.assertEqual(profiles.get(user_id=supporter.pk).supporter_code, f"LEGACY-{supporter.pk.hex.upper()}")
        self.assertEqual(users.get(pk=supporter.pk).login_name, "00-dual")
        self.assertEqual(profiles.get(user_id=normal_supporter.pk).supporter_code, "HELP.DESK")
        self.assertFalse(profiles.filter(user_id=orphan.pk).exists())
        self.assertTrue(users.get(pk=admin.pk).is_superuser)
        self.assertTrue(new.get_model("accounts", "StudentProfile").objects.filter(user_id=student.pk).exists())
        membership = new.get_model("auth", "Group").objects.get(pk=group.pk)
        self.assertTrue(membership.permissions.filter(pk=permission.pk, codename="view_supporterprofile").exists())
        with self.assertRaises(IntegrityError), transaction.atomic():
            users.filter(pk=orphan.pk).update(role="PROFESSOR")
