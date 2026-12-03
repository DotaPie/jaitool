# ---------------------------------------------------------------------------
# Import from CSV: an uploaded file read into rows of cells, and the cell formats every import accepts.
# UTF-8 with or without Excel's BOM, else Windows-1250, which Excel saves in a Slovak locale.
# The separator is read off the header line: Excel writes ; wherever the decimal mark is a comma.
# ---------------------------------------------------------------------------
import csv
import io

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from . import dates
from .export import FORMULA_START

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 2000


class CsvError(ValueError):
    pass


# The export's formula guard taken off again, so an exported file imports back as it was.
def _unguard(cell):
    return cell[1:] if cell.startswith("'") and cell[1:].startswith(FORMULA_START) else cell


def read(upload):
    if upload is None:
        raise CsvError(_("Choose a CSV file."))
    if upload.size > MAX_BYTES:
        raise CsvError(_("The file is larger than 5 MB."))
    raw = upload.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("cp1250")
        except UnicodeDecodeError:
            raise CsvError(_("The file is not text. Save it from Excel as CSV."))
    first = text.split("\n", 1)[0]

    # Ties go to the comma, which is what a one-column file and the template both are.
    sep = max((",", ";", "\t"), key=first.count)
    records = list(csv.reader(io.StringIO(text), delimiter=sep))
    if not records or not any(c.strip() for c in records[0]):
        raise CsvError(_("The file is empty."))
    header = [_unguard(c.strip()).lower() for c in records[0]]
    if len(set(n for n in header if n)) != len([n for n in header if n]):
        raise CsvError(_("Two columns have the same name."))

    rows = []

    # The spreadsheet's own row number, header and blank rows included, so "row 5" is row 5 in Excel.
    for number, record in enumerate(records[1:], start=2):
        cells = [_unguard(c.strip()) for c in record]
        if not any(cells):
            continue
        if len(cells) > len(header) and any(cells[len(header):]):
            raise CsvError(_("Row %(n)d has more cells than the header has columns.") % {"n": number})

        # A column with no name is ignored only while it is empty; data under it would vanish silently.
        if any(cell and not name for name, cell in zip(header, cells)):
            raise CsvError(_("Row %(n)d has a value in a column with no name.") % {"n": number})
        rows.append((number, {name: cell for name, cell in zip(header, cells) if name}))
    if not rows:
        raise CsvError(_("The file has no rows under its header."))
    if len(rows) > MAX_ROWS:
        raise CsvError(ngettext("The file has %(n)d row. Import at most %(max)d at a time.",
                                "The file has %(n)d rows. Import at most %(max)d at a time.", len(rows))
                       % {"n": len(rows), "max": MAX_ROWS})
    return [n for n in header if n], rows


def is_email(text):
    try:
        validate_email(text)
    except ValidationError:
        return False
    return True


# On every name, so no name can ever read as a user in a cell that takes either.
def not_email(value):
    if is_email(value):
        raise ValidationError(_("A name cannot be an email address."))


def boolean(text):
    text = text.lower()
    if text in ("", "false"):
        return False
    if text == "true":
        return True
    raise ValueError(_("Enter true or false."))


# Split on |: a name or an option may hold a space or a comma.
def split(text):
    return [v.strip() for v in text.split("|") if v.strip()]


def decimal(text):
    text = text.replace(" ", "").replace(" ", "")
    return text.replace(",", ".") if "," in text and "." not in text else text


def date(text):
    return dates.parse(text).isoformat()
