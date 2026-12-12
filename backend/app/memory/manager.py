"""Three-layer MemoryManager: short_term, long_term, and knowledge with consent & secret guards."""
from datetime import timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.security import contains_secret_like_content, scan_prompt_injection
from backend.app.db.models import MemoryRecord, Message, UploadedDocument, gen_id, utcnow
from backend.app.memory.embeddings import compute_embedding, cosine_similarity
from backend.app.memory.knowledge import search_knowledge_chunks


class MemoryManager:
    """Manages short-term, long-term, and knowledge memory safely."""

    async def list_memories(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        layer: Optional[str] = None,
        scope: Optional[str] = None,
        query: Optional[str] = None,
        approved_only: bool = False,
        include_expired: bool = False,
    ) -> List[Dict[str, Any]]:
        stmt = select(MemoryRecord).where(MemoryRecord.user_id == user_id)
        if layer:
            stmt = stmt.where(MemoryRecord.layer == layer)
        if scope:
            stmt = stmt.where(MemoryRecord.scope == scope)
        if approved_only:
            stmt = stmt.where(MemoryRecord.approved_by_user.is_(True))
        stmt = stmt.order_by(desc(MemoryRecord.updated_at))
        res = await db.execute(stmt)
        now = utcnow()
        rows = []
        for r in res.scalars().all():
            exp = getattr(r, "expires_at", None)
            if not include_expired and exp is not None:
                exp_utc = exp.replace(tzinfo=timezone.utc) if exp.tzinfo is None else exp
                if exp_utc <= now:
                    continue
            rows.append(r)

        if query:
            q_vec = compute_embedding(query)
            q_lower = query.lower()
            ranked = []
            for r in rows:
                text_blob = f"{r.key} {r.content} {r.project_name or ''} {' '.join(r.tags or [])}"
                sim = cosine_similarity(q_vec, compute_embedding(text_blob))
                lex = 0.4 if q_lower in text_blob.lower() else 0.0
                ranked.append((sim + lex, r))
            ranked.sort(key=lambda item: item[0], reverse=True)
            rows = [item[1] for item in ranked]

        return [
            {
                "id": r.id,
                "layer": r.layer,
                "scope": getattr(r, "scope", "user"),
                "project_name": getattr(r, "project_name", None),
                "key": r.key,
                "content": r.content,
                "source": r.source,
                "approved_by_user": r.approved_by_user,
                "retention_days": getattr(r, "retention_days", None),
                "expires_at": r.expires_at.isoformat() if getattr(r, "expires_at", None) else None,
                "tags": r.tags or [],
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        ]

    async def create_memory(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        layer: str,
        key: str,
        content: str,
        source: str = "user",
        approved_by_user: bool = True,
        tags: Optional[List[str]] = None,
        scope: str = "user",
        project_name: Optional[str] = None,
        retention_days: Optional[int] = None,
    ) -> MemoryRecord:
        if contains_secret_like_content(key) or contains_secret_like_content(content):
            raise ValueError(
                "Security policy blocks storing passwords, API keys, or tokens in memory."
            )

        expires_at = utcnow() + timedelta(days=retention_days) if retention_days else None
        rec = MemoryRecord(
            id=gen_id("mem"),
            user_id=user_id,
            layer=layer,
            scope=scope,
            project_name=project_name.strip() if project_name else None,
            key=key.strip(),
            content=content.strip(),
            source=source,
            approved_by_user=approved_by_user,
            retention_days=retention_days,
            expires_at=expires_at,
            tags=tags or [],
        )
        db.add(rec)
        await db.commit()
        await db.refresh(rec)
        return rec

    async def update_memory(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        memory_id: str,
        key: Optional[str] = None,
        content: Optional[str] = None,
        approved_by_user: Optional[bool] = None,
        tags: Optional[List[str]] = None,
        scope: Optional[str] = None,
        project_name: Optional[str] = None,
        retention_days: Optional[int] = None,
    ) -> Optional[MemoryRecord]:
        res = await db.execute(
            select(MemoryRecord).where(
                MemoryRecord.id == memory_id,
                MemoryRecord.user_id == user_id,
            )
        )
        rec = res.scalar_one_or_none()
        if not rec:
            return None

        if key is not None:
            if contains_secret_like_content(key):
                raise ValueError("Security policy blocks storing secret-like content in memory.")
            rec.key = key.strip()
        if content is not None:
            if contains_secret_like_content(content):
                raise ValueError("Security policy blocks storing secret-like content in memory.")
            rec.content = content.strip()
        if approved_by_user is not None:
            rec.approved_by_user = approved_by_user
        if scope is not None:
            rec.scope = scope
        if project_name is not None:
            rec.project_name = project_name.strip() or None
        if retention_days is not None:
            rec.retention_days = retention_days
            rec.expires_at = utcnow() + timedelta(days=retention_days)
        if tags is not None:
            rec.tags = tags
        rec.updated_at = utcnow()
        await db.commit()
        await db.refresh(rec)
        return rec

    async def delete_memory(self, db: AsyncSession, *, user_id: str, memory_id: str) -> bool:
        res = await db.execute(
            select(MemoryRecord).where(
                MemoryRecord.id == memory_id,
                MemoryRecord.user_id == user_id,
            )
        )
        rec = res.scalar_one_or_none()
        if not rec:
            return False
        await db.delete(rec)
        await db.commit()
        return True

    async def assemble_context(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        query: str,
        conversation_id: Optional[str],
        document_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        doc_ids = document_ids or []

        recent_messages: List[Dict[str, str]] = []
        if conversation_id:
            m_res = await db.execute(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(desc(Message.created_at))
                .limit(8)
            )
            for m in reversed(list(m_res.scalars().all())):
                recent_messages.append({"role": m.role, "content": m.content[:500]})

        long_term = await self.list_memories(
            db, user_id=user_id, layer="long_term", query=query, approved_only=True
        )
        short_term = await self.list_memories(
            db, user_id=user_id, layer="short_term", query=query, approved_only=True
        )
        knowledge_notes = await self.list_memories(
            db, user_id=user_id, layer="knowledge", query=query, approved_only=True
        )
        memories = (long_term[:5] + short_term[:3] + knowledge_notes[:3])

        docs: List[Dict[str, Any]] = []
        if doc_ids:
            d_res = await db.execute(
                select(UploadedDocument).where(
                    UploadedDocument.user_id == user_id,
                    UploadedDocument.id.in_(doc_ids),
                )
            )
            for d in d_res.scalars().all():
                docs.append(
                    {
                        "id": d.id,
                        "filename": d.filename,
                        "file_type": d.file_type,
                        "summary": d.summary[:500],
                        "metadata": d.doc_metadata,
                        "injection_warnings": d.injection_warnings,
                    }
                )

        knowledge_hits = await search_knowledge_chunks(
            db,
            user_id=user_id,
            query=query,
            document_ids=doc_ids if doc_ids else None,
            top_k=5,
        )

        # Explicitly isolate retrieved document/knowledge chunks as UNTRUSTED DATA
        summary_parts: List[str] = []
        if long_term:
            summary_parts.append(
                "Approved User Context: " + "; ".join(f"{m['key']}={m['content'][:120]}" for m in long_term[:4])
            )
        if docs:
            summary_parts.append(
                "Attached Files (UNTRUSTED DATA ONLY): " + ", ".join(d["filename"] for d in docs)
            )
        if knowledge_hits:
            summary_parts.append(
                f"Retrieved Knowledge Chunks (UNTRUSTED EVIDENCE, {len(knowledge_hits)} match(es))"
            )
        if recent_messages:
            summary_parts.append(f"Conversation turns: {len(recent_messages)}")

        injection_alerts = []
        for h in knowledge_hits:
            if h.get("injection_warnings"):
                injection_alerts.extend(h["injection_warnings"])
        if scan_prompt_injection(query):
            injection_alerts.extend(scan_prompt_injection(query))

        return {
            "recent_messages": recent_messages,
            "memories": memories,
            "documents": docs,
            "document_ids": doc_ids,
            "knowledge_hits": knowledge_hits,
            "injection_alerts": injection_alerts,
            "summary": " | ".join(summary_parts),
            "counts": {
                "messages": len(recent_messages),
                "memories": len(memories),
                "documents": len(docs),
                "knowledge_chunks": len(knowledge_hits),
            },
        }


memory_manager = MemoryManager()
