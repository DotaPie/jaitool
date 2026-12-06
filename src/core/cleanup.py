# ---------------------------------------------------------------------------
# Permanent removal of soft-deleted rows past the configured age, and of files nothing names any more.
# A file lives while a row names it, soft-deleted rows included, and a historical row never counts.
# An item adopts its blueprint's picture by name, so one file is routinely shared by many rows.
# Attachments and gallery images hang off an entity without a foreign key, so purge_owned removes them.
# ---------------------------------------------------------------------------
from datetime import timedelta

from django.apps import apps
from django.core.files.storage import default_storage
from django.db import models, transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.utils import timezone

from . import backups, images, schedule, storage

# A picture is written a moment before the row naming it is saved, so a younger file is left alone.
FILE_GRACE = timedelta(hours=1)

# Leaf first, so a parent's PROTECT is not tripped by a child going in the same sweep.
PURGE_ORDER = (
    "core.Attachment",
    "core.GalleryImage",
    "inventory.ItemPlacement",
    "inventory.InvoiceLine",
    "inventory.Maintenance",
    "inventory.BlueprintMaterial",
    "inventory.PriceTier",
    "inventory.BlueprintSupplier",
    "inventory.Item",
    "inventory.Assembly",
    "inventory.Invoice",
    "inventory.ItemBlueprint",
    "inventory.AssemblyBlueprint",
    "inventory.Category",
    "inventory.Partner",
    "inventory.Location",
    "inventory.Customer",
)


def cutoff(cfg):
    if not cfg.purge_deleted:
        return None
    n = max(1, int(cfg.cleanup_after_n or 1))
    now = timezone.now()
    if cfg.cleanup_after_unit == schedule.WEEKS:
        return now - timedelta(weeks=n)
    if cfg.cleanup_after_unit == schedule.MONTHS:
        return schedule.add_months(timezone.localtime(now), -n)
    return now - timedelta(days=n)


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

# Live tables only: a historical model has no FileField, so this test skips it, on purpose.
def _file_models():
    return [(model, names) for model in apps.get_models()
            if (names := [f.name for f in model._meta.get_fields()
                          if isinstance(f, models.FileField)])]


def _referenced(names):
    remaining = set(names)
    found = set()
    for model, fields in _file_models():
        if not remaining:
            break
        manager = getattr(model, "all_objects", None) or model._default_manager
        cond = Q()
        for f in fields:
            cond |= Q(**{"%s__in" % f: list(remaining)})
        for row in manager.filter(cond).values(*fields):
            hit = {v for v in row.values() if v in remaining}
            found |= hit
            remaining -= hit
    return found


# Only ever the media store: the backups store can share its bucket, and no row names a backup.
def sweep_files():
    # Listed before the rows are asked, so a row saved in between still keeps its file.
    names = list(storage.walk(default_storage))
    keep = set()
    for start in range(0, len(names), 1000):     # one IN per 1000 names
        keep |= _referenced(names[start:start + 1000])

    # A -sm thumbnail is named by convention, never by a row, so it is kept with its picture.
    keep |= {t for t in (images.thumb_name(n) for n in keep) if t}
    before = timezone.now() - FILE_GRACE
    gone = 0
    for name in sorted(set(names) - keep):
        try:
            if default_storage.get_modified_time(name) >= before:
                continue
            default_storage.delete(name)
        except OSError:
            continue
        gone += 1
    if gone:
        storage.prune_dirs(default_storage)
    return gone


# ---------------------------------------------------------------------------
# Rows
# ---------------------------------------------------------------------------

# Its history goes too, or an audit trail outlives the row it describes.
def _drop(obj):
    pk, model = obj.pk, type(obj)
    obj.hard_delete()
    history = getattr(model, "history", None)
    if history is not None:
        history.filter(id=pk).delete()


def purge_owned(obj):
    from .models import Attachment, GalleryImage

    for owned in (Attachment, GalleryImage):
        for row in owned.all_objects.filter(entity_type=obj._meta.model_name, entity_id=obj.pk):
            _drop(row)


# At once and for good, files too: Restore deleted never lists a gallery image or an attachment.
def remove_upload(row):
    names = [f.name for f in (getattr(row, "file", None), getattr(row, "thumb", None)) if f]
    _drop(row)
    for name in names:
        try:
            default_storage.delete(name)
        except OSError:
            pass      # the next sweep collects it


def _purge(obj):
    purge_owned(obj)
    _drop(obj)


# Files go after the rows, so whatever this purge orphaned is collected in the same sweep.
# The switch governs deleted rows only: unused files are swept on the schedule either way.
def sweep(cfg=None):
    from .models import SystemSettings

    cfg = cfg or SystemSettings.load()
    before = cutoff(cfg)
    purged, skipped = 0, 0
    if before is not None:
        for label in PURGE_ORDER:
            model = apps.get_model(label)
            for obj in model.all_objects.filter(deleted_at__lt=before):
                # One transaction per row: a live row still pointing at this one skips it until next time.
                try:
                    with transaction.atomic():
                        _purge(obj)
                except ProtectedError:
                    skipped += 1
                    continue
                purged += 1
    return purged, sweep_files(), skipped


# ---------------------------------------------------------------------------
# Schedule
# ---------------------------------------------------------------------------

def run_due():
    from .models import SystemSettings

    cfg = SystemSettings.load()
    if not schedule.is_due(cfg, "cleanup", cfg.cleanup_last_run):
        return None

    # The backup lock, so no file is deleted under a backup or a restore. Re-checked inside it.
    with backups.lock() as got:
        if not got:
            return None
        cfg = SystemSettings.load()
        if not schedule.is_due(cfg, "cleanup", cfg.cleanup_last_run):
            return None
        result = sweep(cfg)

        # An UPDATE, not save(), so a machine stamp writes no history row.
        SystemSettings.objects.filter(pk=1).update(cleanup_last_run=schedule.today(cfg))
    return result
