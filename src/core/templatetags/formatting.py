# ---------------------------------------------------------------------------
# Template filters and tags for numbers, money and dates, in the system's own formats.
# Every setting is read through SystemSettings.load, once per request, never once per value.
# ---------------------------------------------------------------------------
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django import template
from django.utils import timezone

from core import dates
from core.models import SystemSettings, as_zone, price_decimals, round_price

register = template.Library()


def _sep():
    sep = SystemSettings.load().decimal_separator
    return sep if sep in (",", ".") else ","


@register.simple_tag(name="currency")
def currency():
    return SystemSettings.load().currency_symbol or "€"


def _to_decimal(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


# For a form control's value: an input type=number rejects the "200,000" qty gives with a comma.
@register.filter
def plain_qty(value):
    if value is None or value == "":
        return ""
    d = _to_decimal(value)
    if d is None:
        return value
    if d == d.to_integral_value():
        return str(d.quantize(Decimal(1)))       # never "2E+2"
    return format(d.normalize(), "f")


@register.filter
def qty(value):
    s = plain_qty(value)
    return s.replace(".", _sep()) if isinstance(s, str) else s


def _time_zone():
    return SystemSettings.load().time_zone


@register.filter
def stamp(value):
    if not value:
        return ""
    if timezone.is_naive(value):
        value = timezone.make_aware(value)
    value = value.astimezone(as_zone(_time_zone()))
    return "%s %s" % (dates.show(value), dates.show_time(value))


# A timestamp moves into the system zone first, or a row added near midnight shows the wrong day.
@register.filter
def day(value):
    if not value:
        return ""
    if isinstance(value, datetime):
        if timezone.is_naive(value):
            value = timezone.make_aware(value)
        value = value.astimezone(as_zone(_time_zone())).date()
    return dates.show(value)


@register.simple_tag
def date_format():
    return dates.current()


@register.simple_tag
def clock():
    return dates.clock()


# A template cannot read obj._meta.
@register.filter
def model_name(obj):
    return obj._meta.model_name if obj is not None else ""


MAX_PAGE_LINKS = 5


# Not Django's get_elided_page_range: its knobs cannot express "never more than five".
@register.filter
def elided_range(page_obj):
    paginator = page_obj.paginator
    total, current = paginator.num_pages, page_obj.number
    if total <= MAX_PAGE_LINKS:
        return list(paginator.page_range)
    start = max(1, min(current - MAX_PAGE_LINKS // 2, total - MAX_PAGE_LINKS + 1))
    pages = list(range(start, start + MAX_PAGE_LINKS))
    pages[0] = 1
    pages[-1] = total
    out = []
    previous = None
    for pn in pages:
        if previous is not None and pn != previous + 1:
            out.append(paginator.ELLIPSIS)
        out.append(pn)
        previous = pn
    return out


# For a form control's value: always a dot.
@register.filter
def plain_money(value):
    if value is None or value == "":
        return ""
    d = _to_decimal(value)
    if d is None:
        return value
    return format(round_price(d), "f")


@register.filter
def money(value):
    s = plain_money(value)
    return s.replace(".", _sep()) if isinstance(s, str) else s


@register.simple_tag
def money_step():
    return format(Decimal(1).scaleb(-price_decimals()), "f")


@register.filter
def price(value):
    s = money(value)
    return f"{s} {currency()}" if s != "" else ""
