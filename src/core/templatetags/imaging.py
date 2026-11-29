# ---------------------------------------------------------------------------
# Template access to an image's derivatives; core/images.py says what is generated.
# ---------------------------------------------------------------------------

from django import template

from core import images

register = template.Library()


@register.filter
def image_url(fieldfile):
    return images.image_url(fieldfile)


@register.filter
def thumb_url(fieldfile):
    return images.thumb_url(fieldfile)
