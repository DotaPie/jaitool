# ---------------------------------------------------------------------------
# The QR label: what it says, how it is arranged, and the SVG and PDF renderers that draw it.
# One layout pass feeds both, so the preview on screen and the print cannot drift apart.
# Every label is the SAME size: nothing here may depend on the row being printed.
# The code is sized for the biggest symbol this install can print, the id for the longest id.
# Outward from the code: margin, then the frame's stroke and outer, which exist only with a frame.
# Every box is the ink, never the line box: at margin 0 the glyphs touch all four edges.
# ---------------------------------------------------------------------------
import io
import math
import os

from django.conf import settings
from django.utils.html import escape
from django.utils.translation import gettext as _

MM = 72.0 / 25.4

# 0.5mm clears the 0.4mm module a phone camera needs, at arm's length.
MODULE_MM = 0.5

# "#" plus nine digits: the type size is set once against that worst case.
ID_CHARS = 10

# /inventory/assemblies/<nine digits>/, the longest path a label can carry.
PATH_CHARS = 32

# Share of the code: code to text, which is also the code's quiet zone on that side.
GAP = 0.08

# Measured (1493/2048 in DejaVu and Vera): reportlab reports these TTFs' ascent as their cap height.
CAP = 0.729

# The frame's stroke sits OUTSIDE the margin, so a frame grows the page. Also the cut lines' width.
BORDER_W = 0.8

# Q rather than the usual M: a warehouse label gets rubbed.
ERROR_LEVEL = "q"

# Portrait, in mm.
PAPERS = {
    "a3": (297.0, 420.0),
    "a4": (210.0, 297.0),
    "a5": (148.0, 210.0),
    "a6": (105.0, 148.0),
    "b4": (250.0, 353.0),
    "b5": (176.0, 250.0),
    "jisb5": (182.0, 257.0),
    "letter": (215.9, 279.4),
    "legal": (215.9, 355.6),
    "tabloid": (279.4, 431.8),
    "executive": (184.15, 266.7),
    "halfletter": (139.7, 215.9),
}
PAPER_NAMES = (
    ("a3", "A3"), ("a4", "A4"), ("a5", "A5"), ("a6", "A6"),
    ("b4", "B4 (ISO)"), ("b5", "B5 (ISO)"), ("jisb5", "B5 (JIS)"),
    ("letter", "Letter"), ("legal", "Legal"), ("tabloid", "Tabloid"),
    ("executive", "Executive"), ("halfletter", "Half Letter"),
)

# What an office printer refuses to print into. Labels butt up, with no gap between them.
SHEET_MARGIN = 5.0

DEFAULTS = {"place": "after", "show": "both", "margin": 10, "frame": False, "outer": 10,
            "sheet": False, "paper": "a4", "cut": False, "copies": 1}

# Caps one request: the PDF holds every selected label this many times over.
COPIES_MAX = 100

# The design is one install-wide answer an admin gives; the print options are per user.
DESIGN_KEYS = ("place", "show", "margin", "frame", "outer")
PRINT_KEYS = ("sheet", "paper", "cut", "copies")


# ---------------------------------------------------------------------------
# Spec
# ---------------------------------------------------------------------------

# Built at call time, so the labels honour the active language.
def choices():
    return {
        "show": [("both", _("QR code and ID")), ("qr", _("QR code only")), ("text", _("ID only"))],
        "place": [("before", _("Above the code")), ("after", _("Below the code"))],
        "paper": [(key, "%s - %g x %g mm" % (name, *PAPERS[key])) for key, name in PAPER_NAMES],
    }


def _pick(data, name, allowed):
    value = data.get(name, DEFAULTS[name])
    return value if value in allowed else DEFAULTS[name]


def _pct(data, name):
    try:
        value = int(float(str(data.get(name, DEFAULTS[name]))))
    except (TypeError, ValueError):
        value = DEFAULTS[name]
    return min(100, max(0, value))


def _copies(data):
    try:
        value = int(float(str(data.get("copies", DEFAULTS["copies"]))))
    except (TypeError, ValueError):
        value = DEFAULTS["copies"]
    return min(COPIES_MAX, max(1, value))


def _flag(data, name):
    value = data.get(name, DEFAULTS[name])

    # Every switch is paired with a hidden "0" on the form, so an absent name means "not asked".
    return value in ("1", "true", "on") if isinstance(value, str) else bool(value)


# A missing key falls back to DEFAULTS, so stored specs survive an option being added or dropped.
def spec_from(data):
    return {
        "place": _pick(data, "place", ("before", "after")),
        "show": _pick(data, "show", ("both", "qr", "text")),
        "margin": _pct(data, "margin"),
        "frame": _flag(data, "frame"),
        "outer": _pct(data, "outer"),
        "sheet": _flag(data, "sheet"),
        "paper": _pick(data, "paper", set(PAPERS)),
        "cut": _flag(data, "cut"),
        "copies": _copies(data),
    }


# ---------------------------------------------------------------------------
# Typeface
# ---------------------------------------------------------------------------

_FACE = None


# reportlab's built-ins are WinAnsi and cannot spell a Slovak name, so a real TTF wins when present.
def face():
    global _FACE
    if _FACE is not None:
        return _FACE
    import reportlab
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    vera = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
    dejavu = "/usr/share/fonts/truetype/dejavu"
    css = "DejaVu Sans, Verdana, sans-serif"

    # Assigned once, at the end: another thread reads it the moment it is set.
    found = ("Helvetica", "Helvetica-Bold", css)
    for regular, bold in ((os.path.join(dejavu, "DejaVuSans.ttf"),
                           os.path.join(dejavu, "DejaVuSans-Bold.ttf")),
                          (os.path.join(vera, "Vera.ttf"), os.path.join(vera, "VeraBd.ttf"))):
        if os.path.exists(regular) and os.path.exists(bold):
            pdfmetrics.registerFont(TTFont("jt-label", regular))
            pdfmetrics.registerFont(TTFont("jt-label-bold", bold))
            found = ("jt-label", "jt-label-bold", css)
            break
    _FACE = found
    return _FACE


def _width_of(text, font, size):
    from reportlab.pdfbase.pdfmetrics import stringWidth
    return stringWidth(text, font, size)


_QR = None


def qr_size():
    global _QR
    if _QR is None:
        import segno

        # Lowercase, so segno picks byte mode: the same, larger, encoding a real URL gets.
        payload = "x" * (len(settings.PUBLIC_URL.rstrip("/")) + PATH_CHARS)
        modules = len(list(segno.make_qr(payload, error=ERROR_LEVEL).matrix))
        _QR = modules * MODULE_MM * MM
    return _QR


# Against the WIDEST digit, so no id can overflow whatever the face does with figures.
def id_size():
    _regular, bold, _css = face()
    widest = max(_width_of(d, bold, 100.0) for d in "0123456789")
    span = _width_of("#", bold, 100.0) + (ID_CHARS - 1) * widest
    return qr_size() * 100.0 / span


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

# Given by the CENTRE of its ink box; each renderer derives its own baseline from cap.
def _text_block(text, size, cx, cy, turn):
    _regular, bold, _css = face()
    return {"t": "text", "cx": cx, "cy": cy, "size": size, "cap": CAP * size, "font": bold,
            "text": text, "w": _width_of(text, bold, size), "turn": turn}


# y counts DOWN from the page's top-left; each renderer turns that into its own space.
def layout(spec, id_text, has_qr=True):
    show = spec["show"] if has_qr else "text"
    qr = qr_size()
    margin = qr * spec["margin"] / 100.0
    gap = qr * GAP
    edge = BORDER_W if spec["frame"] else 0.0
    outer = qr * spec["outer"] / 100.0 if spec["frame"] else 0.0
    pad = margin + edge + outer
    size = id_size()
    cap = CAP * size
    text = str(id_text or "")

    # Never the extent of THIS id: every label reserves the span of the longest one.
    if show == "qr":
        content_w = content_h = qr
    elif show == "text":
        # No code: the id turns, and the label becomes a strip as wide as the digits are tall.
        content_w, content_h = cap, qr
    else:
        content_w, content_h = qr, qr + gap + cap
    page_w = content_w + 2 * pad
    page_h = content_h + 2 * pad
    x0 = y0 = pad

    blocks = []
    if edge:
        # Centred on the stroke, so its outer face is exactly outer in from the page edge.
        blocks.append({"t": "rect", "x": outer + edge / 2.0, "y": outer + edge / 2.0,
                       "w": page_w - 2 * outer - edge, "h": page_h - 2 * outer - edge})
    if show == "text":
        blocks.append(_text_block(text, size, x0 + cap / 2.0, y0 + qr / 2.0, 90))
        return {"page": (page_w, page_h), "blocks": blocks}

    text_first = spec["place"] == "before"
    blocks.append({"t": "qr", "x": x0,
                   "y": y0 + (cap + gap if text_first and show == "both" else 0.0), "s": qr})
    if show == "both":
        top = y0 if text_first else y0 + qr + gap
        blocks.append(_text_block(text, size, x0 + qr / 2.0, top + cap / 2.0, 0))
    return {"page": (page_w, page_h), "blocks": blocks}


# Outer edges included, or the block cannot be trimmed; count stops a line at the last cell needing it.
def cut_lines(cols, rows, count, label_w, label_h):
    full, part = divmod(min(count, cols * rows), cols)
    if not full and not part:
        return []

    def filled(row):
        return cols if row < full else (part if row == full else 0)

    out = []
    for i in range(cols + 1):
        deep = full + (1 if part and i <= part else 0)
        if deep:
            out.append((i * label_w, 0.0, i * label_w, deep * label_h))
    for j in range(full + (1 if part else 0) + 1):
        wide = max(filled(j - 1) if j else 0, filled(j))
        if wide:
            out.append((0.0, j * label_h, wide * label_w, j * label_h))
    return out


# ---------------------------------------------------------------------------
# QR code
# ---------------------------------------------------------------------------

def qr_symbol(spec, url):
    if spec["show"] == "text" or not url:
        return None
    import segno

    # make_qr, never make: a short payload would come out as a Micro QR, which many phones refuse.
    return segno.make_qr(str(url), error=ERROR_LEVEL)


def _qr_path(symbol, x, y, size):
    matrix = list(symbol.matrix)
    n = len(matrix)
    unit = size / float(n)
    out = []
    for r, row in enumerate(matrix):
        c = 0
        while c < n:
            if not row[c]:
                c += 1
                continue
            start = c
            while c < n and row[c]:
                c += 1
            x0, x1 = x + start * unit, x + c * unit
            y0 = y + r * unit
            out.append("M%.2f %.2fH%.2fV%.2fH%.2fZ" % (x0, y0, x1, y0 + unit, x0))
    return "".join(out)


def _qr_image(symbol):
    from reportlab.lib.utils import ImageReader

    modules = len(list(symbol.matrix))
    buf = io.BytesIO()

    # border=0: margin and gap are the quiet zone. Scaled so a 300 dpi printer resamples down, not up.
    symbol.save(buf, kind="png", scale=max(4, int(math.ceil(1100.0 / modules))), border=0)
    buf.seek(0)
    return ImageReader(buf)


# ---------------------------------------------------------------------------
# Renderers
# ---------------------------------------------------------------------------

def _svg_blocks(plan, symbol):
    css = face()[2]
    out = []
    for b in plan["blocks"]:
        if b["t"] == "qr":
            out.append('<path d="%s"/>' % _qr_path(symbol, b["x"], b["y"], b["s"]))
        elif b["t"] == "rect":
            out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="none" '
                       'stroke="#000000" stroke-width="%.2f"/>'
                       % (b["x"], b["y"], b["w"], b["h"], BORDER_W))
        elif b["text"]:
            # textLength is the PDF's measured width, so the preview matches the print in any face.
            turn = ('transform="rotate(90 %.2f %.2f)" ' % (b["cx"], b["cy"])) if b["turn"] else ""
            out.append('<text x="%.2f" y="%.2f" %sfont-family="%s" font-size="%.2f" '
                       'font-weight="bold" text-anchor="middle" textLength="%.2f">%s</text>'
                       % (b["cx"], b["cy"] + b["cap"] / 2.0, turn, css, b["size"], b["w"],
                          escape(b["text"])))
    return "".join(out)


def _cut_path(lines, origin_x=0.0, origin_y=0.0):
    return "".join("M%.2f %.2fL%.2f %.2f" % (origin_x + x1, origin_y + y1, origin_x + x2,
                                             origin_y + y2)
                   for x1, y1, x2, y2 in lines)


def svg(spec, id_text, url, max_px=300.0):
    symbol = qr_symbol(spec, url)
    plan = layout(spec, id_text, symbol is not None)
    page_w, page_h = plan["page"]
    k = max_px / max(page_w, page_h, 1.0)
    return ('<svg class="label-svg" xmlns="http://www.w3.org/2000/svg" width="%.0f" height="%.0f" '
            'viewBox="0 0 %.2f %.2f">'
            '<rect x="0" y="0" width="%.2f" height="%.2f" fill="#ffffff"/>'
            '<g fill="#000000">%s</g></svg>'
            % (page_w * k, page_h * k, page_w, page_h, page_w, page_h,
               _svg_blocks(plan, symbol)))


# The label is drawn once into <defs> and <use>d per cell: per-cell paths would be a megabyte.
def sheet_svg(spec, id_text, url, count=None, max_px=320.0):
    symbol = qr_symbol(spec, url)
    plan = layout(spec, id_text, symbol is not None)
    grid = sheet_grid(spec, plan["page"])
    if grid is None:
        return None
    cols, rows, page = grid
    per_page = cols * rows
    shown = per_page if count is None else max(1, min(int(count), per_page))
    label_w, label_h = plan["page"]
    left = (page[0] - cols * label_w) / 2.0
    top = (page[1] - rows * label_h) / 2.0
    k = max_px / max(page[0], page[1], 1.0)
    out = ['<svg class="label-svg" xmlns="http://www.w3.org/2000/svg" width="%.0f" height="%.0f" '
           'viewBox="0 0 %.2f %.2f">' % (page[0] * k, page[1] * k, page[0], page[1]),
           '<defs><g id="jt-label" fill="#000000">%s</g></defs>' % _svg_blocks(plan, symbol),
           '<rect x="0" y="0" width="%.2f" height="%.2f" fill="#ffffff"/>' % page]
    for cell in range(shown):
        row, col = divmod(cell, cols)
        out.append('<use href="#jt-label" x="%.2f" y="%.2f"/>'
                   % (left + col * label_w, top + row * label_h))
    if spec["cut"]:
        out.append('<path d="%s" fill="none" stroke="#000000" stroke-width="%.2f" '
                   'stroke-dasharray="4 3"/>'
                   % (_cut_path(cut_lines(cols, rows, shown, label_w, label_h), left, top),
                      BORDER_W))
    out.append("</svg>")
    return "".join(out)


def sheet_grid(spec, label_page):
    if not spec["sheet"]:
        return None
    label_w, label_h = label_page
    best = None
    short, long_ = PAPERS[spec["paper"]]
    for paper_w, paper_h in ((short, long_), (long_, short)):
        cols = int((paper_w - 2 * SHEET_MARGIN) * MM // label_w)
        rows = int((paper_h - 2 * SHEET_MARGIN) * MM // label_h)
        if cols and rows and (best is None or cols * rows > best[0] * best[1]):
            best = (cols, rows, (paper_w * MM, paper_h * MM))
    return best  # None when one label does not even fit the sheet


# The origin is the label's BOTTOM-left corner on the canvas.
def _draw(canvas_, plan, image, origin_x=0.0, origin_y=0.0):
    page_h = plan["page"][1]
    canvas_.saveState()
    canvas_.translate(origin_x, origin_y)
    canvas_.setFillColorRGB(0, 0, 0)
    canvas_.setStrokeColorRGB(0, 0, 0)
    for b in plan["blocks"]:
        if b["t"] == "qr":
            if image is not None:
                canvas_.drawImage(image, b["x"], page_h - b["y"] - b["s"], b["s"], b["s"],
                                  mask="auto")
        elif b["t"] == "rect":
            canvas_.setLineWidth(BORDER_W)
            canvas_.rect(b["x"], page_h - b["y"] - b["h"], b["w"], b["h"], stroke=1, fill=0)
        elif b["text"]:
            canvas_.setFont(b["font"], b["size"])
            if not b["turn"]:
                canvas_.drawCentredString(b["cx"], page_h - b["cy"] - b["cap"] / 2.0, b["text"])
                continue

            # rotate(-90) because reportlab turns anticlockwise, and the ask is clockwise on the page.
            canvas_.saveState()
            canvas_.translate(b["cx"], page_h - b["cy"])
            canvas_.rotate(-90)
            canvas_.drawCentredString(0, -b["cap"] / 2.0, b["text"])
            canvas_.restoreState()
    canvas_.restoreState()


# The origin is the grid's TOP-left corner, and y counts DOWN in lines.
def _draw_cuts(canvas_, lines, origin_x, origin_y):
    canvas_.saveState()
    canvas_.setStrokeColorRGB(0, 0, 0)
    canvas_.setLineWidth(BORDER_W)
    canvas_.setDash((4, 3))
    for x1, y1, x2, y2 in lines:
        canvas_.line(origin_x + x1, origin_y - y1, origin_x + x2, origin_y - y2)
    canvas_.restoreState()


def pdf(spec, rows):
    from reportlab.pdfgen import canvas as pdfcanvas

    buf = io.BytesIO()
    canvas_ = pdfcanvas.Canvas(buf)
    plans = []
    for id_text, url in rows:
        symbol = qr_symbol(spec, url)
        plans.append((layout(spec, id_text, symbol is not None),
                      _qr_image(symbol) if symbol is not None else None))
    if not plans:
        canvas_.save()
        return buf.getvalue()

    # Every label is the same size, so the grid is measured once off the first one.
    grid = sheet_grid(spec, plans[0][0]["page"])
    if grid is None:
        for plan, image in plans:
            canvas_.setPageSize(plan["page"])
            _draw(canvas_, plan, image)
            canvas_.showPage()
    else:
        cols, rows_n, page = grid
        label_w, label_h = plans[0][0]["page"]
        left = (page[0] - cols * label_w) / 2.0
        top = (page[1] - rows_n * label_h) / 2.0
        for start in range(0, len(plans), cols * rows_n):
            here = plans[start:start + cols * rows_n]
            canvas_.setPageSize(page)
            if spec["cut"]:
                _draw_cuts(canvas_, cut_lines(cols, rows_n, len(here), label_w, label_h),
                           left, page[1] - top)
            for cell, (plan, image) in enumerate(here):
                row, col = divmod(cell, cols)
                _draw(canvas_, plan, image, left + col * label_w,
                      page[1] - top - (row + 1) * label_h)
            canvas_.showPage()
    canvas_.save()
    return buf.getvalue()
