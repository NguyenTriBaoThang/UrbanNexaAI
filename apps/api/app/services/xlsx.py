"""Minimal stdlib XLSX reader & styled writer (zero external dependencies)."""
import io
import zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as _xml_escape

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
REL_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _col_letters(idx_1based: int) -> str:
    chars: list[str] = []
    n = idx_1based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))


def write_xlsx_bytes(
    headers: list[str],
    rows: list[list[object]],
    *,
    header_styles: list[str] | None = None,
    col_widths: list[float] | None = None,
    sheet_name: str = "POI_Verify",
) -> bytes:
    """Build a valid OpenXML .xlsx workbook with colored header styles, AutoFilter & frozen header row.

    ``header_styles`` accepts per-column style tags: ``"blue"``, ``"yellow"``, ``"green"`` (default ``"blue"``).
    """
    safe_sheet = (sheet_name or "Sheet1")[:31].replace(":", "_").replace("/", "_").replace("\\", "_")
    style_idx_map = {"blue": 1, "yellow": 2, "green": 3}

    cols_xml = ""
    if col_widths:
        parts = []
        for i, w in enumerate(col_widths, start=1):
            parts.append(f'<col min="{i}" max="{i}" width="{max(8.0, float(w)):.1f}" customWidth="1"/>')
        cols_xml = "<cols>" + "".join(parts) + "</cols>"

    row_xml_parts: list[str] = []
    # Header row (row 1)
    h_cells: list[str] = []
    for c_idx, title in enumerate(headers, start=1):
        ref = f"{_col_letters(c_idx)}1"
        tag = (header_styles[c_idx - 1] if header_styles and c_idx - 1 < len(header_styles) else "blue")
        s_id = style_idx_map.get(tag, 1)
        h_cells.append(f'<c r="{ref}" t="inlineStr" s="{s_id}"><is><t>{_xml_escape(str(title))}</t></is></c>')
    row_xml_parts.append(f'<row r="1" ht="28" customHeight="1">{"".join(h_cells)}</row>')

    # Data rows (row 2+)
    for r_offset, row in enumerate(rows, start=2):
        cells: list[str] = []
        for c_idx in range(1, len(headers) + 1):
            val = row[c_idx - 1] if c_idx - 1 < len(row) else ""
            ref = f"{_col_letters(c_idx)}{r_offset}"
            if val is None or val == "":
                cells.append(f'<c r="{ref}" s="4"/>')
            elif isinstance(val, (int, float)) and not isinstance(val, bool):
                cells.append(f'<c r="{ref}" s="4"><v>{val}</v></c>')
            else:
                text = str(val)
                cells.append(f'<c r="{ref}" t="inlineStr" s="4"><is><t xml:space="preserve">{_xml_escape(text)}</t></is></c>')
        row_xml_parts.append(f'<row r="{r_offset}" ht="20" customHeight="1">{"".join(cells)}</row>')

    last_col = _col_letters(max(1, len(headers)))
    last_row = max(1, len(rows) + 1)

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '</sheetView></sheetViews>'
        '<sheetFormatPr defaultRowHeight="20"/>'
        f'{cols_xml}'
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        f'<autoFilter ref="A1:{last_col}{last_row}"/>'
        '</worksheet>'
    )

    styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="4">
    <font><sz val="11"/><name val="Calibri"/></font>
    <font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
    <font><b/><sz val="11"/><color rgb="FFC00000"/><name val="Calibri"/></font>
    <font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
  </fonts>
  <fills count="5">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF005F7F"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFFC000"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1E7E34"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFD0D7DE"/></left>
      <right style="thin"><color rgb="FFD0D7DE"/></right>
      <top style="thin"><color rgb="FFD0D7DE"/></top>
      <bottom style="thin"><color rgb="FFD0D7DE"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="5">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="3" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="center"/></xf>
  </cellXfs>
</styleSheet>"""

    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>"""

    root_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{_xml_escape(safe_sheet)}" sheetId="1" r:id="rId1"/></sheets>'
        '</workbook>'
    )

    workbook_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        zf.writestr("xl/styles.xml", styles_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buf.getvalue()


def _column_number(cell_ref: str) -> int:
    letters = "".join(character for character in cell_ref if character.isalpha())
    value = 0
    for character in letters:
        value = value * 26 + ord(character.upper()) - ord("A") + 1
    return value


def _raw_cell_value(cell: ET.Element, shared_strings: list[str]) -> str | None:
    inline = cell.find("m:is", NS)
    if inline is not None:
        return "".join(inline.itertext())
    value = cell.find("m:v", NS)
    if value is None:
        return None
    if cell.attrib.get("t") == "s":
        return shared_strings[int(value.text or "0")]
    return value.text


def read_xlsx_rows(path, sheet_name: str | None = None) -> list[list[str | None]]:
    """Rows of one worksheet as raw cell text. ``path`` may be a path or a file object; no name = first sheet."""
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        shared_root = ET.fromstring(archive.read("xl/sharedStrings.xml")) if "xl/sharedStrings.xml" in names else None
        shared_strings = ["".join(item.itertext()) for item in shared_root.findall("m:si", NS)] if shared_root is not None else []
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {item.attrib["Id"]: item.attrib["Target"] for item in relationships}
        sheets = workbook.findall("m:sheets/m:sheet", NS)
        sheet = next((item for item in sheets if item.attrib.get("name") == sheet_name), None) if sheet_name else (sheets[0] if sheets else None)
        if sheet is None:
            raise ValueError(f"Workbook does not contain worksheet {sheet_name!r}.")
        target = targets[sheet.attrib[REL_ID]].lstrip("/")
        target = target if target.startswith("xl/") else f"xl/{target}"
        sheet_xml = ET.fromstring(archive.read(target))
        xml_rows = sheet_xml.findall("m:sheetData/m:row", NS)

    rows: list[list[str | None]] = []
    for xml_row in xml_rows:
        values: list[str | None] = []
        for cell in xml_row.findall("m:c", NS):
            column = _column_number(cell.attrib["r"])
            while len(values) < column:
                values.append(None)
            values[column - 1] = _raw_cell_value(cell, shared_strings)
        rows.append(values)
    if not rows:
        raise ValueError(f"Worksheet {sheet_name!r} is empty.")
    return rows

