# ---------------------------------------------------------------------------
# Blocks until the configured database answers.
# depends_on is honoured by docker compose up and by nothing else.
# A container the daemon restarts on its own can start before db resolves, and migrate dies on it.
# ---------------------------------------------------------------------------
import sys
import time

from django.core.management.base import BaseCommand
from django.db import connection
from django.db.utils import OperationalError

POLL = 1.0


class Command(BaseCommand):
    help = "Wait for the configured database to accept a connection. Exit 1 if it never does."

    def add_arguments(self, parser):
        parser.add_argument("--timeout", type=int, default=60,
                            help="Seconds to keep trying before giving up (default 60).")

    def handle(self, *args, **options):
        deadline = time.monotonic() + options["timeout"]
        first = None
        while True:
            try:
                connection.ensure_connection()
            except OperationalError as exc:
                # Closed before the retry, or the wrapper keeps the failed attempt's state.
                connection.close()
                if first is None:
                    first = " ".join(str(exc).split())
                    self.stdout.write("Waiting for the database: %s" % first)
                if time.monotonic() >= deadline:
                    self.stderr.write("The database did not answer within %s seconds."
                                      % options["timeout"])
                    sys.exit(1)
                time.sleep(POLL)
                continue
            if first is not None:
                self.stdout.write(self.style.SUCCESS("The database is up."))
            return
