"""DataAgent: real pandas/numpy analysis on CSV/Excel/JSON plus structured chart specs."""
import json
from pathlib import Path
import re
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sqlalchemy import select

from backend.app.agents.base import AgentStepInput, BaseSpecializedAgent
from backend.app.config import UPLOADS_DIR
from backend.app.core.security import resolve_safe_path
from backend.app.db.models import UploadedDocument
from backend.app.db.session import AsyncSessionLocal


class DataAgent(BaseSpecializedAgent):
    name = "DataAgent"
    system_role = (
        "You are the ZENITH DataAgent. Analyze CSV, Excel, and JSON datasets accurately using "
        "verified calculations, detect trends, and emit structured chart specs."
    )
    capabilities = ["dataset_profiling", "descriptive_statistics", "anomaly_detection", "chart_generation"]
    allowed_tools = ["file_processor", "data_analyzer", "postgres_query"]
    permission_level = "READ"

    async def run(self, ctx: AgentStepInput) -> Dict[str, Any]:
        doc_ids = ctx.document_ids or []
        datasets: List[Dict[str, Any]] = []
        charts: List[Dict[str, Any]] = []

        if doc_ids:
            async with AsyncSessionLocal() as db:
                res = await db.execute(
                    select(UploadedDocument).where(
                        UploadedDocument.user_id == ctx.task.user_id,
                        UploadedDocument.id.in_(doc_ids),
                    )
                )
                docs = list(res.scalars().all())
                for doc in docs:
                    analysis = self._analyze_uploaded_dataframe(doc)
                    if analysis:
                        datasets.append(analysis)
                        if analysis.get("chart"):
                            charts.append(analysis["chart"])

        # Fallback: compute deterministic numeric summary if goal contains inline numbers
        inline_stats = self._analyze_inline_numbers(ctx.task.goal) if not datasets else None

        if not datasets and not inline_stats and ctx.step.selected_tools:
            # Let base run_selected_tools handle missing file errors cleanly
            return await super().run(ctx)

        summary_parts = []
        for ds in datasets:
            summary_parts.append(ds["summary"])
        if inline_stats:
            summary_parts.append(inline_stats["summary"])

        fallback_text = (
            f"[DataAgent] " + " | ".join(summary_parts)
            if summary_parts
            else f"[DataAgent] Inspected analytical request '{ctx.task.goal[:100]}'."
        )

        # If live LLM configured, enrich narrative with exact computed metrics (never fabricate numbers)
        tool_obs = datasets if datasets else ([inline_stats] if inline_stats else [])
        synthesized = await super().synthesize(ctx, tool_obs)
        if not synthesized.get("live_api"):
            synthesized["summary"] = fallback_text
        synthesized["datasets"] = datasets
        synthesized["inline_stats"] = inline_stats
        synthesized["charts"] = charts
        synthesized["evidence"] = summary_parts
        return synthesized

    def _analyze_uploaded_dataframe(self, doc: UploadedDocument) -> Dict[str, Any] | None:
        ext = f".{doc.file_type.lower().lstrip('.')}"
        if ext not in (".csv", ".xlsx", ".xls", ".json"):
            return None
        path: Path = resolve_safe_path(doc.storage_path, UPLOADS_DIR)
        if not path.exists():
            return None

        if ext == ".csv":
            df = pd.read_csv(path)
        elif ext in (".xlsx", ".xls"):
            df = pd.read_excel(path)
        else:
            raw = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            df = pd.DataFrame(raw if isinstance(raw, list) else [raw])

        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        metrics: Dict[str, Dict[str, float]] = {}
        for col in numeric_cols[:6]:
            series = df[col].dropna()
            if not series.empty:
                metrics[str(col)] = {
                    "count": int(series.count()),
                    "sum": round(float(series.sum()), 4),
                    "mean": round(float(series.mean()), 4),
                    "min": round(float(series.min()), 4),
                    "max": round(float(series.max()), 4),
                    "trend_delta": round(float(series.iloc[-1] - series.iloc[0]), 4) if len(series) > 1 else 0.0,
                }

        chart = None
        if numeric_cols:
            first_num = numeric_cols[0]
            label_cols = [c for c in df.columns if c not in numeric_cols]
            labels = (
                df[label_cols[0]].astype(str).head(20).tolist()
                if label_cols
                else [f"Row {i + 1}" for i in range(min(len(df), 20))]
            )
            values = [
                round(float(v), 4) if pd.notna(v) else 0.0
                for v in df[first_num].head(20).tolist()
            ]
            chart = {
                "type": "bar",
                "title": f"{doc.filename}: {first_num}",
                "labels": labels,
                "series_name": str(first_num),
                "values": values,
            }

        metric_summary = "; ".join(
            f"{col}: mean={m['mean']}, sum={m['sum']}, delta={m['trend_delta']}"
            for col, m in metrics.items()
        )
        return {
            "ok": True,
            "document_id": doc.id,
            "filename": doc.filename,
            "rows": int(df.shape[0]),
            "columns": [str(c) for c in df.columns],
            "metrics": metrics,
            "chart": chart,
            "summary": (
                f"Analyzed {doc.filename} ({df.shape[0]} rows x {df.shape[1]} cols). "
                + (metric_summary or "No numeric columns found.")
            ),
        }

    @staticmethod
    def _analyze_inline_numbers(text: str) -> Dict[str, Any] | None:
        nums = [float(x) for x in re.findall(r"(?<![A-Za-z_])-?\d+(?:\.\d+)?(?![A-Za-z_])", text)]
        if len(nums) < 2:
            return None
        arr = np.array(nums, dtype=float)
        return {
            "ok": True,
            "values": nums,
            "count": len(nums),
            "sum": round(float(arr.sum()), 4),
            "mean": round(float(arr.mean()), 4),
            "min": round(float(arr.min()), 4),
            "max": round(float(arr.max()), 4),
            "summary": f"Computed stats over {len(nums)} numeric value(s): sum={round(float(arr.sum()), 4)}, mean={round(float(arr.mean()), 4)}, min={round(float(arr.min()), 4)}, max={round(float(arr.max()), 4)}.",
        }
