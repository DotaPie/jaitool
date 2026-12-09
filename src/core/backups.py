# ---------------------------------------------------------------------------
# Backup and restore of the database and the media store.
# A backup is one .jtbak zip in the backups store: database.dump, files.json and meta.json.
# files.json maps each media path to a sha256, and pool/<key>/ holds each distinct file once for every backup.
# Every zip and pool file in the store is encrypted in age format for BACKUP_KEY, and so is a download.
# A download is assembled whole, with media/... added, and an upload is split back into the pool.
# Beside each zip sits a <name>.json card, a plain copy of meta.json, so listing never opens a zip.
# There is no model: the store's listing is the list, so a restore cannot make later backups vanish.
# ---------------------------------------------------------------------------
import contextlib
import functools
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pyrage
from django.conf import settings
from django.core.cache import cache
from django.core.files import File
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, default_storage, storages
from django.core.management import call_command
from django.db import DatabaseError, connection
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from . import schedule, storage

# ---------------------------------------------------------------------------
# Format
# ---------------------------------------------------------------------------

SUFFIX = ".jtbak"
DUMP_MEMBER = "database.dump"
META_MEMBER = "meta.json"
FILES_MEMBER = "files.json"
MEDIA_PREFIX = "media/"
POOL = "pool"

# Format 3 and older carry their media inline instead of in the pool: _row lists them as broken.
META_FORMAT = 4

CARD = ".json"

# A local store writes here first and renames, so a crash leaves this, never a short file under the real name.
PART = ".part"

_CARD_TTL = 300
_CACHE_PREFIX = "backup-card:"

_HASH_CHUNK = 1024 * 1024

# Guards a URL segment on its way to open and delete. The suffixes stay optional: older names have none.
NAME_RE = re.compile(r"^jaitool-\d{8}-\d{6}(-\d{1,3}){0,2}\.jtbak$")

DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")

PGDMP_MAGIC = b"PGDMP"

AGE_MAGIC = b"age-encryption.org/v1\n"

MANUAL = "manual"
AUTOMATIC = "automatic"
PRE_RESTORE = "pre-restore"
PRE_MIGRATE = "pre-migrate"

LOCK_KEY = 0x50442D42

_META_MAX = 1 << 20

# Security: a zip inflates about 1000 to 1, so an uncapped read lets a small upload exhaust memory.
_MANIFEST_MAX = 64 << 20  # a few hundred thousand media paths


# Its text follows "...failed:" in a toast, so it is a short lowercase reason.
class BackupError(Exception):
    pass


class KeyNeeded(BackupError):
    pass


def _unreadable(exc):
    return BackupError(_("unreadable file (%(err)s)") % {"err": exc})


def _json(obj):
    return json.dumps(obj, indent=4)


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------

def _store():
    return storages["backups"]


# Exactly as the media store spells it, or refused: a normalised spelling would land under another name.
def _clean_rel(rel):
    return (isinstance(rel, str) and rel not in ("", ".") and "\\" not in rel
            and not os.path.isabs(rel) and os.path.normpath(rel) == rel
            and ".." not in rel.split("/"))


def _member_rel(member):
    rel = member[len(MEDIA_PREFIX):]
    return rel if member.startswith(MEDIA_PREFIX) and _clean_rel(rel) else None


# ---------------------------------------------------------------------------
# One backup
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Backup:
    name: str
    size: int
    created_at: datetime
    created_by: str
    source: str
    migrations: tuple
    sha256: str = ""
    db_bytes: int = 0
    media_bytes: int = 0
    media_files: int = 0
    uploaded_at: datetime = None
    uploaded_by: str = ""
    restoring: str = ""
    pending_migrations: int = 0

    # Of the key it is encrypted with; empty when no key could open it.
    fingerprint: str = ""

    # Still listed, or the page could not delete it.
    broken: bool = False

    # Worded when shown, like the activity log: meta.json keeps only the facts.
    @property
    def note(self):
        if self.source == PRE_RESTORE and self.restoring:
            return _("Taken automatically before restoring %(name)s") % {"name": self.restoring}
        if self.source == PRE_MIGRATE and self.pending_migrations:
            return ngettext("Taken automatically before applying %(n)d database migration.",
                            "Taken automatically before applying %(n)d database migrations.",
                            self.pending_migrations) % {"n": self.pending_migrations}
        return ""

    @property
    def source_label(self):
        if self.is_uploaded:
            return _("Uploaded")
        return {
            MANUAL: _("Manual"),
            AUTOMATIC: _("Automatic"),
            PRE_RESTORE: _("Restore point"),
            PRE_MIGRATE: _("Before DB migration"),
        }.get(self.source, _("Unknown"))

    # An unreadable file has lost its description, so its maker is unknown, not the system.
    @property
    def creator(self):
        if self.broken:
            return ""
        return self.created_by or self.uploaded_by or _("System")

    @property
    def is_uploaded(self):
        return self.uploaded_at is not None

    # The only kind prune may delete: anything else was asked for by a user, or is somebody's undo.
    @property
    def is_automatic(self):
        return self.source == AUTOMATIC and not self.is_uploaded and not self.broken

    # Made with an earlier BACKUP_KEY: it restores and downloads only with that key typed in.
    @property
    def needs_key(self):
        return not self.broken and self.fingerprint != key_fingerprint()

    # Made by a later release: restore refuses it until this install is updated.
    @property
    def newer(self):
        return not self.broken and bool(unknown_migrations(self.migrations))

    @property
    def state_key(self):
        if self.broken:
            return "unreadable"
        if self.newer:
            return "newer"
        return "needs_key" if self.needs_key else "applicable"

    @property
    def state_label(self):
        return {
            "unreadable": _("Unreadable"),
            "newer": _("Made by a newer version"),
            "needs_key": _("Requires old decryption key"),
            "applicable": _("OK"),
        }[self.state_key]

    @property
    def total(self):
        return self.db_bytes + self.media_bytes


def _who(actor):
    return str(actor) if actor is not None and getattr(actor, "is_authenticated", False) else ""


def _parse_dt(text):
    try:
        stamp = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return stamp if timezone.is_aware(stamp) else timezone.make_aware(stamp)


def _num(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _row(name, size, modified, meta, fingerprint):
    blank = {
        "name": name, "size": size, "created_by": "", "source": "", "migrations": (),
        "fingerprint": fingerprint,
    }
    if not isinstance(meta, dict) or meta.get("format") != META_FORMAT:
        return Backup(created_at=modified, broken=True, **blank)
    media = meta.get("media") if isinstance(meta.get("media"), dict) else {}
    blank.update(
        created_at=_parse_dt(meta.get("created_at")) or modified,
        created_by=str(meta.get("created_by") or ""),
        source=str(meta.get("source") or ""),
        restoring=str(meta.get("restoring") or ""),
        pending_migrations=_num(meta.get("pending_migrations")),
        migrations=tuple(meta.get("migrations") or ()),
        sha256=str(meta.get("sha256") or ""),
        db_bytes=_num(meta.get("database_bytes")),
        media_bytes=_num(media.get("bytes")),
        media_files=_num(media.get("files")),
    )
    return Backup(uploaded_at=_parse_dt(meta.get("uploaded_at")),
                  uploaded_by=str(meta.get("uploaded_by") or ""), **blank)


def _meta_of(zf):
    with zf.open(META_MEMBER) as mf:
        meta = json.loads(mf.read(_META_MAX).decode("utf-8"))
    if not isinstance(meta, dict):
        raise ValueError
    return meta


def _manifest(zf):
    try:
        with zf.open(FILES_MEMBER) as fh:
            manifest = json.loads(fh.read(_MANIFEST_MAX).decode("utf-8"))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        raise _unreadable(exc)
    if not isinstance(manifest, dict) or not all(
            _clean_rel(rel) and isinstance(digest, str) and DIGEST_RE.match(digest)
            for rel, digest in manifest.items()):
        raise BackupError(_("file list unreadable"))
    return manifest


# Only when its card is gone: a zip the current key cannot open is then listed as unreadable.
def _read_zip(name):
    s = _store()
    size, modified = s.size(name), s.get_modified_time(name)
    try:
        with _plain(name) as fh, zipfile.ZipFile(fh) as zf:
            if DUMP_MEMBER not in zf.namelist():
                raise ValueError
            meta = _meta_of(zf)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, BackupError):
        return size, modified, None, ""
    return size, modified, meta, key_fingerprint()


def _card(name):
    try:
        with _store().open(name + CARD, "rb") as fh:
            card = json.loads(fh.read(_META_MAX).decode("utf-8"))
        modified = _parse_dt(card["modified"])
        if modified is None:
            raise ValueError
        return int(card["size"]), modified, card["meta"], str(card["fingerprint"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _write_card(name, size, modified, meta, fingerprint):
    s = _store()

    # A leftover card of the same name would make save pick another name.
    s.delete(name + CARD)
    s.save(name + CARD, ContentFile(_json(
        {"size": size, "modified": modified.isoformat(), "meta": meta,
         "fingerprint": fingerprint}).encode("utf-8")))


def _get(name, carded):
    key = _CACHE_PREFIX + name
    row = cache.get(key)
    if row is not None:
        return row
    found = _card(name) if carded else None
    if found is None:
        found = _read_zip(name)
        _write_card(name, *found)
    row = _row(name, *found)
    cache.set(key, row, _CARD_TTL)
    return row


def _zip_names():
    try:
        _dirs, files = _store().listdir("")
    except FileNotFoundError:
        files = []
    return files


def listing():
    files = _zip_names()
    have = set(files)
    rows = []
    for name in files:
        if not name.endswith(SUFFIX):
            continue
        try:
            rows.append(_get(name, name + CARD in have))
        except OSError:
            continue          # deleted between the listing and the read
    # Without the suffix, as "." sorts after "-" and would list a -2 copy below its original.
    rows.sort(key=lambda b: (b.created_at, b.name[:-len(SUFFIX)]), reverse=True)
    return rows


# Without the pool, each backup would carry its own media in place of the pool's single copies.
def usage(rows):
    s = _store()
    on_disk = pooled = 0
    for name in storage.walk(s):
        try:
            size = s.size(name)
        except OSError:
            continue      # deleted between the walk and the read
        on_disk += size
        if name.startswith(POOL + "/"):
            pooled += size
    without = on_disk - pooled + sum(b.media_bytes for b in rows)
    free = None
    if isinstance(s, FileSystemStorage):
        try:
            free = shutil.disk_usage(s.location).free
        except OSError:
            pass
    return {"on_disk": on_disk, "saved": max(0, without - on_disk), "free": free}


def find(name):
    if not NAME_RE.match(name or ""):
        return None
    s = _store()
    if not s.exists(name):
        return None
    try:
        return _get(name, s.exists(name + CARD))
    except OSError:
        return None


# Leaves the pool alone: sweep_pool, under the lock, collects what no backup lists any more.
def delete(backup):
    s = _store()
    s.delete(backup.name)
    s.delete(backup.name + CARD)
    cache.delete(_CACHE_PREFIX + backup.name)


def _free_name(when):
    # %f is microseconds, [:-3] keeps milliseconds.
    stamp = timezone.localtime(when).strftime("%Y%m%d-%H%M%S-%f")[:-3]
    s = _store()
    for n in range(1, 1000):
        name = "jaitool-%s%s%s" % (stamp, "" if n == 1 else "-%d" % n, SUFFIX)
        if not s.exists(name):
            return name
    raise BackupError(_("too many backups at once"))


# ---------------------------------------------------------------------------
# Pool
# ---------------------------------------------------------------------------

# A file sealed for one key is no use to a backup made with another, so each key has its own folder.
def _pool_name(digest, fingerprint):
    return posixpath.join(POOL, fingerprint, digest[:2], digest)


def _pool_folders():
    try:
        return _store().listdir(POOL)[0]
    except FileNotFoundError:
        return []


def _hashed(fh):
    digest = hashlib.sha256()
    size = 0
    for block in iter(lambda: fh.read(_HASH_CHUNK), b""):
        digest.update(block)
        size += len(block)
    return digest.hexdigest(), size


# Present means complete: _seal never leaves a short file under a pool name.
def _pool_put(digest, opener):
    name = _pool_name(digest, key_fingerprint())
    if _store().exists(name):
        return
    with opener() as fh:
        _seal(name, fh, digest)


def _missing(manifest, fingerprint, check, key=""):
    s = _store()
    bad = 0
    for digest in set(manifest.values()):
        name = _pool_name(digest, fingerprint)
        if not s.exists(name):
            bad += 1
        elif check:
            try:
                with _plain(name, key) as fh:
                    bad += _hashed(fh)[0] != digest
            except BackupError:
                bad += 1
    return bad


def _damaged(count):
    return BackupError(ngettext("damaged, %(n)s file missing or changed",
                                "damaged, %(n)s files missing or changed", count) % {"n": count})


# Stops at the first backup it cannot read, as its files would look unused. Another key's folder goes once no card names it.
def sweep_pool():
    s = _store()
    current = key_fingerprint()
    wanted = set()
    named = set()
    names = _zip_names()
    have = set(names)
    for name in names:
        if not name.endswith(SUFFIX):
            continue
        try:
            row = _get(name, name + CARD in have)
            if row.fingerprint and row.fingerprint != current:
                named.add(row.fingerprint)
                continue
            with _opened(row) as zf:
                found = _meta_of(zf).get("format")
                if isinstance(found, int) and found < META_FORMAT:
                    continue
                if found != META_FORMAT:
                    return None
                wanted.update(_manifest(zf).values())
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, BackupError):
            return None

    # Every writer holds the lock this runs under, so a part file here is a crashed write.
    for name in names:
        if name.endswith(PART):
            s.delete(name)
    gone = 0
    for folder in _pool_folders():
        if folder in named:
            continue
        keep = wanted if folder == current else set()
        for name in list(storage.walk(s, posixpath.join(POOL, folder))):
            if posixpath.basename(name) not in keep:
                s.delete(name)
                gone += 1
    storage.prune_dirs(s, POOL)
    return gone


# ---------------------------------------------------------------------------
# Postgres
# ---------------------------------------------------------------------------

def _pg_args():
    db = settings.DATABASES["default"]
    args = ["--dbname", db["NAME"]]
    for flag, key in (("--username", "USER"), ("--host", "HOST"), ("--port", "PORT")):
        if db.get(key):
            args += [flag, str(db[key])]
    return args


# The password goes in the environment, never on the command line, where ps would show it.
def _pg_env(extra=None):
    db = settings.DATABASES["default"]
    env = dict(os.environ)
    if db.get("PASSWORD"):
        env["PGPASSWORD"] = str(db["PASSWORD"])
    env.setdefault("PGCONNECT_TIMEOUT", "10")
    if extra:
        env.update(extra)
    return env


def _digest(fh):
    return _hashed(fh)[0]


def _dump_digest(zf):
    try:
        with zf.open(DUMP_MEMBER) as fh:
            return _digest(fh)
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        raise _unreadable(exc)


def verify(zf, backup):
    if _dump_digest(zf) != backup.sha256:
        raise BackupError(
            _("damaged, database checksum mismatch"))


# One line: it ends a toast heading.
def _tail(err, limit=300):
    text = " ".join((err or b"").decode("utf-8", "replace").split())
    return text[-limit:] if len(text) > limit else text


def _run(cmd, env):
    try:
        proc = subprocess.run(cmd, env=env, capture_output=True,
                              timeout=int(settings.BACKUP_TIMEOUT))
    except FileNotFoundError:
        raise BackupError(
            _("%(cmd)s missing, rebuild the image") % {"cmd": cmd[0]})
    except subprocess.TimeoutExpired:
        raise BackupError(
            _("%(cmd)s timed out after %(secs)s seconds") % {"cmd": cmd[0],
                                                             "secs": settings.BACKUP_TIMEOUT})
    if proc.returncode != 0:
        raise BackupError("%s: %s" % (cmd[0], _tail(proc.stderr)))
    return proc


@contextlib.contextmanager
def lock():
    with connection.cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(%s)", [LOCK_KEY])
        got = bool(cur.fetchone()[0])
    try:
        yield got
    finally:
        if got:
            try:
                with connection.cursor() as cur:
                    cur.execute("SELECT pg_advisory_unlock(%s)", [LOCK_KEY])
            except Exception:
                pass  # a restore closes the connection, which has already dropped the lock


# ---------------------------------------------------------------------------
# Migrations
# ---------------------------------------------------------------------------

def applied_migrations():
    from django.db.migrations.recorder import MigrationRecorder

    return sorted("%s.%s" % key for key in MigrationRecorder(connection).applied_migrations())


# Once per process, as the backup list asks for every row: the files change only with the code, which restarts it.
@functools.lru_cache(maxsize=None)
def known_migrations():
    from django.db.migrations.loader import MigrationLoader

    return tuple(sorted("%s.%s" % key for key in
                        MigrationLoader(None, ignore_no_migrations=True).disk_migrations))


# Per app, the applied ones no other applied one of that app builds on: each implies all before it.
def latest_migrations():
    from django.db.migrations.loader import MigrationLoader

    loader = MigrationLoader(connection, ignore_no_migrations=True)
    graph = loader.graph
    applied = set(loader.applied_migrations) & set(graph.nodes)
    return sorted("%s.%s" % key for key in applied
                  if not any(child.key in applied and child.key[0] == key[0]
                             for child in graph.node_map[key].children))


# Per app: django_migrations keeps a dropped app's rows (admin.*), which would read as newer.
def unknown_migrations(names):
    known = set(known_migrations())
    apps = {name.split(".", 1)[0] for name in known}
    return sorted(n for n in names if n not in known and n.split(".", 1)[0] in apps)


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------

def _pool_media():
    manifest = {}
    total = 0
    for name in storage.walk(default_storage):
        try:
            with default_storage.open(name, "rb") as fh:
                digest, size = _hashed(fh)
            _pool_put(digest, lambda: default_storage.open(name, "rb"))
        except FileNotFoundError:
            continue      # deleted between the walk and the copy
        manifest[name] = digest
        total += size
    return dict(sorted(manifest.items())), total


# The card goes in after the zip, so a card always describes a whole zip.
def _put(path, name, meta):
    with open(path, "rb") as fh:
        _seal(name, fh)
    found = (_store().size(name), timezone.now(), meta, key_fingerprint())
    _write_card(name, *found)
    return _row(name, *found)


def _create(source, actor, **facts):
    from django.contrib.sessions.models import Session

    now = timezone.now()
    name = _free_name(now)
    meta = {
        "format": META_FORMAT,
        "created_at": now.isoformat(),
        "created_by": _who(actor),
        "source": source,
        **facts,
        "database": settings.DATABASES["default"]["NAME"],
        "migrations": latest_migrations(),
    }
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / DUMP_MEMBER

        # The session table's key IS the login cookie, so a dump carrying it hands out logins.
        _run(["pg_dump", "--format=custom", "--no-owner", "--no-privileges",
              "--exclude-table=" + Session._meta.db_table, "--file", str(dump), *_pg_args()],
             _pg_env())
        with open(dump, "rb") as fh:
            meta["sha256"] = _digest(fh)
        meta["database_bytes"] = dump.stat().st_size
        manifest, total = _pool_media()
        meta["media"] = {"files": len(manifest), "bytes": total}
        packed = Path(tmp) / name
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_STORED) as zf:
            zf.write(dump, DUMP_MEMBER)
            zf.writestr(FILES_MEMBER, _json(manifest))
            zf.writestr(META_MEMBER, _json(meta))
        return _put(packed, name, meta), manifest


# Call under lock(): the pool it writes to is swept under it.
def create(source=MANUAL, actor=None, **facts):
    return _create(source, actor, **facts)[0]


# Runs before migrate, so nothing here may touch a model: the schema is still the previous version's.
def before_migrate():
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connection)
    pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
    if not pending or not executor.loader.applied_migrations:
        return None
    with lock() as got:
        if not got:
            raise BackupError(_("another backup is running"))
        made = create(source=PRE_MIGRATE, pending_migrations=len(pending))
        for old in listing():
            if (old.source == PRE_MIGRATE and old.name != made.name
                    and not old.is_uploaded and not old.broken):
                delete(old)
        sweep_pool()
    return made


def prune(cfg):
    keep = max(1, int(cfg.backup_keep or 1))
    autos = [b for b in listing() if b.is_automatic]
    gone = []
    for old in autos[keep:]:
        try:
            delete(old)
        except OSError:
            continue
        gone.append(old.name)
    sweep_pool()
    return gone


# ---------------------------------------------------------------------------
# Schedule
# ---------------------------------------------------------------------------

# Read from the files, never a column, so a restore cannot rewind the schedule.
def last_automatic_at():
    for row in listing():
        if row.source == AUTOMATIC and not row.broken:
            return row.created_at
    return None


# Switched on: at once if nothing is stored, else the first slot from backup_auto_since; then the schedule.
def next_due_at(cfg, last=None):
    if not cfg.backup_auto_enabled:
        return None
    since = cfg.backup_auto_since
    if since is not None and (last is None or since > last):
        return since if not listing() else schedule.first_from(cfg, "backup", since)
    return schedule.due_at(cfg, "backup", schedule.local_date(cfg, last) if last else None)


def run_due():
    from .models import SystemSettings

    cfg = SystemSettings.load()
    due = next_due_at(cfg, last_automatic_at())
    if due is None or timezone.now() < due:
        return None
    with lock() as got:
        if not got:
            return None

        # Again inside the lock, so two schedulers racing make one backup.
        cfg = SystemSettings.load()
        due = next_due_at(cfg, last_automatic_at())
        if due is None or timezone.now() < due:
            return None
        made = create(source=AUTOMATIC)
        prune(cfg)
    return made


# ---------------------------------------------------------------------------
# Encryption
# ---------------------------------------------------------------------------

def _identity():
    return pyrage.x25519.Identity.from_str(settings.BACKUP_KEY)


# Of the public half, never the key itself: it is written on every card in plain.
@functools.lru_cache(maxsize=None)
def _fingerprint_of(key):
    public = str(pyrage.x25519.Identity.from_str(key).to_public())
    return hashlib.sha256(public.encode("ascii")).hexdigest()[:16]


def key_fingerprint():
    return _fingerprint_of(settings.BACKUP_KEY)


# A file pyrage reads from, fed by a generator. pyrage wraps what a read raises, so the original is kept.
class _Feed:
    def __init__(self, chunks):
        self._chunks = chunks
        self._chunk = b""
        self._at = 0
        self.error = None

    def read(self, size=-1):
        want = size if size >= 0 else sys.maxsize
        parts = []
        while want > 0:
            if self._at >= len(self._chunk):
                try:
                    self._chunk, self._at = next(self._chunks), 0
                except StopIteration:
                    break
                except Exception as exc:
                    self.error = exc
                    raise
            part = self._chunk[self._at:self._at + want]
            self._at += len(part)
            want -= len(part)
            parts.append(part)
        return b"".join(parts)


def _typed_identity(key):
    try:
        return pyrage.x25519.Identity.from_str(key.strip())
    except pyrage.IdentityError:
        raise BackupError(_("not a backup key"))


# The typed key is used for this one call, never kept.
def _identities(key=""):
    return [_identity()] + ([_typed_identity(key)] if key.strip() else [])


def _decrypt(src, out, key=""):
    try:
        pyrage.decrypt_io(src, out, _identities(key))
    except pyrage.DecryptError as exc:
        # pyrage 1.4's wording for "none of these keys", as against a damaged header.
        if "No matching keys" in str(exc):
            raise KeyNeeded(_("wrong key") if key.strip() else _("needs its old key"))
        raise BackupError(_("damaged or incomplete file"))
    except OSError as exc:
        # No errno: pyrage's own failed check, not the disk.
        if exc.errno:
            raise
        raise BackupError(_("damaged or incomplete file"))


# The store's file is closed before the yield, so a caller may seal the same name over it: a NAS mount refuses otherwise.
@contextlib.contextmanager
def _plain(name, key=""):
    with tempfile.TemporaryFile() as out:
        with _store().open(name, "rb") as fh:
            _decrypt(fh, out, key)
        out.seek(0)
        yield out


# Whole or not at all: a local store renames a finished file into place, a bucket shows an upload once it completes.
@contextlib.contextmanager
def _staged(name):
    s = _store()
    if not isinstance(s, FileSystemStorage):
        with tempfile.TemporaryFile() as out:
            yield out
            out.seek(0)
            saved = s.save(name, File(out, name=name))
        if saved != name:
            s.delete(saved)
            raise BackupError(_("a file could not be copied"))
        return
    path = s.path(name)
    part = path + PART
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(part, "wb") as out:
            yield out
        os.replace(part, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(part)
        raise


# Replaces whatever the name held. With a digest, refuses a source that changed since it was hashed.
def _seal(name, src, digest=None):
    check = hashlib.sha256()

    def blocks():
        for block in iter(lambda: src.read(_HASH_CHUNK), b""):
            check.update(block)
            yield block

    feed = _Feed(blocks())
    with _staged(name) as out:
        try:
            pyrage.encrypt_io(feed, out, [_identity().to_public()])
        except pyrage.EncryptError as exc:
            raise feed.error or BackupError(_("encryption failed (%(err)s)") % {"err": exc})
        if digest and check.hexdigest() != digest:
            raise BackupError(_("a file changed while copying"))


def _decrypted(path, tmp, key):
    with open(path, "rb") as fh:
        if fh.read(len(AGE_MAGIC)) != AGE_MAGIC:
            raise BackupError(_("not a JAI Tool backup"))
    plain = Path(tmp) / "decrypted"
    with open(path, "rb") as src, open(plain, "wb") as out:
        _decrypt(src, out, key)
    return plain


# ---------------------------------------------------------------------------
# Re-encrypt
# ---------------------------------------------------------------------------

# None for a text that is no key at all.
def _typed_fingerprint(key):
    try:
        _typed_identity(key)
    except BackupError:
        return None
    return _fingerprint_of(key.strip())


# By the fingerprint on its card, so checking a typed key decrypts nothing.
def key_opens(backup, key):
    return _typed_fingerprint(key) == backup.fingerprint


def reencrypt_count(key):
    waiting = [row for row in listing() if row.needs_key]
    fingerprint = _typed_fingerprint(key)
    return [row for row in waiting if row.fingerprint == fingerprint], len(waiting)


# One backup per call, under lock(). Pool, then zip, then card: a crash between them leaves it opening with that key.
def reencrypt_next(key):
    opens, _waiting = reencrypt_count(key)
    if not opens:
        return None, 0
    row = opens[0]
    s = _store()
    current = key_fingerprint()
    try:
        with _plain(row.name, key) as fh:
            with zipfile.ZipFile(fh) as zf:
                verify(zf, row)
                manifest = _manifest(zf)
            for digest in set(manifest.values()):
                target = _pool_name(digest, current)
                if not s.exists(target):
                    with _plain(_pool_name(digest, row.fingerprint), key) as src:
                        _seal(target, src, digest)
            fh.seek(0)
            _seal(row.name, fh)
    except (OSError, zipfile.BadZipFile, BackupError) as exc:
        raise BackupError("%s: %s" % (row.name, exc))
    _size, modified, meta, _old = _card(row.name) or _read_zip(row.name)
    _write_card(row.name, s.size(row.name), modified, meta, current)
    cache.delete(_CACHE_PREFIX + row.name)
    left = len(opens) - 1
    if not left:
        sweep_pool()
    return row.name, left


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

# A write-only file for zipfile, emptied as the response streams it.
class _Sink:
    def __init__(self):
        self._parts = []

    def write(self, data):
        self._parts.append(bytes(data))
        return len(data)

    def flush(self):
        pass

    def take(self):
        data = b"".join(self._parts)
        self._parts.clear()
        return data


# A mismatch raises mid-stream, so a damaged copy never arrives as a whole zip.
def _copy_out(src, out, member, sink, digest=None):
    check = hashlib.sha256()
    with out.open(member, "w", force_zip64=True) as dst:
        for block in iter(lambda: src.read(_HASH_CHUNK), b""):
            dst.write(block)
            check.update(block)
            data = sink.take()
            if data:
                yield data
    if digest and check.hexdigest() != digest:
        raise BackupError(_("%(name)s checksum mismatch") % {"name": member})


def _stream(zf, backup, manifest, key):
    sink = _Sink()
    with zipfile.ZipFile(sink, "w", zipfile.ZIP_STORED) as out:
        with zf.open(DUMP_MEMBER) as src:
            yield from _copy_out(src, out, DUMP_MEMBER, sink, backup.sha256)
        for member in (FILES_MEMBER, META_MEMBER):
            with zf.open(member) as src:
                yield from _copy_out(src, out, member, sink)
        for rel, digest in manifest.items():
            with _plain(_pool_name(digest, backup.fingerprint), key) as src:
                yield from _copy_out(src, out, MEDIA_PREFIX + rel, sink, digest)
    data = sink.take()
    if data:
        yield data


def _sent(fh):
    with fh:
        yield from iter(lambda: fh.read(_HASH_CHUNK), b"")


# Encrypted whole, for the current BACKUP_KEY, before the first byte: a missing or damaged file refuses it, never cuts it short.
def download(backup, key=""):
    if backup.broken:
        raise BackupError(_("unreadable file"))
    if backup.needs_key and not key.strip():
        raise KeyNeeded(_("needs its old key"))
    with _opened(backup, key) as zf:
        manifest = _manifest(zf)
        bad = _missing(manifest, backup.fingerprint, check=False)
        if bad:
            raise _damaged(bad)
        chunks = _stream(zf, backup, manifest, key)
        feed = _Feed(chunks)
        out = tempfile.TemporaryFile()
        try:
            pyrage.encrypt_io(feed, out, [_identity().to_public()])
        except pyrage.EncryptError as exc:
            out.close()
            raise feed.error or BackupError(_("encryption failed (%(err)s)") % {"err": exc})
        finally:
            chunks.close()
    out.seek(0)
    return _sent(out)


# ---------------------------------------------------------------------------
# Restore
# ---------------------------------------------------------------------------

@contextlib.contextmanager
def _opened(backup, key=""):
    with contextlib.ExitStack() as stack:
        try:
            fh = stack.enter_context(_plain(backup.name, key))
            zf = stack.enter_context(zipfile.ZipFile(fh))
        except (OSError, zipfile.BadZipFile) as exc:
            raise _unreadable(exc)
        yield zf


def _extract(zf, member, target):
    try:
        with zf.open(member) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out, _HASH_CHUNK)
    except (OSError, zipfile.BadZipFile) as exc:
        raise _unreadable(exc)


# A file is kept only where the snapshot saw the same bytes; the rest goes first, as save never overwrites.
def _replace_media(manifest, current, fingerprint, key):
    try:
        kept = set()
        for name in list(storage.walk(default_storage)):
            if name in manifest and current.get(name) == manifest[name]:
                kept.add(name)
            else:
                default_storage.delete(name)
        for rel, digest in manifest.items():
            if rel in kept:
                continue
            with _plain(_pool_name(digest, fingerprint), key) as src:
                saved = default_storage.save(rel, File(src, name=rel))
            if saved != rel:
                default_storage.delete(saved)
                raise OSError(rel)
    except (OSError, zipfile.BadZipFile, BackupError) as exc:
        raise BackupError(_("database restored, files not (%(err)s)") % {"err": exc})
    storage.prune_dirs(default_storage)


def _dumped_tables(dump):
    toc = _run(["pg_restore", "--list", str(dump)], _pg_env()).stdout
    return set(re.findall(r"^\d+; \d+ \d+ TABLE (?!DATA )\S+ (\S+)", toc.decode("utf-8", "replace"), re.M))


# A table outside the dump outlives --clean and breaks the next migrate; JAI Tool owns its database, so it goes.
def _drop_leftovers(dumped):
    from django.contrib.sessions.models import Session

    with connection.cursor() as cur:
        gone = [t for t in connection.introspection.table_names(cur)
                if t not in dumped and t != Session._meta.db_table]
        if gone:
            cur.execute("DROP TABLE %s" % ", ".join(connection.ops.quote_name(t) for t in gone))


# Best effort: a role without pg_signal_backend cannot, which is no reason to fail the restore.
def _drop_other_connections():
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = current_database() AND pid <> pg_backend_pid()")
    except Exception:
        pass


# --clean drops only the foreign keys the dump names, and a newer one keeps alive the primary key it points at.
DROP_FOREIGN_KEYS = """
DO $$
DECLARE fk record;
BEGIN
    FOR fk IN SELECT conrelid::regclass AS tbl, conname FROM pg_constraint
              WHERE contype = 'f' AND connamespace = current_schema()::regnamespace LOOP
        EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', fk.tbl, fk.conname);
    END LOOP;
END $$
"""


# The key is only for a backup made with an earlier BACKUP_KEY, and is used for this restore only, never kept.
def restore(backup, actor=None, key=""):
    if backup.broken:
        raise BackupError(_("unreadable file"))
    ahead = unknown_migrations(backup.migrations)
    if ahead:
        raise BackupError(_("made by a newer JAI Tool, update first"))
    if backup.needs_key and not key.strip():
        raise KeyNeeded(_("needs its old key"))

    with _opened(backup, key) as zf:
        verify(zf, backup)
        manifest = _manifest(zf)
        bad = _missing(manifest, backup.fingerprint, check=True, key=key)
        if bad:
            raise _damaged(bad)
        taken, current = _create(PRE_RESTORE, actor, restoring=backup.name)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                dump = Path(tmp) / DUMP_MEMBER
                _extract(zf, DUMP_MEMBER, dump)
                dumped = _dumped_tables(dump)
                script = Path(tmp) / "restore.sql"
                _run(["pg_restore", "--clean", "--if-exists", "--no-owner", "--no-privileges",
                      "--file", str(script), str(dump)], _pg_env())

                # One transaction with DROP_FOREIGN_KEYS, so a restore that fails leaves them in place.
                _run(["psql", "--no-psqlrc", "--quiet", "--set", "ON_ERROR_STOP=1", "--single-transaction",
                      *_pg_args(), "--command", DROP_FOREIGN_KEYS, "--file", str(script)],
                     _pg_env({"PGOPTIONS": "-c lock_timeout=15s -c statement_timeout=0 "
                                           "-c client_min_messages=warning"}))
            _replace_media(manifest, current, backup.fingerprint, key)
        except BackupError as exc:
            raise BackupError(_("%(why)s, previous state saved as %(name)s")
                              % {"why": exc, "name": taken.name})

    connection.close()          # our own connection is now looking at replaced tables
    _drop_other_connections()
    try:
        _drop_leftovers(dumped)
    except DatabaseError as exc:
        raise BackupError(_("database restored, leftover tables remain (%(err)s)") % {"err": exc})
    behind = sorted(set(known_migrations()) - set(applied_migrations()))
    if behind:
        call_command("migrate", interactive=False, verbosity=0)
    return taken, behind


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------

def _validated(path):
    if not zipfile.is_zipfile(path):
        raise BackupError(_("not a JAI Tool backup"))
    fixed = (DUMP_MEMBER, META_MEMBER, FILES_MEMBER)
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        if not all(member in names for member in fixed):
            raise BackupError(_("not a JAI Tool backup"))
        media = [_member_rel(member) for member in names if member not in fixed]
        if None in media:
            raise BackupError(_("holds a foreign file"))
        try:
            meta = _meta_of(zf)
        except (ValueError, OSError):
            raise BackupError(_("description unreadable"))
        if meta.get("format") != META_FORMAT:
            raise BackupError(_("incompatible JAI Tool version"))
        manifest = _manifest(zf)
        if set(media) != set(manifest) or len(media) != len(manifest):
            raise BackupError(_("files do not match the file list"))
        with zf.open(DUMP_MEMBER) as fh:
            if fh.read(len(PGDMP_MAGIC)) != PGDMP_MAGIC:
                raise BackupError(_("no database dump inside"))
    if not isinstance(meta.get("migrations"), list):
        raise BackupError(_("schema unknown"))
    if not isinstance(meta.get("media"), dict):
        raise BackupError(_("file list missing"))

    # Last: it reads the whole dump.
    if not meta.get("sha256"):
        raise BackupError(_("no checksum"))
    with zipfile.ZipFile(path) as zf:
        if _dump_digest(zf) != meta["sha256"]:
            raise BackupError(_("damaged, database checksum mismatch"))
    return meta, manifest


def _pool_upload(zf, manifest):
    for rel, digest in manifest.items():
        member = MEDIA_PREFIX + rel
        try:
            with zf.open(member) as fh:
                found = _hashed(fh)[0]
        except (OSError, zipfile.BadZipFile) as exc:
            raise _unreadable(exc)
        if found != digest:
            raise BackupError(_("damaged, %(name)s checksum mismatch") % {"name": rel})
        _pool_put(digest, lambda: zf.open(member))


# Call under lock(): the pool it writes to is swept under it. The key is used for this upload only, never kept.
def store_upload(upload, actor=None, key=""):
    name = getattr(upload, "name", "") or ""
    if not name.lower().endswith(SUFFIX):
        raise BackupError(_("only %(suffix)s files") % {"suffix": SUFFIX})

    with tempfile.TemporaryDirectory() as tmp:
        incoming = Path(tmp) / "incoming"
        with open(incoming, "wb") as out:
            for chunk in upload.chunks():
                out.write(chunk)
        incoming = _decrypted(incoming, tmp, key)
        meta, manifest = _validated(incoming)
        meta["uploaded_at"] = timezone.now().isoformat()
        meta["uploaded_by"] = _who(actor)
        stored = _free_name(_parse_dt(meta.get("created_at")) or timezone.now())
        packed = Path(tmp) / stored
        with zipfile.ZipFile(incoming) as src:
            _pool_upload(src, manifest)
            with zipfile.ZipFile(packed, "w", zipfile.ZIP_STORED) as dst:
                for member in (DUMP_MEMBER, FILES_MEMBER):

                    # force_zip64: the size is not known in advance, and the dump can be over 2 GB.
                    with src.open(member) as fh, dst.open(member, "w", force_zip64=True) as out:
                        shutil.copyfileobj(fh, out, _HASH_CHUNK)
                dst.writestr(META_MEMBER, _json(meta))
        return _put(packed, stored, meta)
