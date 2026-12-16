from apps.accounts.models import Role
from apps.accounts.roster import RosterCommand


class Command(RosterCommand):
    help = "Import an authorized student roster with --file and an optional dry run."
    role = Role.STUDENT
