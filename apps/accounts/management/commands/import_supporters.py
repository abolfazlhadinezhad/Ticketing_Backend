from apps.accounts.models import Role
from apps.accounts.roster import RosterCommand


class Command(RosterCommand):
    help = "Import an authorized supporter roster with --file and an optional dry run."
    role = Role.SUPPORTER
