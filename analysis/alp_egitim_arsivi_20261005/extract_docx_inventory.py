from __future__ import annotations

import json
import zipfile
from pathlib import Path

from docx import Document


ROOT = Path(__file__).parent / "Alp e Gönderilecek Dosyalar"
OUT = Path(__file__).parent / "extracted"
OUT.mkdir(exist_ok=True)


def docx_metadata(path: Path) -> dict:
    doc = Document(path)
    paragraphs = []
    for index, paragraph in enumerate(doc.paragraphs, start=1):
        text = " ".join(paragraph.text.split())
        if text:
            paragraphs.append({"index": index, "style": paragraph.style.name, "text": text})

    tables = []
    for table_index, table in enumerate(doc.tables, start=1):
        rows = []
        for row in table.rows:
            rows.append([" ".join(cell.text.split()) for cell in row.cells])
        tables.append({"index": table_index, "rows": rows})

    with zipfile.ZipFile(path) as archive:
        media = [name for name in archive.namelist() if name.startswith("word/media/")]
        comments = [name for name in archive.namelist() if "comments" in name]

    props = doc.core_properties
    return {
        "file": path.name,
        "size": path.stat().st_size,
        "title": props.title,
        "subject": props.subject,
        "author": props.author,
        "last_modified_by": props.last_modified_by,
        "created": props.created.isoformat() if props.created else None,
        "modified": props.modified.isoformat() if props.modified else None,
        "paragraph_count": len(paragraphs),
        "table_count": len(tables),
        "inline_shape_count": len(doc.inline_shapes),
        "embedded_media": media,
        "comment_parts": comments,
        "paragraphs": paragraphs,
        "tables": tables,
    }


records = []
for path in sorted(ROOT.glob("*.docx")):
    record = docx_metadata(path)
    records.append(record)
    text_lines = [f"# {record['file']}", "", "## PARAGRAPHS"]
    text_lines.extend(
        f"P{item['index']:03d} [{item['style']}] {item['text']}" for item in record["paragraphs"]
    )
    for table in record["tables"]:
        text_lines.extend(["", f"## TABLE {table['index']}"])
        text_lines.extend(" | ".join(row) for row in table["rows"])
    (OUT / f"{path.stem}.txt").write_text("\n".join(text_lines), encoding="utf-8")

(OUT / "docx_inventory.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps([{key: value for key, value in record.items() if key not in {"paragraphs", "tables"}} for record in records], ensure_ascii=False, indent=2))
