# ---------------------------------------------------------------------------
# The system's date format: how a date is shown and typed, and the one spelling a CSV date may take.
# The stored value is the whole definition: DD.MM.YYYY splits on its separator, as app.js datePick does.
# What posts is always ISO, so a remembered filter or a bookmarked URL survives a change of format.
# A timestamp is the date in this format, then the time in the system's time format.
# ---------------------------------------------------------------------------
import datetime
import re

from django.utils.translation import gettext as _

from .models import SystemSettings

# Fixed English, never strftime's %b: that follows the process locale, so a CSV would read on one server only.
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

_PART = {"YYYY": r"\d{4}", "MM": r"\d{1,2}", "DD": r"\d{1,2}", "MMM": r"[A-Za-z]{3}"}


def current():
    return SystemSettings.load().date_format


def _parts(fmt):
    sep = next(c for c in fmt if not c.isalpha())
    return fmt.split(sep), sep


def show(value):
    if not value:
        return ""
    order, sep = _parts(current())
    n = {"YYYY": "%04d" % value.year, "MM": "%02d" % value.month, "DD": "%02d" % value.day,
         "MMM": MONTHS[value.month - 1]}
    return sep.join(n[p] for p in order)


# "12" or "24", for app.js timePick: a picked time is minutes only, so the seconds formats count as their clock.
def clock():
    tf = SystemSettings.TimeFormat
    return "12" if SystemSettings.load().time_format in (tf.H12, tf.H12S) else "24"


def show_time(value):
    fmt, tf = SystemSettings.load().time_format, SystemSettings.TimeFormat
    seconds = ":%02d" % value.second if fmt in (tf.H24S, tf.H12S) else ""
    if fmt in (tf.H12, tf.H12S):
        return "%d:%02d%s %s" % (value.hour % 12 or 12, value.minute, seconds,
                                 _("AM") if value.hour < 12 else _("PM"))
    return "%02d:%02d%s" % (value.hour, value.minute, seconds)


# Unpadded parts and spaces read too (a Slovak Excel saves "6. 10. 2026"), but no other format.
def parse(text):
    fmt = current()
    order, sep = _parts(fmt)
    bits = [b.strip() for b in (text.split(sep) if sep.strip() else text.split())]
    if len(bits) == 3 and all(re.fullmatch(_PART[p], b, re.ASCII) for p, b in zip(order, bits)):
        n = dict(zip(order, bits))
        try:
            month = MONTHS.index(n["MMM"].capitalize()) + 1 if "MMM" in n else int(n["MM"])
            return datetime.date(int(n["YYYY"]), month, int(n["DD"]))
        except ValueError:
            pass
    raise ValueError(_("Enter a date as %(format)s.") % {"format": fmt})
