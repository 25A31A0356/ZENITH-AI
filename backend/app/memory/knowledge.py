"""Document indexing and semantic knowledge retrieval (pgvector on Postgres + cosine fallback)."""
import re
from typing import Any, Dict, List, Optional
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import settings
from backend.app.core.security import scan_prompt_injection
from backend.app.db.models import KnowledgeChunk, UploadedDocument, gen_id
from backend.app.memory.documents import chunk_text
from backend.app.memory.embeddings import compute_embedding, cosine_similarity


async def index_document_chunks(
    db: AsyncSession,
    *,
    document: UploadedDocument,
    extracted_text: str,
) -> int:
    """Chunks document text, computes embeddings, and stores KnowledgeChunk rows."""
    chunks = chunk_text(extracted_text)
    is_pg = "postgresql" in settings.database_url

    for idx, content in enumerate(chunks):
        emb = compute_embedding(content)
        chk = KnowledgeChunk(
            id=gen_id("chk"),
            document_id=document.id,
            user_id=document.user_id,
            chunk_index=idx,
            content=content,
            embedding_vector=emb,
            token_count=len(re.findall(r"\S+", content)),
        )
        db.add(chk)
        await db.flush()

        if is_pg:
            try:
                vec_str = "[" + ",".join(str(x) for x in emb) + "]"
                await db.execute(
                    text("UPDATE knowledge_chunks SET embedding_pg = CAST(:v AS vector) WHERE id = :cid"),
                    {"v": vec_str, "cid": chk.id},
                )
            except Exception:
                # Safe fallback if migration 0002 hasn't been applied on Postgres
                pass

    return len(chunks)


async def search_knowledge_chunks(
    db: AsyncSession,
    *,
    user_id: str,
    query: str,
    document_ids: Optional[List[str]] = None,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Performs hybrid semantic + lexical search across user's indexed knowledge chunks."""
    q_vec = compute_embedding(query)
    q_terms = {t for t in re.findall(r"[a-z0-9_]+", query.lower()) if len(t) >= 2}

    doc_map_res = await db.execute(
        select(UploadedDocument).where(UploadedDocument.user_id == user_id)
    )
    doc_by_id = {d.id: d for d in doc_map_res.scalars().all()}

    is_pg = "postgresql" in settings.database_url
    if is_pg:
        try:
            vec_str = "[" + ",".join(str(x) for x in q_vec) + "]"
            sql = (
                "SELECT id, document_id, chunk_index, content, "
                "1 - (embedding_pg <=> CAST(:qv AS vector)) AS sim "
                "FROM knowledge_chunks "
                "WHERE user_id = :uid AND embedding_pg IS NOT NULL "
            )
            params: Dict[str, Any] = {"qv": vec_str, "uid": user_id, "lim": max(1, min(top_k, 20))}
            if document_ids:
                sql += "AND document_id = ANY(:dids) "
                params["dids"] = document_ids
            sql += "ORDER BY embedding_pg <=> CAST(:qv AS vector) ASC LIMIT :lim"
            pg_res = await db.execute(text(sql), params)
            pg_rows = pg_res.mappings().all()
            if pg_rows:
                return [
                    {
                        "chunk_id": r["id"],
                        "document_id": r["document_id"],
                        "filename": doc_by_id.get(r["document_id"]).filename if r["document_id"] in doc_by_id else "unknown",
                        "chunk_index": r["chunk_index"],
                        "score": round(float(r["sim"]), 4),
                        "content": r["content"],
                        "untrusted_data": True,
                        "injection_warnings": scan_prompt_injection(r["content"]),
                    }
                    for r in pg_rows
                ]
        except Exception:
            pass

    stmt = select(KnowledgeChunk).where(KnowledgeChunk.user_id == user_id)
    if document_ids:
        stmt = stmt.where(KnowledgeChunk.document_id.in_(document_ids))
    res = await db.execute(stmt)
    chunks = list(res.scalars().all())

    scored: List[tuple[float, KnowledgeChunk]] = []
    for chk in chunks:
        sem_score = cosine_similarity(q_vec, chk.embedding_vector or [])
        c_lower = chk.content.lower()
        lexical_hits = sum(1 for t in q_terms if t in c_lower)
        lexical_score = (lexical_hits / len(q_terms)) if q_terms else 0.0
        combined = (0.65 * sem_score) + (0.35 * lexical_score)
        if combined > 0.01 or document_ids:
            scored.append((combined, chk))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    results: List[Dict[str, Any]] = []
    for score, chk in scored[: max(1, min(top_k, 20))]:
        doc = doc_by_id.get(chk.document_id)
        results.append(
            {
                "chunk_id": chk.id,
                "document_id": chk.document_id,
                "filename": doc.filename if doc else "unknown",
                "chunk_index": chk.chunk_index,
                "score": round(float(score), 4),
                "content": chk.content,
                "untrusted_data": True,
                "injection_warnings": scan_prompt_injection(chk.content),
            }
        )
    return results
