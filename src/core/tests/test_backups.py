# ---------------------------------------------------------------------------
# Backup and restore, run for real: pg_dump, pg_restore and psql against the test database, both stores in a temp folder.
# test_buckets runs the same tests again with both stores in S3 and in Azure.
# TransactionTestCase: pg_dump sees committed rows only, and a restore cannot drop a table an open transaction holds.
# Security: a restore replaces the database and deletes every media file the backup lacks.
# So setUp first proves it points at the test database and at stores made for the test, and stops otherwise.
# ---------------------------------------------------------------------------
import dataclasses
import io
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pyrage
from django.conf import settings
from django.contrib.messages import get_messages
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage, storages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, override_settings
from django.urls import reverse

from accounts.models import User
from core import backups, storage
from core.models import ActivityLog
from inventory.models import Category

LOCAL = "django.core.files.storage.FileSystemStorage"


def _toasts(resp):
    return [str(m) for m in get_messages(resp.wsgi_request)]


def _sql(statement):
    with connection.cursor() as cur:
        cur.execute(statement)


class BackupTests(TransactionTestCase):
    def setUp(self):
        overridden = override_settings(**self._settings())
        overridden.enable()
        self.addCleanup(overridden.disable)
        if not settings.DATABASES["default"]["NAME"].startswith("test_"):
            self.fail("Not the test database: %s" % settings.DATABASES["default"]["NAME"])
        self._check_stores()

        # Cards are cached by name, and a name is a timestamp another test may repeat.
        cache.clear()
        self.admin = User.objects.create_superuser(email="admin@example.com", password="Admin-test-12345")

    def _settings(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        return {"STORAGES": {**settings.STORAGES,
                             "default": {"BACKEND": LOCAL, "OPTIONS": {"location": self.root / "media"}},
                             "backups": {"BACKEND": LOCAL, "OPTIONS": {"location": self.root / "backups"}}}}

    def _check_stores(self):
        for alias in ("default", "backups"):
            if not Path(storages[alias].location).is_relative_to(self.root):
                self.fail("The %s store is not the temporary folder: %s" % (alias, storages[alias].location))

    def _put(self, name, data):
        self.assertEqual(default_storage.save(name, ContentFile(data)), name)

    def _media(self):
        found = {}
        for name in storage.walk(default_storage):
            with default_storage.open(name, "rb") as fh:
                found[name] = fh.read()
        return found

    def _names(self):
        return sorted(Category.objects.values_list("name", flat=True))

    def _stored(self):
        store = storages["backups"]
        found = {}
        for name in storage.walk(store):
            with store.open(name, "rb") as fh:
                found[name] = fh.read()
        return found

    def _pool(self):
        return [name for name in self._stored() if name.startswith(backups.POOL + "/")]

    def _download(self, name):
        return b"".join(backups.download(backups.find(name)))

    def test_a_restore_brings_back_the_rows_and_files_and_keeps_an_undo(self):
        Category.objects.create(name="Parts")
        Category.objects.create(name="Tools")
        self._put("images/a.webp", b"one")
        self._put("files/manual.pdf", b"manual")
        made = backups.create(actor=self.admin)

        Category.objects.filter(name="Parts").update(name="Renamed")
        Category.objects.get(name="Tools").delete()
        Category.objects.create(name="Later")
        default_storage.delete("files/manual.pdf")
        self._put("images/b.webp", b"two")
        changed = (self._names(), self._media())

        taken, migrated = backups.restore(backups.find(made.name), actor=self.admin)
        self.assertEqual(migrated, [])
        self.assertEqual(self._names(), ["Parts", "Tools"])
        self.assertEqual(self._media(), {"images/a.webp": b"one", "files/manual.pdf": b"manual"})
        self.assertEqual((taken.source, taken.restoring, taken.created_by),
                         (backups.PRE_RESTORE, made.name, "admin@example.com"))

        backups.restore(backups.find(taken.name))
        self.assertEqual((self._names(), self._media()), changed)

    def test_a_backup_describes_itself(self):
        self._put("images/a.webp", b"one")
        self._put("files/manual.pdf", b"manual")
        made = backups.create(actor=self.admin)
        row = backups.listing()[0]
        self.assertEqual((row.name, row.source, row.creator, row.media_files, row.media_bytes, row.state_key),
                         (made.name, backups.MANUAL, "admin@example.com", 2, 9, "applicable"))
        self.assertRegex(row.name, backups.NAME_RE)

    def test_the_store_holds_nothing_readable(self):
        Category.objects.create(name="Secret category")
        self._put("images/a.webp", b"secret picture bytes")
        backups.create(actor=self.admin)
        stored = self._stored()
        sealed = {name: data for name, data in stored.items() if not name.endswith(backups.CARD)}
        self.assertEqual(len(sealed), 2)
        for name, data in stored.items():
            with self.subTest(name=name):
                self.assertNotIn(b"Secret category", data)
                self.assertNotIn(b"secret picture bytes", data)
                self.assertNotIn(backups.PGDMP_MAGIC, data)
        for data in sealed.values():
            self.assertTrue(data.startswith(backups.AGE_MAGIC))

    def test_a_restore_brings_back_no_session(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("home")).status_code, 200)
        cookie = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        made = backups.create(actor=self.admin)
        self.client.logout()
        backups.restore(backups.find(made.name))
        self.client.cookies[settings.SESSION_COOKIE_NAME] = cookie
        self.assertEqual(self.client.get(reverse("home")).status_code, 302)

    def test_a_downloaded_backup_uploads_and_restores(self):
        Category.objects.create(name="Parts")
        self._put("images/a.webp", b"one")
        made = backups.create(actor=self.admin)
        data = self._download(made.name)
        self.assertTrue(data.startswith(backups.AGE_MAGIC))
        backups.delete(backups.find(made.name))
        backups.sweep_pool()
        self.assertEqual(self._stored(), {})

        Category.objects.filter(name="Parts").update(name="Changed")
        default_storage.delete("images/a.webp")
        uploaded = backups.store_upload(SimpleUploadedFile("copy.jtbak", data), actor=self.admin)
        self.assertEqual((uploaded.is_uploaded, uploaded.uploaded_by), (True, "admin@example.com"))
        backups.restore(backups.find(uploaded.name))
        self.assertEqual((self._names(), self._media()), (["Parts"], {"images/a.webp": b"one"}))

    # As after an upgrade: a foreign key the older dump never had points at a table it brings back.
    def test_a_backup_from_before_an_upgrade_restores(self):
        Category.objects.create(name="Parts")
        made = backups.create(actor=self.admin)
        self.addCleanup(_sql, "DROP TABLE IF EXISTS later_model")
        _sql("CREATE TABLE later_model (category_id bigint REFERENCES inventory_category (id))")
        Category.objects.create(name="Later")

        backups.restore(backups.find(made.name))
        self.assertEqual(self._names(), ["Parts"])
        self.assertNotIn("later_model", connection.introspection.table_names())

    # Each newest migration nothing builds on is undone first, so a new one is covered without a new test.
    def test_an_older_backup_is_migrated_once_restored(self):
        self.addCleanup(call_command, "migrate", interactive=False, verbosity=0)
        Category.objects.create(name="Parts")
        executor = MigrationExecutor(connection)
        graph = executor.loader.graph
        older = [parent.key for app in ("accounts", "core", "inventory") for leaf in graph.leaf_nodes(app)
                 for parent in graph.node_map[leaf].parents if parent.key[0] == app
                 and graph.backwards_plan(leaf) == [leaf] and all(op.reversible for op in graph.nodes[leaf].operations)]
        if not older:
            self.skipTest("no newest migration can be undone")
        executor.migrate(older)
        behind = sorted(set(backups.known_migrations()) - set(backups.applied_migrations()))
        made = backups.create()
        call_command("migrate", interactive=False, verbosity=0)
        Category.objects.create(name="Later")

        _taken, migrated = backups.restore(backups.find(made.name))
        self.assertEqual((migrated, self._names()), (behind, ["Parts"]))
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)
        self.assertEqual(User.objects.get().email, "admin@example.com")

    def test_an_upload_must_be_a_whole_backup(self):
        made = backups.create(actor=self.admin)
        data = self._download(made.name)
        not_a_zip = pyrage.encrypt(b"hello", [pyrage.x25519.Identity.from_str(settings.BACKUP_KEY).to_public()])
        flipped = bytearray(data)
        flipped[len(data) // 2] ^= 1
        for name, raw, message in (("notes.txt", data, "only .jtbak files"),
                                   ("copy.jtbak", b"PK\x03\x04 not age", "not a JAI Tool backup"),
                                   ("copy.jtbak", not_a_zip, "not a JAI Tool backup"),
                                   ("copy.jtbak", data[:len(data) // 2], "damaged or incomplete file"),
                                   ("copy.jtbak", bytes(flipped), "damaged or incomplete file")):
            with self.subTest(message=message, size=len(raw)):
                with self.assertRaisesMessage(backups.BackupError, message):
                    backups.store_upload(SimpleUploadedFile(name, raw))
        self.assertEqual([b.name for b in backups.listing()], [made.name])

    def test_an_upload_made_for_another_key_needs_that_key(self):
        other = pyrage.x25519.Identity.generate()
        plain = pyrage.decrypt(self._download(backups.create(actor=self.admin).name),
                               [pyrage.x25519.Identity.from_str(settings.BACKUP_KEY)])
        sealed = pyrage.encrypt(plain, [other.to_public()])
        with self.assertRaisesMessage(backups.KeyNeeded, "needs its old key"):
            backups.store_upload(SimpleUploadedFile("copy.jtbak", sealed))
        uploaded = backups.store_upload(SimpleUploadedFile("copy.jtbak", sealed), key=str(other))
        self.assertFalse(backups.find(uploaded.name).needs_key)

    def test_a_damaged_backup_is_refused_before_anything_changes(self):
        Category.objects.create(name="Parts")
        self._put("images/a.webp", b"one")
        made = backups.create(actor=self.admin)
        Category.objects.create(name="Later")
        store = storages["backups"]

        pool = self._pool()
        with store.open(pool[0], "rb") as fh:
            kept = fh.read()
        store.delete(pool[0])
        with self.assertRaisesMessage(backups.BackupError, "damaged, 1 file missing or changed"):
            backups.restore(backups.find(made.name))
        self.assertEqual(store.save(pool[0], ContentFile(kept)), pool[0])

        raw = bytearray(self._stored()[made.name])
        raw[len(raw) // 2] ^= 1
        store.delete(made.name)
        self.assertEqual(store.save(made.name, ContentFile(bytes(raw))), made.name)
        with self.assertRaisesMessage(backups.BackupError, "damaged or incomplete file"):
            backups.restore(backups.find(made.name))

        self.assertEqual(self._names(), ["Later", "Parts"])
        self.assertEqual([b.name for b in backups.listing()], [made.name])

    def test_a_backup_made_with_an_earlier_key(self):
        old_key = settings.BACKUP_KEY
        Category.objects.create(name="Parts")
        made = backups.create(actor=self.admin)
        with override_settings(BACKUP_KEY=str(pyrage.x25519.Identity.generate())):
            Category.objects.create(name="Later")
            row = backups.find(made.name)
            self.assertEqual(row.state_key, "needs_key")
            with self.assertRaisesMessage(backups.KeyNeeded, "needs its old key"):
                backups.restore(row)
            with self.assertRaisesMessage(backups.KeyNeeded, "wrong key"):
                backups.restore(row, key=str(pyrage.x25519.Identity.generate()))
            self.assertEqual(self._names(), ["Later", "Parts"])

            backups.restore(row, key=old_key)
            self.assertEqual(self._names(), ["Parts"])

            self.assertEqual(backups.reencrypt_next(old_key), (made.name, 0))
            self.assertFalse(backups.find(made.name).needs_key)
            Category.objects.create(name="Later")
            backups.restore(backups.find(made.name))
            self.assertEqual(self._names(), ["Parts"])

    def test_a_backup_from_a_newer_version_is_refused(self):
        made = backups.create(actor=self.admin)
        ahead = dataclasses.replace(made, migrations=(*made.migrations, "inventory.9999_from_the_future"))
        with self.assertRaisesMessage(backups.BackupError, "made by a newer JAI Tool, update first"):
            backups.restore(ahead)
        self.assertEqual(backups.unknown_migrations(["admin.0001_initial"]), [])

    def test_only_a_backup_name_is_looked_up(self):
        backups.create(actor=self.admin)
        for name in ("../../etc/passwd", "jaitool-x.jtbak", "", "jaitool-20260101-000000.jtbak",
                     backups.listing()[0].name + backups.CARD):
            with self.subTest(name=name):
                self.assertIsNone(backups.find(name))

    def test_prune_keeps_the_newest_automatic_and_every_other_kind(self):
        manual = backups.create(actor=self.admin)
        autos = [backups.create(source=backups.AUTOMATIC) for _ in range(3)]
        backups.prune(SimpleNamespace(backup_keep=2))
        self.assertEqual({b.name for b in backups.listing()}, {manual.name, autos[1].name, autos[2].name})

    def test_deleting_a_backup_frees_only_files_no_other_backup_lists(self):
        self._put("images/a.webp", b"one")
        first = backups.create()
        self._put("images/b.webp", b"two")
        second = backups.create()
        self.assertEqual(len(self._pool()), 2)
        backups.delete(backups.find(second.name))
        backups.sweep_pool()
        self.assertEqual(len(self._pool()), 1)
        backups.restore(backups.find(first.name))
        self.assertEqual(self._media(), {"images/a.webp": b"one"})

    def test_the_backup_page(self):
        self.client.force_login(self.admin)
        Category.objects.create(name="Parts")
        self.assertIn("Backup created", _toasts(self.client.post(reverse("backup_create"))))
        name = backups.listing()[0].name
        self.assertContains(self.client.get(reverse("backups")), name)

        resp = self.client.get(reverse("backup_download", args=[name]))
        self.assertTrue(b"".join(resp.streaming_content).startswith(backups.AGE_MAGIC))
        self.assertEqual(self.client.get(reverse("backup_download", args=["jaitool-x.jtbak"])).status_code, 404)

        Category.objects.create(name="Later")
        self.assertIn("Database restored", _toasts(self.client.post(reverse("backup_restore", args=[name]))))
        self.assertEqual(self._names(), ["Parts"])
        self.assertTrue(ActivityLog.objects.filter(message="backup_restored", params__name=name).exists())

        self.assertIn("Backup deleted", _toasts(self.client.post(reverse("backup_delete", args=[name]))))
        self.assertNotIn(name, [b.name for b in backups.listing()])

    def test_the_command_lists_and_restores(self):
        Category.objects.create(name="Parts")
        made = backups.create(actor=self.admin)
        Category.objects.create(name="Later")
        out = io.StringIO()
        call_command("backups", "--list", stdout=out)
        self.assertIn(made.name, out.getvalue())
        call_command("backups", "--restore", made.name, "--noinput", stdout=out)
        self.assertIn("Restored %s." % made.name, out.getvalue())
        self.assertEqual(self._names(), ["Parts"])

    def test_no_backup_before_migrate_when_nothing_is_pending(self):
        out = io.StringIO()
        call_command("backups", "--before-migrate", stdout=out)
        self.assertIn("No backup needed", out.getvalue())
        self.assertEqual(backups.listing(), [])
