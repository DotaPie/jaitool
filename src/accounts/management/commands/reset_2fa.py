# ---------------------------------------------------------------------------
# Resets one account's two-factor sign-in, as the Reset button on its Actions tab does.
# The way back in for the last admin, whom nobody else can reset.
# ---------------------------------------------------------------------------
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from accounts import two_factor
from core.activity import log_activity
from core.models import ActivityLog


class Command(BaseCommand):
    help = "Reset two-factor authentication for one account and end its sessions."

    def add_arguments(self, parser):
        parser.add_argument("email", help="The account's email address.")

    def handle(self, *args, email, **options):
        user = get_user_model().objects.filter(email__iexact=email.strip()).first()
        if user is None:
            raise CommandError(f"No account uses {email}.")
        if not user.two_factor_secret:
            self.stdout.write(f"{user.email} has no two-factor authentication. Nothing changed.")
            return
        two_factor.reset(user)
        log_activity(user, ActivityLog.Verb.EDITED, "two_factor_reset")
        self.stdout.write(f"Reset two-factor authentication for {user.email} and ended its sessions.")
