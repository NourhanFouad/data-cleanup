"""Cleaning a messy table: one row in, one clean row out, or a reason it failed.

Every rule is explicit and every failure keeps the original row, so the caller
sees exactly what was dropped and why instead of a silently shorter table.
"""

import csv
import io
import re
import subprocess
import unicodedata
from datetime import datetime

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
CURRENCY = re.compile(r"(egp|usd|eur|sar|aed|ج\.م|جنيه|ريال|درهم|\$|€|£)", re.IGNORECASE)
NUMBER = re.compile(r"[-+]?\d[\d\s,.]*")
SPACES = re.compile(r"\s+")
PHONE = re.compile(r"[^\d+]")

DATE_FORMATS = (
    "%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d",
    "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%Y-%m-%d %H:%M:%S",
)

HEADER_ALIASES = {
    "date": {"date", "day", "order date", "التاريخ", "تاريخ"},
    "name": {"name", "customer", "client", "product", "item", "الاسم", "العميل", "الصنف"},
    "amount": {"amount", "total", "price", "value", "المبلغ", "السعر", "الإجمالي"},
    "phone": {"phone", "mobile", "tel", "telephone", "الموبايل", "الهاتف", "التليفون"},
    "notes": {"notes", "note", "comment", "remarks", "ملاحظات", "ملاحظة"},
}


def normalise_text(value):
    text = unicodedata.normalize("NFKC", str(value if value is not None else ""))
    text = text.translate(ARABIC_DIGITS)
    text = text.replace("\u00a0", " ")
    return SPACES.sub(" ", text).strip()


def parse_date(value):
    text = normalise_text(value)
    if not text:
        raise ValueError("no date")
    text = text.split("T")[0]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"unreadable date {text!r}")


def parse_amount(value):
    text = normalise_text(value)
    cleaned = CURRENCY.sub("", text).strip()
    match = NUMBER.search(cleaned)
    if not match:
        raise ValueError("no amount")
    number = match.group(0).replace(" ", "")
    if number.count(",") and number.count("."):
        number = number.replace(",", "")
    elif number.count(",") == 1 and len(number.split(",")[-1]) == 2:
        number = number.replace(",", ".")
    else:
        number = number.replace(",", "")
    if number.count(".") > 1:
        parts = number.split(".")
        number = "".join(parts[:-1]) + "." + parts[-1]
    return round(float(number), 2)


def parse_phone(value):
    text = normalise_text(value)
    if not text:
        return ""
    digits = PHONE.sub("", text)
    if len(digits) < 7:
        raise ValueError(f"phone too short {text!r}")
    return digits


def map_header(header):
    mapping = {}
    for index, raw in enumerate(header):
        label = normalise_text(raw).lower()
        for field, names in HEADER_ALIASES.items():
            if label in names and field not in mapping:
                mapping[field] = index
    return mapping


def read_table(filename, payload):
    """Return (header, rows) from CSV, Excel or a text-based PDF."""
    lower = (filename or "").lower()
    if lower.endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook

        workbook = load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
        rows = [list(row) for row in workbook.active.iter_rows(values_only=True)]
    elif lower.endswith((".csv", ".txt")):
        rows = [row for row in csv.reader(io.StringIO(payload.decode("utf-8-sig", errors="replace")))]
    elif lower.endswith(".pdf"):
        rows = _rows_from_pdf(payload)
    else:
        raise ValueError("Only .csv, .xlsx and .pdf files are supported.")
    if not rows:
        return [], []
    return [normalise_text(cell) for cell in rows[0]], rows[1:]


def _rows_from_pdf(payload):
    """PDF tables come out through pdftotext -layout, which is a local binary."""
    try:
        result = subprocess.run(
            ["pdftotext", "-layout", "-", "-"], input=payload, capture_output=True, timeout=30
        )
    except FileNotFoundError as error:
        raise ValueError(
            "Reading PDFs needs the poppler tool pdftotext on this machine; use CSV or Excel instead."
        ) from error
    if result.returncode != 0:
        raise ValueError("That PDF could not be read as text.")
    text = result.stdout.decode("utf-8", "replace")
    rows = []
    for line in text.splitlines():
        if not line.strip():
            continue
        rows.append([cell for cell in re.split(r"\s{2,}", line.strip())])
    return rows


def clean_table(header, rows, keep_duplicates=False):
    """Return {'header', 'clean', 'failed'} where failed rows carry a reason."""
    mapping = map_header(header)
    if "date" not in mapping and "amount" not in mapping and "name" not in mapping:
        raise ValueError("No recognisable columns (need a date, an amount or a name).")

    clean = []
    failed = []
    seen = set()

    for position, row in enumerate(rows, start=2):
        def cell(field):
            index = mapping.get(field)
            if index is None or index >= len(row):
                return ""
            return row[index]

        if not any(normalise_text(value) for value in row):
            failed.append({"row": position, "reason": "empty row", "cells": [str(c) for c in row]})
            continue

        try:
            record = {
                "date": parse_date(cell("date")) if "date" in mapping else "",
                "name": normalise_text(cell("name"))[:120],
                "amount": parse_amount(cell("amount")) if "amount" in mapping else None,
                "phone": parse_phone(cell("phone")) if "phone" in mapping else "",
                "notes": normalise_text(cell("notes"))[:200],
            }
            if "amount" in mapping and record["amount"] is None:
                raise ValueError("no amount")
        except ValueError as error:
            failed.append({"row": position, "reason": str(error), "cells": [str(c) for c in row]})
            continue

        signature = (record["date"], record["name"].lower(), record["amount"], record["phone"])
        if not keep_duplicates and signature in seen:
            failed.append({"row": position, "reason": "duplicate of an earlier row",
                           "cells": [str(c) for c in row]})
            continue
        seen.add(signature)
        clean.append(record)

    return {"header": header, "clean": clean, "failed": failed,
            "columns": list(mapping.keys())}


def to_csv(result):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["date", "name", "amount", "phone", "notes"])
    for row in result["clean"]:
        writer.writerow([row["date"], row["name"],
                         "" if row["amount"] is None else f"{row['amount']:.2f}",
                         row["phone"], row["notes"]])
    return buffer.getvalue()
