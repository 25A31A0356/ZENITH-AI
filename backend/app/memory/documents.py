"""Document extraction (PDF, DOCX, CSV, XLSX, JSON, TXT/MD), chunking, and injection checks."""
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Tuple

import docx
import openpyxl
import pandas as pd
import pymupdf

from backend.app.core.security import scan_prompt_injection


SUPPORTED_EXTENSIONS = {
    ".pdf", ".docx", ".csv", ".xlsx", ".xls", ".json", ".txt", ".md", ".py", ".ts", ".tsx",
    ".png", ".jpg", ".jpeg", ".webp",
}


def extract_document_content(file_path: Path) -> Tuple[str, str, Dict[str, Any]]:
    """Extracts text, concise summary, and structured metadata from uploaded files."""
    ext = file_path.suffix.lower()
    metadata: Dict[str, Any] = {"extension": ext}
    text = ""

    if ext == ".pdf":
        with pymupdf.open(stream=file_path.read_bytes(), filetype="pdf") as doc:
            pages = []
            scanned_pages = []
            tables_detected = 0
            for idx, page in enumerate(doc, start=1):
                page_txt = page.get_text("text").strip()
                if not page_txt and page.get_images():
                    scanned_pages.append(idx)
                try:
                    tf = page.find_tables()
                    if tf and tf.tables:
                        tables_detected += len(tf.tables)
                except Exception:
                    pass
                pages.append(f"[Page {idx}]\n{page_txt}")
            metadata["page_count"] = len(doc)
            metadata["scanned_image_pages"] = scanned_pages
            metadata["tables_detected"] = tables_detected
            metadata["ocr_needed"] = len(scanned_pages) > 0
        text = "\n\n".join(pages).strip()
        if not text and scanned_pages:
            text = f"Image-only scanned PDF ({metadata['page_count']} page(s)). Configure Tesseract OCR or Gemini Vision for optical text extraction."

    elif ext in (".png", ".jpg", ".jpeg", ".webp"):
        pix = pymupdf.Pixmap(file_path.read_bytes())
        metadata["width"] = int(pix.width)
        metadata["height"] = int(pix.height)
        metadata["is_image"] = True
        text = f"Image asset '{file_path.name}' ({metadata['width']}x{metadata['height']} px, {ext.lstrip('.').upper()})."

    elif ext == ".docx":
        document = docx.Document(str(file_path))
        paras = [p.text.strip() for p in document.paragraphs if p.text.strip()]
        table_rows = []
        for tbl in document.tables:
            for row in tbl.rows:
                vals = [c.text.strip() for c in row.cells]
                if any(vals):
                    table_rows.append(" | ".join(vals))
        metadata["paragraph_count"] = len(paras)
        metadata["table_rows"] = len(table_rows)
        text = "\n".join(paras + (["", "[Tables]"] + table_rows if table_rows else [])).strip()

    elif ext == ".csv":
        df = pd.read_csv(file_path)
        metadata["rows"] = int(df.shape[0])
        metadata["columns"] = [str(c) for c in df.columns]
        numeric_cols = df.select_dtypes(include="number").columns.tolist()
        metadata["numeric_columns"] = [str(c) for c in numeric_cols]
        preview = df.head(50).to_csv(index=False)
        stats = df.describe(include="all").astype(object).fillna("").to_string() if not df.empty else "Empty CSV"
        text = f"CSV Columns: {', '.join(metadata['columns'])}\nRows: {metadata['rows']}\n\n[Statistics]\n{stats}\n\n[Sample Rows]\n{preview}"

    elif ext in (".xlsx", ".xls"):
        wb = openpyxl.load_workbook(file_path, data_only=True, read_only=True)
        sheet_names = list(wb.sheetnames)
        wb.close()
        parts = []
        sheet_stats: Dict[str, Any] = {}
        for name in sheet_names[:5]:
            df = pd.read_excel(file_path, sheet_name=name)
            sheet_stats[name] = {
                "rows": int(df.shape[0]),
                "columns": [str(c) for c in df.columns],
            }
            parts.append(f"[Sheet: {name}]\n{df.head(40).to_string(index=False)}")
        metadata["sheets"] = sheet_stats
        text = "\n\n".join(parts).strip()

    elif ext == ".json":
        raw = file_path.read_text(encoding="utf-8", errors="replace")
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                metadata["record_count"] = len(parsed)
                metadata["root_type"] = "array"
            elif isinstance(parsed, dict):
                metadata["keys"] = list(parsed.keys())[:30]
                metadata["root_type"] = "object"
            text = json.dumps(parsed, indent=2)[:100000]
        except Exception:
            text = raw[:100000]

    else:
        text = file_path.read_text(encoding="utf-8", errors="replace")[:100000]

    clean_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    summary = " ".join(clean_lines[:5])[:500] if clean_lines else "No extractable text found."
    metadata["char_count"] = len(text)
    metadata["word_count"] = len(re.findall(r"\S+", text))
    metadata["injection_warnings_count"] = len(scan_prompt_injection(text))
    return text, summary, metadata


def chunk_text(text: str, max_chars: int = 750, overlap: int = 100) -> List[str]:
    """Splits document text into overlapping semantic chunks."""
    clean = text.strip()
    if not clean:
        return []
    if len(clean) <= max_chars:
        return [clean]

    chunks: List[str] = []
    start = 0
    step = max(100, max_chars - overlap)
    while start < len(clean):
        end = min(len(clean), start + max_chars)
        slice_txt = clean[start:end].strip()
        if slice_txt:
            chunks.append(slice_txt)
        if end >= len(clean):
            break
        start += step
    return chunks
