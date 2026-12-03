# ---------------------------------------------------------------------------
# The run schedule shared by the automatic backup, the automatic cleanup and the summary email.
# Each reads its own prefix's repeat, weekdays, every_n, every_unit and time.
# On the picked weekdays, or every N days, weeks or months after the last run.
# A run lands at the time of day, at most once a date, in the System settings zone.
# ---------------------------------------------------------------------------
import calendar
from datetime import datetime, timedelta

from django.utils import timezone

ON = "on"
EVERY = "every"
WEEKS = "weeks"
MONTHS = "months"


def add_months(dt, n):
    total = dt.month - 1 + n
    year, month = dt.year + total // 12, total % 12 + 1
    return dt.replace(year=year, month=month,
                      day=min(dt.day, calendar.monthrange(year, month)[1]))


def _get(cfg, prefix, name):
    return getattr(cfg, "%s_%s" % (prefix, name))


def _zone(cfg):
    from .models import as_zone

    return as_zone(cfg.time_zone)


# No day picked would never run, so it falls back to Monday.
def _first_date(cfg, prefix, day):
    if _get(cfg, prefix, "repeat") == ON:
        days = {int(d) for d in _get(cfg, prefix, "weekdays") or []} or {0}
        while day.weekday() not in days:
            day += timedelta(days=1)
    return day


def _next_date(cfg, prefix, last):
    if _get(cfg, prefix, "repeat") == EVERY:
        n = max(1, int(_get(cfg, prefix, "every_n") or 1))
        unit = _get(cfg, prefix, "every_unit")
        if unit == MONTHS:
            return add_months(last, n)
        return last + (timedelta(weeks=n) if unit == WEEKS else timedelta(days=n))
    return _first_date(cfg, prefix, last + timedelta(days=1))


def _at(cfg, prefix, day):
    return datetime.combine(day, _get(cfg, prefix, "time"), tzinfo=_zone(cfg))


def local_date(cfg, moment):
    return moment.astimezone(_zone(cfg)).date()


def today(cfg):
    return local_date(cfg, timezone.now())


# Never run: today's slot when today may run, even once its time has passed.
def due_at(cfg, prefix, last):
    if last is None:
        return _at(cfg, prefix, _first_date(cfg, prefix, today(cfg)))
    return _at(cfg, prefix, _next_date(cfg, prefix, last))


def first_from(cfg, prefix, moment):
    day = _first_date(cfg, prefix, local_date(cfg, moment))
    if _at(cfg, prefix, day) < moment:
        day = _first_date(cfg, prefix, day + timedelta(days=1))
    return _at(cfg, prefix, day)


def is_due(cfg, prefix, last):
    return timezone.now() >= due_at(cfg, prefix, last)
