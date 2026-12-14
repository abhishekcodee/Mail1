"""Parse recipient lists from CSV, XLSX and XLS uploads.

- Detects the email column from headers ("email", "e-mail", "mail", ...) or, failing that,
  from the column with the most valid-looking addresses.
- Validates each address, removes duplicates (case-insensitive) and reports invalid rows.
"""
import csv
import io
import os

from app.utils.errors import APIError
from app.utils.validation import normalize_email

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}
EMAIL_HEADERS = ("email", "e-mail", "email address", "email_address", "emailaddress", "mail", "e mail")
NAME_HEADERS = ("name", "full name", "full_name", "fullname", "first name", "first_name", "contact", "contact name")

# File signatures - extensions alone are not trusted.
XLSX_MAGIC = b"PK\x03\x04"
XLS_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def read_rows(filename: str, data: bytes, max_rows: int) -> list[list[str]]:
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise APIError("Unsupported file type. Upload a .csv, .xlsx or .xls file.", 415)
    if not data:
        raise APIError("The uploaded file is empty.", 422)

    if ext == ".xlsx":
        if not data.startswith(XLSX_MAGIC):
            raise APIError("This file is not a valid .xlsx workbook.", 422)
        rows = _read_xlsx(data, max_rows)
    elif ext == ".xls":
        if not data.startswith(XLS_MAGIC):
            raise APIError("This file is not a valid .xls workbook.", 422)
        rows = _read_xls(data, max_rows)
    else:
        if data.startswith(XLSX_MAGIC) or data.startswith(XLS_MAGIC) or b"\x00" in data[:2048]:
            raise APIError("This file is not a text CSV file.", 422)
        rows = _read_csv(data, max_rows)
    return [[_cell(v) for v in row] for row in rows if any(_cell(v) for v in row)]


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _read_csv(data: bytes, max_rows: int):
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = []
    for i, row in enumerate(csv.reader(io.StringIO(text), dialect)):
        if i > max_rows:
            raise APIError(f"Too many rows (max {max_rows}).", 422)
        rows.append(row)
    return rows


def _read_xlsx(data: bytes, max_rows: int):
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - openpyxl raises many types
        raise APIError(f"Could not read the Excel file: {exc}", 422)
    try:
        ws = wb.worksheets[0]
        rows = []
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i > max_rows:
                raise APIError(f"Too many rows (max {max_rows}).", 422)
            rows.append(list(row))
        return rows
    finally:
        wb.close()


def _read_xls(data: bytes, max_rows: int):
    import xlrd
    try:
        book = xlrd.open_workbook(file_contents=data, on_demand=True)
    except Exception as exc:  # noqa: BLE001
        raise APIError(f"Could not read the Excel file: {exc}", 422)
    sheet = book.sheet_by_index(0)
    if sheet.nrows > max_rows + 1:
        raise APIError(f"Too many rows (max {max_rows}).", 422)
    return [sheet.row_values(r) for r in range(sheet.nrows)]


def _match_header(header: str, candidates) -> bool:
    h = header.strip().lower().replace("_", " ")
    return h in candidates or any(h == c.replace("_", " ") for c in candidates)


def detect_columns(rows: list[list[str]]):
    """Return (has_header, email_col, name_col, columns)."""
    if not rows:
        raise APIError("No rows found in the file.", 422)
    header = rows[0]
    width = max(len(r) for r in rows[:200])
    header_has_email_values = any(normalize_email(v)[0] for v in header)

    email_col = name_col = None
    if not header_has_email_values:
        for i, h in enumerate(header):
            if email_col is None and _match_header(h, EMAIL_HEADERS):
                email_col = i
            if name_col is None and _match_header(h, NAME_HEADERS):
                name_col = i
        if email_col is None:
            for i, h in enumerate(header):
                if "mail" in h.lower():
                    email_col = i
                    break

    has_header = not header_has_email_values
    body = rows[1:] if has_header else rows
    if email_col is None:
        scores = [0] * width
        for row in body[:500]:
            for i, v in enumerate(row):
                if "@" in v and normalize_email(v)[0]:
                    scores[i] += 1
        if not any(scores):
            raise APIError("Could not find a column containing email addresses.", 422)
        email_col = max(range(width), key=lambda i: scores[i])

    columns = [h or f"Column {i + 1}" for i, h in enumerate(header)] if has_header else [f"Column {i + 1}" for i in range(width)]
    return has_header, email_col, name_col, columns


def parse_recipients(filename: str, data: bytes, max_rows: int, email_column: int | None = None) -> dict:
    rows = read_rows(filename, data, max_rows)
    has_header, email_col, name_col, columns = detect_columns(rows)
    if email_column is not None:
        if not 0 <= email_column < len(columns):
            raise APIError("Selected email column does not exist.", 422)
        email_col = email_column
    body = rows[1:] if has_header else rows

    valid, invalid, duplicates, seen = [], [], [], set()
    for idx, row in enumerate(body, start=2 if has_header else 1):
        raw = row[email_col] if email_col < len(row) else ""
        name = row[name_col] if name_col is not None and name_col < len(row) else ""
        if not raw:
            continue
        email, err = normalize_email(raw)
        if not email:
            invalid.append({"row": idx, "value": raw[:320], "reason": err})
        elif email in seen:
            duplicates.append({"row": idx, "email": email})
        else:
            seen.add(email)
            valid.append({"email": email, "name": name[:200]})

    return {
        "filename": filename,
        "columns": columns,
        "email_column": email_col,
        "email_column_name": columns[email_col] if email_col < len(columns) else f"Column {email_col + 1}",
        "name_column": name_col,
        "total_rows": len(body),
        "valid": valid,
        "invalid": invalid,
        "duplicates": duplicates,
        "summary": {"valid": len(valid), "invalid": len(invalid), "duplicates": len(duplicates)},
    }
