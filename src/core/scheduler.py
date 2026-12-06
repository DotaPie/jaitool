# ---------------------------------------------------------------------------
# The scheduler: a thread in every web process running the automatic backup, cleanup and digest.
# Started from config.wsgi, so migrate, shell and tests never run one.
# Every process runs one, and LOCK_KEY lets one tick through at a time across all of them.
# Each job decides for itself whether anything is owed; the tick only sets how soon it lands.
# ---------------------------------------------------------------------------
import logging
import threading
import time

from django.db import connection
from django.db.utils import OperationalError, ProgrammingError
from django.utils import timezone

from . import backups, cleanup

logger = logging.getLogger(__name__)

TICK = 60  # seconds

# Never unlocked by hand: closing the connection at the end of the tick releases it.
LOCK_KEY = 0x50442D54

_started = False
_start_lock = threading.Lock()


def start():
    global _started
    with _start_lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_loop, name="scheduler", daemon=True).start()


def _loop():
    while True:
        tick()
        time.sleep(TICK)


def tick():
    from .models import SystemSettings

    try:
        # Every process stamps, the lock holder included, so "stopped" means no thread is alive anywhere.
        SystemSettings.objects.filter(pk=1).update(scheduler_last_tick=timezone.now())
        with connection.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(%s)", [LOCK_KEY])
            got = bool(cur.fetchone()[0])
        # Imported here: the digest is built from inventory's views, and setup from its models, which import core.
        from inventory import digest

        from . import setup

        # Nothing runs before the wizard is finished: a backup would hold only an empty database.
        if got and not setup.needed():
            for job in (backups.run_due, cleanup.run_due, digest.run_due):
                try:
                    job()
                except Exception:
                    logger.exception("scheduled %s failed", job.__module__)
    except (OperationalError, ProgrammingError) as exc:
        # Down or not migrated yet: one line a minute, not a traceback.
        logger.warning("scheduler tick skipped: %s", " ".join(str(exc).split()))
    except Exception:
        logger.exception("scheduler tick failed")
    finally:
        # A thread outside a request gets none of Django's connection housekeeping.
        connection.close()
