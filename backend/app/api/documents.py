"""ZENITH Document Intelligence API: deep inspection, table extraction, comparison, OCR check & export."""
import difflib
import json
from pathlib import Path
import re
import shutil
from typing import Any, Dict, List

import docx
import pandas as pd
import pymupdf
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.auth import get_current_user
from backend.app.config import UPLOADS_DIR
from backend.app.core.security import resolve_safe_path
from backend.app.db.models import UploadedDocument, User
from backend.app.db.session import get_db

router = APIRouter(prefix="/api/documents", tags=["Document Intelligence"])


class DocumentCompareRequest(BaseModel):
    doc_id_a: str
    doc_id_b: str


def _extract_tables_and_ocr(doc: UploadedDocument) -> Dict[str, Any]:
    path: Path = resolve_safe_path(doc.storage_path, UPLOADS_DIR)
    ext = f".{doc.file_type.lower().lstrip('.')}"
    tables: List[Dict[str, Any]] = []
    ocr_text_pages: List[str] = []
    has_tesseract = bool(shutil.which("tesseract"))

    if not path.exists():
        return {"tables": [], "ocr_available": has_tesseract, "ocr_excerpt": ""}

    if ext == ".pdf":
        pdf = pymupdf.open(str(path))
        for idx, page in enumerate(pdf, start=1):
            try:
                tf = page.find_tables()
                for t_idx, tbl in enumerate(tf.tables[:4] if tf else []):
                    rows = tbl.extract()
                    if rows:
                        tables.append({"source": f"Page {idx} Table {t_idx + 1}", "rows": rows[:30]})
            except Exception:
                pass
            if not page.get_text("text").strip() and page.get_images() and has_tesseract:
                try:
                    tp = page.get_textpage_ocr()
                    ocr_txt = page.get_text("text", textpage=tp).strip()
                    if ocr_txt:
                        ocr_text_pages.append(f"[OCR Page {idx}]\n{ocr_txt}")
                except Exception:
                    pass
        pdf.close()

    elif ext == ".docx":
        document = docx.Document(str(path))
        for t_idx, tbl in enumerate(document.tables[:8]):
            rows = [[c.text.strip() for c in row.cells] for row in tbl.rows]
            if rows:
                tables.append({"source": f"DOCX Table {t_idx + 1}", "rows": rows[:40]})

    elif ext in (".csv", ".xlsx", ".xls"):
        df = pd.read_csv(path) if ext == ".csv" else pd.read_excel(path)
        header = [str(c) for c in df.columns]
        body = [[("" if pd.isna(v) else str(v)) for v in row] for row in df.head(30).values.tolist()]
        tables.append({"source": doc.filename, "rows": [header] + body})

    return {
        "tables": tables,
        "ocr_available": has_tesseract,
        "ocr_excerpt": "\n\n".join(ocr_text_pages)[:8000],
    }


async def _get_doc(db: AsyncSession, doc_id: str, user_id: str) -> UploadedDocument:
    res = await db.execute(
        select(UploadedDocument).where(
            UploadedDocument.id == doc_id,
            UploadedDocument.user_id == user_id,
        )
    )
    doc = res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/{doc_id}/analyze")
async def analyze_document(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await _get_doc(db, doc_id, current_user.id)
    deep = _extract_tables_and_ocr(doc)
    meta = dict(doc.doc_metadata or {})
    ocr_needed = bool(meta.get("ocr_needed"))
    ocr_status = (
        "tesseract_ready"
        if deep["ocr_available"]
        else ("ocr_required_unavailable" if ocr_needed else "native_text_extracted")
    )
    return {
        "document": {
            "id": doc.id,
            "filename": doc.filename,
            "file_type": doc.file_type,
            "file_size": doc.file_size,
            "summary": doc.summary,
            "metadata": meta,
            "injection_warnings": doc.injection_warnings,
            "uploaded_at": doc.uploaded_at.isoformat() if doc.uploaded_at else None,
        },
        "extracted_text": (deep["ocr_excerpt"] or doc.extracted_text or "")[:15000],
        "tables": deep["tables"],
        "ocr_status": ocr_status,
        "ocr_note": (
            "Scanned image pages detected; Tesseract OCR binary is not installed in this environment. "
            "Configure Tesseract or Gemini Vision for scanned PDF OCR."
            if ocr_needed and not deep["ocr_available"]
            else "Text and structure extracted directly from document."
        ),
    }


@router.post("/compare")
async def compare_documents(
    req: DocumentCompareRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc_a = await _get_doc(db, req.doc_id_a, current_user.id)
    doc_b = await _get_doc(db, req.doc_id_b, current_user.id)

    txt_a = (doc_a.extracted_text or "").strip()
    txt_b = (doc_b.extracted_text or "").strip()
    similarity = round(difflib.SequenceMatcher(None, txt_a[:8000], txt_b[:8000]).ratio() * 100.0, 2)

    terms_a = {w for w in re.findall(r"[A-Za-z0-9_]{4,}", txt_a.lower())}
    terms_b = {w for w in re.findall(r"[A-Za-z0-9_]{4,}", txt_b.lower())}
    shared = sorted(terms_a & terms_b)[:25]
    only_a = sorted(terms_a - terms_b)[:20]
    only_b = sorted(terms_b - terms_a)[:20]

    diff_lines = list(
        difflib.unified_diff(
            txt_a.splitlines()[:80],
            txt_b.splitlines()[:80],
            fromfile=doc_a.filename,
            tofile=doc_b.filename,
            lineterm="",
        )
    )[:60]

    return {
        "doc_a": {"id": doc_a.id, "filename": doc_a.filename, "word_count": (doc_a.doc_metadata or {}).get("word_count", 0)},
        "doc_b": {"id": doc_b.id, "filename": doc_b.filename, "word_count": (doc_b.doc_metadata or {}).get("word_count", 0)},
        "similarity_percent": similarity,
        "shared_terms": shared,
        "unique_to_a": only_a,
        "unique_to_b": only_b,
        "diff_preview": diff_lines,
    }


@router.get("/{doc_id}/export")
async def export_document_report(
    doc_id: str,
    format: str = Query(default="markdown", pattern="^(markdown|json)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    analysis = await analyze_document(doc_id=doc_id, current_user=current_user, db=db)
    doc_meta = analysis["document"]
    if format == "json":
        return Response(
            content=json.dumps(analysis, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{Path(doc_meta["filename"]).stem}_analysis.json"'},
        )

    lines = [
        f"# ZENITH Document Intelligence Report: {doc_meta['filename']}",
        "",
        f"- **Type:** {doc_meta['file_type'].upper()}",
        f"- **OCR Status:** {analysis['ocr_status']} ({analysis['ocr_note']})",
        f"- **Prompt-Injection Warnings:** {len(doc_meta.get('injection_warnings') or [])}",
        "",
        "## Summary",
        doc_meta.get("summary") or "",
        "",
        f"## Extracted Tables ({len(analysis['tables'])})",
    ]
    for tbl in analysis["tables"][:5]:
        lines.append(f"### {tbl['source']}")
        for row in tbl["rows"][:15]:
            lines.append("| " + " | ".join(str(c) for c in row) + " |")
        lines.append("")
    lines.extend(["## Extracted Content Excerpt", "```text", analysis["extracted_text"][:5000], "```"])
    return Response(
        content="\n".join(lines),
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{Path(doc_meta["filename"]).stem}_report.md"'},
    )
