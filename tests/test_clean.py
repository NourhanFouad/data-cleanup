import io

import pytest

from app import create_app
from app.clean import clean_table, parse_amount, parse_date, parse_phone, to_csv

MESSY = """Date , Customer , Amount , Phone , Notes
2026-03-01 ,  Sara   Adel ,"EGP 1,250.50" , 0100 111 2222 ,
01/03/2026 , Omar Hassan , 340 , +20 122 333 4444 , paid
٢٠٢٦-٠٣-٠٥ , Mona , ٩٥٫٠ , 0100 999 8888 , arabic digits
2026-03-01 , sara adel , 1250.50 , 01001112222 , duplicate of row 1
not-a-date , Ali , 100 , 0100 777 6666 ,
, , , ,
2026-03-07 , No Amount , , 0100 555 4444 ,
"""


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "SECRET_KEY": "test"})


@pytest.fixture
def client(app):
    return app.test_client()


def clean(payload=MESSY):
    import csv as csv_module
    rows = list(csv_module.reader(io.StringIO(payload)))
    return clean_table(rows[0], rows[1:])


def test_dates_amounts_and_phones_are_normalised():
    assert parse_date("01/03/2026") == "2026-03-01"
    assert parse_date("2026-03-01") == "2026-03-01"
    assert parse_amount("EGP 1,250.50") == 1250.50
    assert parse_amount("٣٤٠") == 340.0
    assert parse_phone("+20 122 333 4444") == "+201223334444"
    assert parse_phone("0100 111 2222") == "01001112222"


def test_clean_table_splits_good_rows_from_bad():
    result = clean()
    assert len(result["clean"]) == 3
    reasons = [row["reason"] for row in result["failed"]]
    assert any("duplicate" in reason for reason in reasons)
    assert any("date" in reason for reason in reasons)
    assert any("empty row" in reason for reason in reasons)
    assert any("amount" in reason for reason in reasons)


def test_arabic_digits_are_understood():
    result = clean()
    mona = [row for row in result["clean"] if row["name"] == "Mona"][0]
    assert mona["date"] == "2026-03-05"
    assert mona["amount"] == 95.0


def test_duplicates_can_be_kept():
    result = clean_table(
        ["date", "name", "amount"],
        [["2026-03-01", "Sara", "10"], ["2026-03-01", "Sara", "10"]],
        keep_duplicates=True,
    )
    assert len(result["clean"]) == 2
    assert result["failed"] == []


def test_csv_export_has_a_header_and_the_rows():
    text = to_csv(clean())
    assert text.splitlines()[0] == "date,name,amount,phone,notes"
    assert "Sara Adel" in text


def test_unrecognisable_columns_are_refused():
    with pytest.raises(ValueError):
        clean_table(["colour", "size"], [["red", "L"]])


def test_upload_then_download(client):
    response = client.post("/clean", data={"file": (io.BytesIO(MESSY.encode()), "messy.csv")},
                           content_type="multipart/form-data", follow_redirects=True)
    assert b"Clean rows" in response.data
    assert b"Rows that could not be parsed" in response.data
    download = client.get("/clean.csv")
    assert download.status_code == 200
    assert download.data.startswith(b"date,name,amount")


def test_pdf_without_the_tool_says_so(client):
    response = client.post("/clean", data={"file": (io.BytesIO(b"%PDF-1.4 fake"), "table.pdf")},
                           content_type="multipart/form-data", follow_redirects=True)
    assert b"pdftotext" in response.data or b"could not be read" in response.data
