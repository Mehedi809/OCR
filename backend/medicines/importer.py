"""Bulk import of medicines from a CSV or Excel (.xlsx) file."""
import csv
import io

from django.db import transaction
from openpyxl import load_workbook

from .models import Medicine

MAX_ROWS = 50_000
LIMITS = {"brand": 200, "generic": 200, "company": 200, "strength": 100, "form": 100}
ALIASES = {
    "brand": {"brand", "brand name", "brand_name", "medicine", "medicine name", "medicine_name", "trade name", "name"},
    "generic": {"generic", "generic name", "generic_name", "composition"},
    "company": {"company", "company name", "company_name", "manufacturer", "pharma", "pharmaceutical"},
    "strength": {"strength", "dose", "dosage", "power"},
    "form": {"form", "dosage form", "dosage_form", "type"},
}


class ImportFileError(Exception):
    pass


def _map_header(header: list) -> dict[int, str]:
    mapping: dict[int, str] = {}
    for i, h in enumerate(header):
        key = str(h or "").strip().lower()
        for field, names in ALIASES.items():
            if key in names and field not in mapping.values():
                mapping[i] = field
                break
    if "brand" not in mapping.values():
        raise ImportFileError("The first row must be a header containing a 'brand' column "
                              "(columns: brand, generic, company, strength, form).")
    return mapping


def _read_csv(data: bytes) -> list[list]:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ImportFileError("Could not read the file's text encoding. Save it as CSV UTF-8.")
    first = text.splitlines()[0] if text.strip() else ""
    delim = max([",", ";", "\t"], key=first.count)
    return [row for row in csv.reader(io.StringIO(text), delimiter=delim)]


def _read_xlsx(fileobj) -> list[list]:
    try:
        wb = load_workbook(fileobj, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        return [list(r) for r in ws.iter_rows(values_only=True)]
    except Exception:
        raise ImportFileError("Could not read this Excel file. Make sure it is a valid .xlsx file.") from None


def read_rows(uploaded) -> list[dict]:
    name = (uploaded.name or "").lower()
    if name.endswith(".xlsx"):
        raw = _read_xlsx(uploaded)
    elif name.endswith(".csv") or name.endswith(".txt"):
        raw = _read_csv(uploaded.read())
    else:
        raise ImportFileError("Upload a .csv or .xlsx file.")
    raw = [r for r in raw if any(str(c or "").strip() for c in r)]
    if not raw:
        raise ImportFileError("The file is empty.")
    mapping = _map_header(raw[0])
    body = raw[1:]
    if len(body) > MAX_ROWS:
        raise ImportFileError(f"Too many rows (limit {MAX_ROWS}). Split the file.")
    out = []
    for n, r in enumerate(body, start=2):
        rec = {"_row": n}
        for i, field in mapping.items():
            rec[field] = str(r[i]).strip() if i < len(r) and r[i] is not None else ""
        out.append(rec)
    return out


def _key(brand: str, company: str, strength: str) -> tuple:
    return (brand.lower(), company.lower(), strength.lower())


@transaction.atomic
def import_rows(rows: list[dict]) -> dict:
    existing = {_key(b, c, s): pk for pk, b, c, s in Medicine.objects.values_list("id", "brand", "company", "strength")}
    errors: list[str] = []
    skipped = 0
    clean: dict[tuple, dict] = {}  # later rows in the file win over earlier duplicates
    for r in rows:
        vals = {f: r.get(f, "")[:LIMITS[f]] for f in LIMITS}
        if not vals["brand"]:
            skipped += 1
            if len(errors) < 20:
                errors.append(f"Row {r['_row']}: brand is empty, skipped.")
            continue
        clean[_key(vals["brand"], vals["company"], vals["strength"])] = vals

    to_create, to_update = [], []
    unchanged = 0
    by_id = Medicine.objects.in_bulk()
    for k, vals in clean.items():
        if k in existing:
            m = by_id[existing[k]]
            if (m.generic, m.form) != (vals["generic"], vals["form"]):
                m.generic, m.form = vals["generic"], vals["form"]
                to_update.append(m)
            else:
                unchanged += 1
        else:
            to_create.append(Medicine(**vals))
    Medicine.objects.bulk_create(to_create, batch_size=1000)
    Medicine.objects.bulk_update(to_update, ["generic", "form"], batch_size=1000)
    return {"created": len(to_create), "updated": len(to_update), "unchanged": unchanged,
            "skipped": skipped, "errors": errors}
