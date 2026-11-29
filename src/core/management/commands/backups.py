# ---------------------------------------------------------------------------
# Lists and restores backups from the command line, for when the app's own pages cannot load.
# Run it without the entrypoint: its migrate and bootstraps can fail against a mismatched schema.
# The entrypoint runs --before-migrate itself, so every upgrade has a backup to go back to.
# ---------------------------------------------------------------------------
import getpass

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.template.defaultfilters import filesizeformat

from core import backups as store
from core.models import ActivityLog, SystemSettings, as_zone


def _size(n):
    return filesizeformat(n).replace("\xa0", " ")


# One column, never load(): before a restore the schema may not match this version's models.
def _zone():
    try:
        return as_zone(SystemSettings.objects.values_list("time_zone", flat=True).first())
    except DatabaseError:
        return as_zone(None)


def _taken(row):
    return row.created_at.astimezone(_zone()).strftime("%Y-%m-%d %H:%M")


class Command(BaseCommand):
    help = "List the backups, or restore one by name."

    def add_arguments(self, parser):
        action = parser.add_mutually_exclusive_group(required=True)
        action.add_argument("--list", action="store_true", help="List the backups, newest first.")
        action.add_argument("--restore", metavar="NAME", help="Restore the backup of that name, as --list prints it.")
        action.add_argument("--before-migrate", action="store_true",
                            help="Back up if migrations are pending; only the newest such backup is kept.")
        parser.add_argument("--noinput", "--no-input", action="store_false", dest="interactive",
                            help="Restore without asking first.")

    def handle(self, *args, **options):
        if options["list"]:
            self._list()
        elif options["before_migrate"]:
            self._before_migrate()
        else:
            self._restore(options["restore"], options["interactive"])

    def _before_migrate(self):
        try:
            made = store.before_migrate()
        except (store.BackupError, OSError) as exc:
            raise CommandError("The backup before migrating failed, so nothing was migrated. %s" % exc)
        if made is None:
            self.stdout.write("No backup needed: no migrations are pending, or the database is new.")
        else:
            self.stdout.write("Backed up as %s before migrating." % made.name)

    def _list(self):
        rows = store.listing()
        if not rows:
            self.stdout.write("No backups in the store.")
            return
        width = max(len(r.name) for r in rows)
        kind = max(len("KIND"), *(len(str(r.source_label)) for r in rows))
        by = max(len("CREATED BY"), *(len(r.creator) for r in rows))
        line = "%-*s  %-16s  %-*s  %9s  %-*s  %s"
        self.stdout.write(line % (width, "NAME", "TAKEN", kind, "KIND", "SIZE", by, "CREATED BY", "NOTE"))
        for r in rows:
            if r.broken:
                note = "UNREADABLE, cannot be restored"
            elif store.unknown_migrations(r.migrations):
                note = "NEWER VERSION, cannot be restored here"
            elif r.needs_key:
                note = "ANOTHER KEY, restoring asks for it"
            else:
                note = r.note
            self.stdout.write(line % (width, r.name, _taken(r), kind, r.source_label, _size(r.total),
                                      by, r.creator, note))

    def _restore(self, name, interactive):
        row = store.find(name)
        if row is None:
            raise CommandError("No backup is called %s. Run backups --list to see them." % name)
        if row.needs_key and not interactive:
            raise CommandError("%s was made with another backup key. Leave out --noinput to type that key."
                               % row.name)
        if interactive:
            answer = input("This replaces the database and every uploaded file with %s, taken %s. "
                           "Type yes to go on: " % (row.name, _taken(row)))
            if answer.strip().lower() != "yes":
                raise CommandError("Nothing was restored.")

        # getpass: the key is never echoed, and is used for this restore only.
        key = getpass.getpass("Backup key it was made with: ") if row.needs_key else ""
        try:
            with store.lock() as got:
                if not got:
                    raise CommandError("Another backup or restore is running. Try again in a moment.")
                snapshot, migrated = store.restore(row, key=key)
        except (store.BackupError, OSError) as exc:
            raise CommandError(str(exc))
        ActivityLog.objects.create(
            actor=None, verb=ActivityLog.Verb.RESTORED, entity_type=SystemSettings._meta.model_name,
            entity_id=1, entity_label=str(SystemSettings.load()),
            message="backup_restored", params={"name": row.name})
        self.stdout.write("Restored %s. Everything is as it was on %s." % (row.name, _taken(row)))
        self.stdout.write("The database as it stood before was saved first, as %s." % snapshot.name)
        if migrated:
            self.stdout.write("%d pending migrations were applied after the restore." % len(migrated))
