# ---------------------------------------------------------------------------
# Export to CSV: a table's own rendered fragment, read back out as a file.
# The request is the table's own pager request plus ?export=<its page param>.
# The CSV is read out of the rendered table, so it has exactly the columns and text the screen shows.
# A cell's data-csv replaces its text: a Boolean reads Yes on screen and true in the file.
# ---------------------------------------------------------------------------
import csv
import io
import re
import zipfile
from html.parser import HTMLParser

from django.http import HttpResponse
from django.utils import timezone
from django.utils.text import slugify

PARAM = "export"
SKIP = {"col-sel", "col-thumb", "col-actions", "col-fill"}
HIDDEN = {"svg", "script", "style", "template"}
NOT_VALUES = {"hidden", "checkbox", "radio", "submit", "button", "file", "image", "reset"}

# Security: Excel runs a cell starting with one of these as a formula; csv_import strips the guard again.
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")

# A plain number like -5 or -1 234,50 is no formula, and a guard would turn it into text.
NUMBER = re.compile(r"[+-]?[\d\s.,]*")


def requested(request):
    return request.method == "GET" and bool(request.GET.get(PARAM))


class _TableReader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.depth = 0
        self.done = False
        self.row = None
        self.cell = None
        self.hidden = 0
        self.options = None
        self.picked = None

    def handle_starttag(self, tag, attrs):
        if self.done:
            return
        if tag == "table":
            self.depth += 1
            return
        if self.depth != 1:
            return
        a = dict(attrs)
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = {"parts": [], "css": set((a.get("class") or "").split()),
                         "span": "colspan" in a, "csv": a.get("data-csv")}
        elif self.cell is None:
            return
        elif tag in HIDDEN:
            self.hidden += 1
        elif tag == "select":
            self.options, self.picked = [], None
        elif tag == "option" and self.options is not None:
            self.options.append([])
            if "selected" in a and self.picked is None:
                self.picked = len(self.options) - 1
        elif tag == "input" and (a.get("type") or "text").lower() not in NOT_VALUES:
            self.cell["parts"].append(" %s " % (a.get("value") or ""))
        elif tag == "br":
            self.cell["parts"].append(" ")

    def handle_endtag(self, tag):
        if self.done:
            return
        if tag == "table":
            self.depth -= 1
            self.done = self.depth == 0
            return
        if self.depth != 1:
            return
        if tag in HIDDEN and self.hidden:
            self.hidden -= 1
        elif tag == "select" and self.cell is not None and self.options is not None:
            if self.options:
                chosen = self.options[self.picked or 0]
                self.cell["parts"].append(" %s " % "".join(chosen))
            self.options = None
        elif tag in ("td", "th") and self.cell is not None:
            text = " ".join("".join(self.cell.pop("parts")).split())
            self.cell["text"] = text if self.cell["csv"] is None else self.cell["csv"]
            self.row.append(self.cell)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        if self.done or self.depth != 1 or self.cell is None or self.hidden:
            return
        if self.options is not None:
            if self.options:
                self.options[-1].append(data)
            return
        self.cell["parts"].append(data)


def table_rows(html):
    reader = _TableReader()
    reader.feed(html)
    reader.close()
    if not reader.rows:
        return []
    head, body = reader.rows[0], reader.rows[1:]
    keep = [i for i, c in enumerate(head) if not c["css"] & SKIP]
    out = [[head[i]["text"] for i in keep]]
    for row in body:
        # The "nothing here" row is one cell spanning the table.
        if any(c["span"] for c in row):
            continue
        out.append([row[i]["text"] if i < len(row) else "" for i in keep])
    return out


def filename(request):
    parts = [p for p in request.path.split("/") if p][1:]
    frag = request.GET.get("frag")
    if frag and (not parts or parts[-1] != frag):
        parts.append(frag)
    stem = slugify("-".join(parts)) or "table"
    return f"{stem}-{timezone.localdate().isoformat()}.csv"


def csv_response(request, html):
    return rows_response(table_rows(html), filename(request))


def guard(cell):
    text = "" if cell is None else str(cell)
    return "'" + text if text.startswith(FORMULA_START) and not NUMBER.fullmatch(text) else text


# A byte-order mark for Excel, and no trailing newline.
def rows_text(rows):
    buf = io.StringIO()
    csv.writer(buf).writerows([guard(c) for c in row] for row in rows)
    return "﻿" + buf.getvalue().rstrip("\r\n")


def _download(resp, name):
    resp["Content-Disposition"] = f'attachment; filename="{name}"'
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


def rows_response(rows, name):
    return _download(HttpResponse(rows_text(rows), content_type="text/csv; charset=utf-8"), name)


def zip_response(files, name):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for stem, rows in files:
            zf.writestr(stem + ".csv", rows_text(rows))
    return _download(HttpResponse(buf.getvalue(), content_type="application/zip"), name)
