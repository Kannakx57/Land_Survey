"""
Export and Action API Endpoints.
Supports CSV download of prioritized parcels, PDF/HTML resurvey reports,
and status updates for resurvey dispatch.
"""

from typing import Optional, List
import io
import csv
from pathlib import Path
import pandas as pd
from pydantic import BaseModel
from fastapi import APIRouter, Query, HTTPException, Response
from fastapi.responses import StreamingResponse
from app.core.config import settings

router = APIRouter(prefix="/export", tags=["Export & Actions"])

class MarkResurveyRequest(BaseModel):
    parcel_ids: List[str]
    new_status: str = "Approved for Resurvey"

@router.get("/csv")
def export_parcels_csv(
    village: Optional[str] = None,
    tehsil: Optional[str] = None,
    metric: str = "gower",
    min_urgency: float = 0.0,
    limit: int = 1000
):
    cache_csv = settings.CACHE_DIR / "precomputed_parcels.csv"
    if not cache_csv.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")

    df = pd.read_csv(cache_csv)
    urgency_col = f"urgency_score_{metric}" if f"urgency_score_{metric}" in df.columns else "urgency_score_gower"

    if village:
        df = df[df["village"] == village]
    if tehsil:
        df = df[df["tehsil"] == tehsil]
    if urgency_col in df.columns:
        df = df[df[urgency_col] >= min_urgency]
        df = df.sort_values(by=urgency_col, ascending=False)

    df_subset = df.head(limit)

    export_cols = [
        "parcel_id", "district", "tehsil", "village", "khasra_no",
        "owner_count", "recorded_area_ha", "measured_area_ha",
        "area_mismatch_pct", "centroid_offset_m", "vertex_displacement_m",
        "years_since_resurvey", "mutation_count", "terrain", "land_use",
        urgency_col, "resurvey_priority_status"
    ]
    available_cols = [c for c in export_cols if c in df_subset.columns]
    output_df = df_subset[available_cols].rename(columns={urgency_col: "resurvey_urgency_score"})

    stream = io.StringIO()
    output_df.to_csv(stream, index=False)
    stream.seek(0)

    filename = f"resurvey_priority_list_{village or 'all'}_{metric}.csv"
    return StreamingResponse(
        iter([stream.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@router.post("/mark-resurvey")
def mark_parcels_for_resurvey(req: MarkResurveyRequest):
    cache_csv = settings.CACHE_DIR / "precomputed_parcels.csv"
    if not cache_csv.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")

    df = pd.read_csv(cache_csv)
    mask = df["parcel_id"].isin(req.parcel_ids)
    updated_count = int(mask.sum())

    if updated_count > 0:
        df.loc[mask, "resurvey_priority_status"] = req.new_status
        df.to_csv(cache_csv, index=False)

    return {
        "success": True,
        "updated_parcels_count": updated_count,
        "new_status": req.new_status
    }
