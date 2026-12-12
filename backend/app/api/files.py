"""File upload, document parsing, prompt-injection scanning, and knowledge indexing endpoints."""
from pathlib import Path
import re
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.auth import get_current_user
from backend.app.config import UPLOADS_DIR, settings
from backend.app.core.security import resolve_safe_path, scan_prompt_injection
from backend.app.db.models import UploadedDocument, User, gen_id
from backend.app.db.session import get_db
from backend.app.memory.documents import SUPPORTED_EXTENSIONS, extract_document_content
from backend.app.memory.knowledge import index_document_chunks


router = APIRouter(prefix="/api/files", tags=["Files & Documents"])


def _safe_filename(name: str) -> str:
    base = Path(name).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:120] or "upload.txt"


@router.post("/upload", status_code=201)
async def upload_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    safe_name = _safe_filename(file.filename or "document.txt")
    ext = Path(safe_name).suffix.lower() or ".txt"
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file extension '{ext}'. Supported: {sorted(SUPPORTED_EXTENSIONS)}",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty (0 bytes).")
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds MAX_UPLOAD_SIZE_MB ({settings.max_upload_size_mb} MB).",
        )

    doc_id = gen_id("doc")
    stored_rel = f"{current_user.id}/{doc_id}_{safe_name}"
    dest = resolve_safe_path(stored_rel, UPLOADS_DIR)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw_bytes)

    try:
        extracted_text, summary, metadata = extract_document_content(dest)
    except Exception as exc:
        try:
            dest.unlink(missing_ok=True)
        except OSError:
            pass
        raise HTTPException(
            status_code=400,
            detail=f"Could not parse '{safe_name}' ({ext}): {exc}",
        )
    warnings = scan_prompt_injection(extracted_text)

    doc = UploadedDocument(
        id=doc_id,
        user_id=current_user.id,
        filename=safe_name,
        file_type=ext.lstrip("."),
        file_size=len(raw_bytes),
        storage_path=stored_rel,
        extracted_text=extracted_text,
        summary=summary,
        doc_metadata=metadata,
        injection_warnings=warnings,
    )
    db.add(doc)
    await db.flush()

    chunks_indexed = await index_document_chunks(
        db, document=doc, extracted_text=extracted_text
    )
    await db.commit()

    return {
        "document": {
            "id": doc.id,
            "filename": doc.filename,
            "file_type": doc.file_type,
            "file_size": doc.file_size,
            "summary": doc.summary,
            "metadata": doc.doc_metadata,
            "injection_warnings": doc.injection_warnings,
            "chunks_indexed": chunks_indexed,
            "uploaded_at": doc.uploaded_at.isoformat() if doc.uploaded_at else None,
        }
    }


@router.get("")
async def list_files(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(UploadedDocument)
        .where(UploadedDocument.user_id == current_user.id)
        .order_by(desc(UploadedDocument.uploaded_at))
    )
    docs = res.scalars().all()
    return {
        "files": [
            {
                "id": d.id,
                "filename": d.filename,
                "file_type": d.file_type,
                "file_size": d.file_size,
                "summary": d.summary,
                "metadata": d.doc_metadata,
                "injection_warnings": d.injection_warnings,
                "uploaded_at": d.uploaded_at.isoformat() if d.uploaded_at else None,
            }
            for d in docs
        ]
    }


@router.get("/{doc_id}")
async def get_file_details(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(UploadedDocument).where(
            UploadedDocument.id == doc_id,
            UploadedDocument.user_id == current_user.id,
        )
    )
    doc = res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return {
        "id": doc.id,
        "filename": doc.filename,
        "file_type": doc.file_type,
        "file_size": doc.file_size,
        "summary": doc.summary,
        "extracted_text": doc.extracted_text[:12000],
        "metadata": doc.doc_metadata,
        "injection_warnings": doc.injection_warnings,
        "uploaded_at": doc.uploaded_at.isoformat() if doc.uploaded_at else None,
    }


@router.delete("/{doc_id}")
async def delete_file(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(UploadedDocument).where(
            UploadedDocument.id == doc_id,
            UploadedDocument.user_id == current_user.id,
        )
    )
    doc = res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        path = resolve_safe_path(doc.storage_path, UPLOADS_DIR)
        if path.exists():
            path.unlink()
    except Exception:
        pass

    await db.delete(doc)
    await db.commit()
    return {"deleted": True, "id": doc_id}
