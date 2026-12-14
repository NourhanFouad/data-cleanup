# Clean up a messy table

Upload a messy CSV, Excel or text PDF, get a clean table back: dates in one
format, amounts as numbers, phone numbers as digits, spacing normalised,
duplicates flagged. Every row it could not read is listed with the reason and
its original cells, so nothing disappears quietly.

## What it does

- **Reads** CSV, Excel (`.xlsx`) and text-based PDF (through `pdftotext`).
- **Finds the columns** by name, in English or Arabic: date/التاريخ,
  name/العميل/الصنف, amount/المبلغ/السعر, phone/الهاتف, notes/ملاحظات.
- **Normalises**:
  - dates from `2026-03-01`, `01/03/2026`, `01.03.2026`, `1 Mar 2026` and more;
  - amounts from `EGP 1,250.50`, `1.250,50`, `٣٤٠` (Arabic-Indic digits) and
    plain numbers;
  - phone numbers from `+20 122 333 4444` or `0100 111 2222`;
  - spacing and non-breaking spaces everywhere.
- **Flags duplicates** on date + name + amount + phone, unless you tick "keep
  duplicate rows".
- **Lists failures**: empty rows, unreadable dates, missing amounts, phones too
  short, duplicates — each with the row number, the reason and the original
  cells.
- **Downloads** the clean table as CSV.

## What it does not do

- It does not guess. A row with no readable date or amount is reported, not
  filled in.
- A PDF must have a text layer. A scan needs OCR first; this app will say the
  PDF could not be read rather than inventing rows.
- One table per file, no merging of several files, no column renaming UI, no
  database output (CSV only).
- The cleaned result is kept in memory for the browser session, not stored.
- The sample file in `data/` is made up for the demo.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py            # http://127.0.0.1:5013
```

Upload `data/messy_orders.csv` to see 4 clean rows and 4 rejected ones.

## Tests

```bash
PYTHONPATH=. pytest -q
```

8 tests: dates, amounts and phones normalised (including Arabic digits),
clean and failed rows split correctly, duplicates kept on request, the CSV
export, unrecognisable columns refused, upload then download, and a PDF without
the tool saying so instead of failing silently.

## Layout

```
app/__init__.py     upload, preview and CSV download
app/clean.py        reading, normalising, duplicate and failure reporting
app/templates/index.html
data/messy_orders.csv
tests/test_clean.py
```
