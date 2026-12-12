"""ZENITH Data Lab API: profiling, quality scoring, anomaly detection, non-destructive cleaning & export."""
import io
import json
from pathlib import Path
from typing import Any, Dict, List, Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.auth import get_current_user
from backend.app.config import UPLOADS_DIR
from backend.app.core.security import resolve_safe_path
from backend.app.db.models import UploadedDocument, User, gen_id
from backend.app.db.session import get_db
from backend.app.memory.documents import extract_document_content
from backend.app.memory.knowledge import index_document_chunks

router = APIRouter(prefix="/api/datalab", tags=["Data Lab"])


class DataCleanRequest(BaseModel):
    drop_duplicates: bool = True
    fill_missing: Literal["none", "mean", "median", "zero", "drop_rows"] = "median"
    trim_whitespace: bool = True
    save_as_new_document: bool = False


def _load_user_dataframe(doc: UploadedDocument) -> pd.DataFrame:
    ext = f".{doc.file_type.lower().lstrip('.')}"
    if ext not in (".csv", ".xlsx", ".xls", ".json"):
        raise HTTPException(
            status_code=400,
            detail=f"File '{doc.filename}' ({doc.file_type}) is not a tabular dataset (.csv, .xlsx, .xls, .json).",
        )
    path: Path = resolve_safe_path(doc.storage_path, UPLOADS_DIR)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Uploaded dataset file is missing from storage.")
    try:
        if ext == ".csv":
            return pd.read_csv(path)
        if ext in (".xlsx", ".xls"):
            return pd.read_excel(path)
        raw = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        if isinstance(raw, list):
            return pd.DataFrame(raw)
        if isinstance(raw, dict):
            return pd.DataFrame([raw] if not any(isinstance(v, list) for v in raw.values()) else next(v for v in raw.values() if isinstance(v, list)))
        return pd.DataFrame([{"value": raw}])
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse tabular dataset: {exc}")


def _safe_val(val: Any) -> Any:
    if pd.isna(val):
        return None
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating,)):
        v = float(val)
        return round(v, 4) if np.isfinite(v) else None
    if isinstance(val, (pd.Timestamp,)):
        return val.isoformat()
    return val if isinstance(val, (str, int, float, bool)) else str(val)


def profile_dataframe(df: pd.DataFrame, doc: UploadedDocument) -> Dict[str, Any]:
    rows_count = int(df.shape[0])
    cols_count = int(df.shape[1])
    total_cells = max(1, rows_count * cols_count)
    total_missing = int(df.isna().sum().sum())
    duplicate_mask = df.duplicated()
    duplicate_rows = int(duplicate_mask.sum())

    columns_profile: List[Dict[str, Any]] = []
    anomalies: List[Dict[str, Any]] = []
    charts: List[Dict[str, Any]] = []

    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    for col in df.columns:
        s = df[col]
        null_cnt = int(s.isna().sum())
        non_null = s.dropna()
        col_info: Dict[str, Any] = {
            "name": str(col),
            "dtype": str(s.dtype),
            "non_null_count": int(non_null.count()),
            "null_count": null_cnt,
            "null_pct": round((null_cnt / max(rows_count, 1)) * 100.0, 2),
            "unique_count": int(non_null.nunique()),
            "is_numeric": col in numeric_cols,
        }
        if col in numeric_cols and not non_null.empty:
            arr = non_null.astype(float)
            mean_val = float(arr.mean())
            std_val = float(arr.std(ddof=0)) if len(arr) > 1 else 0.0
            q25 = float(arr.quantile(0.25))
            q75 = float(arr.quantile(0.75))
            iqr = q75 - q25
            col_info["stats"] = {
                "mean": round(mean_val, 4),
                "median": round(float(arr.median()), 4),
                "std": round(std_val, 4),
                "min": round(float(arr.min()), 4),
                "max": round(float(arr.max()), 4),
                "q25": round(q25, 4),
                "q75": round(q75, 4),
            }
            # Z-score & IQR anomaly detection
            if std_val > 0 or iqr > 0:
                lower = q25 - 1.5 * iqr
                upper = q75 + 1.5 * iqr
                for idx_val, raw_num in non_null.items():
                    v = float(raw_num)
                    z = abs(v - mean_val) / std_val if std_val > 0 else 0.0
                    if z >= 2.5 or (iqr > 0 and (v < lower or v > upper)):
                        anomalies.append(
                            {
                                "row_index": int(idx_val) if isinstance(idx_val, (int, np.integer)) else str(idx_val),
                                "column": str(col),
                                "value": round(v, 4),
                                "z_score": round(z, 2),
                                "reason": "Z-score >= 2.5" if z >= 2.5 else "Outside 1.5x IQR",
                            }
                        )
        else:
            top_vals = non_null.astype(str).value_counts().head(3).to_dict()
            col_info["top_values"] = [{"value": str(k), "count": int(v)} for k, v in top_vals.items()]
        columns_profile.append(col_info)

    # Charts for up to 2 numeric columns
    label_cols = [c for c in df.columns if c not in numeric_cols]
    labels = (
        [_safe_val(v) for v in df[label_cols[0]].head(20).tolist()]
        if label_cols
        else [f"Row {i + 1}" for i in range(min(rows_count, 20))]
    )
    for num_col in numeric_cols[:2]:
        vals = [round(float(v), 4) if pd.notna(v) else 0.0 for v in df[num_col].head(20).tolist()]
        charts.append(
            {
                "type": "bar",
                "title": f"{doc.filename}: {num_col}",
                "labels": [str(lb) for lb in labels],
                "series_name": str(num_col),
                "values": vals,
            }
        )

    missing_ratio = total_missing / total_cells
    dup_ratio = duplicate_rows / max(rows_count, 1)
    anom_ratio = min(len(anomalies), rows_count) / max(rows_count, 1)
    quality_score = round(max(0.0, 100.0 - (missing_ratio * 45.0) - (dup_ratio * 35.0) - (anom_ratio * 20.0)), 1)

    preview_rows = [
        {str(k): _safe_val(v) for k, v in row.items()}
        for row in df.head(25).to_dict(orient="records")
    ]
    return {
        "document": {
            "id": doc.id,
            "filename": doc.filename,
            "file_type": doc.file_type,
            "rows": rows_count,
            "columns": cols_count,
        },
        "quality_score": quality_score,
        "missing_values_total": total_missing,
        "duplicate_rows": duplicate_rows,
        "anomaly_count": len(anomalies),
        "anomalies": anomalies[:40],
        "columns_profile": columns_profile,
        "preview_rows": preview_rows,
        "charts": charts,
        "original_immutable": True,
    }


async def _get_user_doc(db: AsyncSession, doc_id: str, user_id: str) -> UploadedDocument:
    res = await db.execute(
        select(UploadedDocument).where(
            UploadedDocument.id == doc_id,
            UploadedDocument.user_id == user_id,
        )
    )
    doc = res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Dataset document not found")
    return doc


@router.get("/profile/{doc_id}")
async def profile_dataset(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await _get_user_doc(db, doc_id, current_user.id)
    df = _load_user_dataframe(doc)
    return profile_dataframe(df, doc)


@router.post("/clean/{doc_id}")
async def clean_dataset_copy(
    doc_id: str,
    req: DataCleanRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Produces a cleaned dataset copy without ever altering the original uploaded file."""
    doc = await _get_user_doc(db, doc_id, current_user.id)
    df = _load_user_dataframe(doc).copy()
    before = profile_dataframe(df, doc)

    if req.trim_whitespace:
        obj_cols = df.select_dtypes(include=["object", "string"]).columns
        for col in obj_cols:
            df[col] = df[col].map(lambda x: x.strip() if isinstance(x, str) else x)

    if req.drop_duplicates:
        df = df.drop_duplicates().reset_index(drop=True)

    if req.fill_missing == "drop_rows":
        df = df.dropna().reset_index(drop=True)
    elif req.fill_missing in ("mean", "median", "zero"):
        num_cols = df.select_dtypes(include=[np.number]).columns
        for col in num_cols:
            if req.fill_missing == "mean":
                fill_val = float(df[col].mean()) if not df[col].dropna().empty else 0.0
            elif req.fill_missing == "median":
                fill_val = float(df[col].median()) if not df[col].dropna().empty else 0.0
            else:
                fill_val = 0.0
            df[col] = df[col].fillna(fill_val)

    cleaned_csv = df.to_csv(index=False)
    after = profile_dataframe(df, doc)

    saved_doc = None
    if req.save_as_new_document:
        new_id = gen_id("doc")
        stem = Path(doc.filename).stem
        new_filename = f"{stem}_cleaned.csv"
        stored_rel = f"{current_user.id}/{new_id}_{new_filename}"
        dest = resolve_safe_path(stored_rel, UPLOADS_DIR)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(cleaned_csv, encoding="utf-8")
        extracted_text, summary, meta = extract_document_content(dest)
        new_doc = UploadedDocument(
            id=new_id,
            user_id=current_user.id,
            filename=new_filename,
            file_type="csv",
            file_size=len(cleaned_csv.encode("utf-8")),
            storage_path=stored_rel,
            extracted_text=extracted_text,
            summary=summary,
            doc_metadata=meta,
            injection_warnings=[],
        )
        db.add(new_doc)
        await db.flush()
        await index_document_chunks(db, document=new_doc, extracted_text=extracted_text)
        await db.commit()
        saved_doc = {"id": new_doc.id, "filename": new_doc.filename}

    return {
        "original_immutable": True,
        "before": {
            "rows": before["document"]["rows"],
            "missing_values_total": before["missing_values_total"],
            "duplicate_rows": before["duplicate_rows"],
            "quality_score": before["quality_score"],
        },
        "after": after,
        "cleaned_csv": cleaned_csv[:50000],
        "saved_document": saved_doc,
    }


@router.get("/export/{doc_id}")
async def export_dataset_report(
    doc_id: str,
    format: str = Query(default="markdown", pattern="^(markdown|json|csv)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await _get_user_doc(db, doc_id, current_user.id)
    df = _load_user_dataframe(doc)
    prof = profile_dataframe(df, doc)
    if format == "json":
        return Response(
            content=json.dumps(prof, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{Path(doc.filename).stem}_profile.json"'},
        )
    if format == "csv":
        return Response(
            content=df.to_csv(index=False),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{Path(doc.filename).stem}_export.csv"'},
        )

    lines = [
        f"# ZENITH Data Lab Report: {doc.filename}",
        "",
        f"- **Rows / Columns:** {prof['document']['rows']} x {prof['document']['columns']}",
        f"- **Data Quality Score:** {prof['quality_score']} / 100",
        f"- **Missing Values:** {prof['missing_values_total']}",
        f"- **Duplicate Rows:** {prof['duplicate_rows']}",
        f"- **Anomalies Detected:** {prof['anomaly_count']}",
        "",
        "## Column Profiles",
    ]
    for col in prof["columns_profile"]:
        stat_txt = (
            f"mean={col['stats']['mean']}, min={col['stats']['min']}, max={col['stats']['max']}"
            if col.get("stats")
            else f"unique={col['unique_count']}"
        )
        lines.append(
            f"- **{col['name']}** (`{col['dtype']}`): nulls={col['null_count']} ({col['null_pct']}%), {stat_txt}"
        )
    if prof["anomalies"]:
        lines.extend(["", "## Top Anomalies"])
        for a in prof["anomalies"][:15]:
            lines.append(f"- Row {a['row_index']} · `{a['column']}` = {a['value']} ({a['reason']}, z={a['z_score']})")
    return Response(
        content="\n".join(lines),
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{Path(doc.filename).stem}_report.md"'},
    )
