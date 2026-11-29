# ---------------------------------------------------------------------------
# What each HTTP status code says on the error page.
# A thought is first person ("I", "my"), has no terminal punctuation as the page adds "...", and stays under ~60 characters.
# An unknown code falls back to FALLBACK, so nothing here can 500 inside the error path.
# ---------------------------------------------------------------------------
from http import HTTPStatus

from django.utils.translation import gettext_lazy as _

# Lazy: the dict is built at import time and would otherwise bake in one language.
COPY = {
    400: _("I edited the URL by hand and pressed enter"),
    401: _("The app asks who I am and I have no idea either"),
    402: _("That overdue invoice turns out to be mine"),
    403: _("I asked an admin for just one more permission"),
    404: _("I swear the page was there yesterday"),
    405: _("I sent a POST to a page that only knows how to read"),
    406: _("My browser and the server cannot agree on a format"),
    407: _("The network needs to know me before the app does"),
    408: _("I started the form and went for coffee"),
    409: _("A colleague saved the same row one second before me"),
    410: _("Somebody emptied the trash before I could restore"),
    411: _("I started the upload before anybody counted it"),
    412: _("I saved the version I opened this morning"),
    413: _("I attached the whole folder instead of the invoice"),
    414: _("I pasted the entire search into the URL bar"),
    415: _("I uploaded a .exe and hoped nobody would check"),
    418: _("I asked the warehouse for a coffee"),
    421: _("My request arrived somewhere it was never addressed"),
    422: _("I filled in every field and none of it makes sense"),
    423: _("My row is locked and nobody will admit to it"),
    425: _("I clicked Save before the page finished loading"),
    426: _("My browser is older than the warehouse"),
    428: _("I overwrote a row I never looked at"),
    429: _("I pressed Save eleven times because nothing happened"),
    431: _("My headers are bigger than the page"),
    451: _("The lawyers got involved in my inventory system"),

    500: _("My service is down again"),
    501: _("The roadmap finally caught up with me"),
    502: _("I blamed the network and it really is the network"),
    503: _("I deployed during working hours"),
    504: _("I refresh and hope it was only slow"),
    505: _("My client is older than the codebase"),
    507: _("My disk filled up on a Friday afternoon"),
    508: _("My assembly turns out to contain itself"),
    510: _("It works for everyone except me"),
    511: _("The café wifi asks for my email again"),
}

FALLBACK = _("It works on my machine")

DATABASE_DOWN = _("I swear the database was there 3 seconds ago")

# Never translated, like the whole HTTP ERROR line it ends.
DATABASE_DOWN_REASON = "DATABASE"


def for_code(code):
    return COPY.get(code, FALLBACK)


def phrase(code, reason=None):
    # HTTPStatus raises on a code it does not know, and nothing in the error path may 500.
    try:
        text = HTTPStatus(code).phrase.upper()
    except ValueError:
        text = ""
    return "%s (%s)" % (text, reason) if reason else text
