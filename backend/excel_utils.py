"""CSV and pure-Python XLSX import/export utilities (uses openpyxl when installed, falls back cleanly)."""
import csv
import io
import zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
from typing import List, Tuple

try:
    import openpyxl  # type: ignore

    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

SPREADSHEET_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"

INVENTORY_COLUMNS = [
    "sku",
    "name",
    "category",
    "warehouse",
    "unit_price",
    "stock",
    "reorder_threshold",
]

SALES_COLUMNS = [
    "order_ref",
    "sku",
    "quantity",
    "unit_price",
    "total_amount",
    "channel",
    "warehouse",
    "quarter",
    "sold_at",
]


def _col_letters_to_index(col_ref: str) -> int:
    idx = 0
    for ch in col_ref:
        if ch.isalpha():
            idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
    return max(0, idx - 1)


def _index_to_col_letters(idx: int) -> str:
    result = []
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result.append(chr(65 + rem))
    return "".join(reversed(result))


def parse_csv_bytes(raw_bytes: bytes) -> List[dict]:
    text = raw_bytes.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for row in reader:
        normalized = {str(k).strip().lower().replace(" ", "_"): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k is not None}
        if any(normalized.values()):
            rows.append(normalized)
    return rows


def parse_xlsx_bytes(raw_bytes: bytes) -> List[dict]:
    """Parse the first worksheet of an .xlsx binary into a list of dicts."""
    if HAS_OPENPYXL:
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
        ws = wb.active
        all_rows = list(ws.iter_rows(values_only=True))
        if not all_rows:
            return []
        headers = [str(h).strip().lower().replace(" ", "_") if h is not None else "" for h in all_rows[0]]
        records = []
        for vals in all_rows[1:]:
            if not any(v is not None and str(v).strip() != "" for v in vals):
                continue
            record = {}
            for i, h in enumerate(headers):
                if h and i < len(vals):
                    record[h] = vals[i]
            records.append(record)
        return records

    # Pure-Python XML XLSX parser (zero external dependencies)
    with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
        shared_strings: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall(f"{{{SPREADSHEET_NS}}}si"):
                parts = [t.text or "" for t in si.iter(f"{{{SPREADSHEET_NS}}}t")]
                shared_strings.append("".join(parts))

        sheet_candidates = sorted(
            name for name in zf.namelist() if name.startswith("xl/worksheets/sheet") and name.endswith(".xml")
        )
        if not sheet_candidates:
            raise ValueError("No worksheet found inside .xlsx archive.")

        sheet_root = ET.fromstring(zf.read(sheet_candidates[0]))
        parsed_rows: List[List[str]] = []
        for row_el in sheet_root.iter(f"{{{SPREADSHEET_NS}}}row"):
            row_map = {}
            max_col = -1
            for cell in row_el.findall(f"{{{SPREADSHEET_NS}}}c"):
                ref = cell.attrib.get("r", "A1")
                col_idx = _col_letters_to_index(ref)
                max_col = max(max_col, col_idx)
                cell_type = cell.attrib.get("t", "")
                val = ""
                if cell_type == "inlineStr":
                    val = "".join(t.text or "" for t in cell.iter(f"{{{SPREADSHEET_NS}}}t"))
                else:
                    v_el = cell.find(f"{{{SPREADSHEET_NS}}}v")
                    raw_val = v_el.text if v_el is not None and v_el.text is not None else ""
                    if cell_type == "s" and raw_val.isdigit():
                        s_idx = int(raw_val)
                        val = shared_strings[s_idx] if s_idx < len(shared_strings) else ""
                    else:
                        val = raw_val
                row_map[col_idx] = val
            if max_col >= 0:
                parsed_rows.append([row_map.get(i, "") for i in range(max_col + 1)])

    if not parsed_rows:
        return []

    headers = [str(h).strip().lower().replace(" ", "_") for h in parsed_rows[0]]
    records = []
    for r in parsed_rows[1:]:
        if not any(str(v).strip() for v in r):
            continue
        item = {}
        for i, h in enumerate(headers):
            if h and i < len(r):
                item[h] = r[i].strip() if isinstance(r[i], str) else r[i]
        records.append(item)
    return records


def build_csv_bytes(rows: List[dict], columns: List[str]) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def build_xlsx_bytes(rows: List[dict], columns: List[str], sheet_name: str = "Inventory") -> bytes:
    """Create a standards-compliant .xlsx workbook in memory."""
    if HAS_OPENPYXL:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = sheet_name[:31]
        ws.append(columns)
        for row in rows:
            ws.append([row.get(col, "") for col in columns])
        out = io.BytesIO()
        wb.save(out)
        return out.getvalue()

    # Pure-Python minimal OpenXML generator
    all_rows = [columns] + [[row.get(col, "") for col in columns] for row in rows]
    sheet_rows_xml = []
    for r_idx, row_vals in enumerate(all_rows, start=1):
        cells_xml = []
        for c_idx, val in enumerate(row_vals):
            cell_ref = f"{_index_to_col_letters(c_idx)}{r_idx}"
            if isinstance(val, (int, float)) and not isinstance(val, bool) and r_idx > 1:
                cells_xml.append(f'<c r="{cell_ref}"><v>{val}</v></c>')
            else:
                safe_text = escape(str(val if val is not None else ""))
                cells_xml.append(f'<c r="{cell_ref}" t="inlineStr"><is><t>{safe_text}</t></is></c>')
        sheet_rows_xml.append(f'<row r="{r_idx}">{"".join(cells_xml)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows_xml)}</sheetData>'
        "</worksheet>"
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{escape(sheet_name[:31])}" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )
    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    wb_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return out.getvalue()


def parse_tabular_upload(filename: str, raw_bytes: bytes) -> Tuple[List[dict], str]:
    lower = filename.lower()
    if lower.endswith(".xlsx"):
        return parse_xlsx_bytes(raw_bytes), "xlsx"
    if lower.endswith(".csv"):
        return parse_csv_bytes(raw_bytes), "csv"
    raise ValueError("Unsupported file type. Upload a .xlsx or .csv file.")
