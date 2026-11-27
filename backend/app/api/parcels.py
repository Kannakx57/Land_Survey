"""
Parcels API Endpoints.
Provides filtering, searching, pagination, geographic centroid lookup,
dual-boundary GeoJSON polygons, and k-nearest similar parcel discovery.
"""

from typing import Optional, List
import json
from pathlib import Path
import pandas as pd
import numpy as np
from fastapi import APIRouter, Query, HTTPException
from app.core.config import settings

router = APIRouter(prefix="/parcels", tags=["Parcels"])

def get_cached_df() -> pd.DataFrame:
    cache_csv = settings.CACHE_DIR / "precomputed_parcels.csv"
    if cache_csv.exists():
        return pd.read_csv(cache_csv)
    elif settings.DEFAULT_CSV_PATH.exists():
        return pd.read_csv(settings.DEFAULT_CSV_PATH)
    else:
        raise HTTPException(status_code=500, detail="Data has not been seeded yet. Run seed_data.py first.")

@router.get("/")
def list_parcels(
    district: Optional[str] = None,
    tehsil: Optional[str] = None,
    village: Optional[str] = None,
    cluster: Optional[int] = None,
    metric: str = Query("gower", pattern="^(gower|euclidean)$"),
    min_urgency: Optional[float] = None,
    max_urgency: Optional[float] = None,
    dispute_only: Optional[bool] = None,
    search: Optional[str] = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0)
):
    df = get_cached_df()
    urgency_col = f"urgency_score_{metric}" if f"urgency_score_{metric}" in df.columns else "area_mismatch_pct"
    cluster_col = f"cluster_{metric}" if f"cluster_{metric}" in df.columns else None

    # Apply filters
    if district:
        df = df[df["district"] == district]
    if tehsil:
        df = df[df["tehsil"] == tehsil]
    if village:
        df = df[df["village"] == village]
    if cluster is not None and cluster_col and cluster_col in df.columns:
        df = df[df[cluster_col] == cluster]
    if dispute_only:
        df = df[df["has_boundary_dispute"] == 1]
    if min_urgency is not None and urgency_col in df.columns:
        df = df[df[urgency_col] >= min_urgency]
    if max_urgency is not None and urgency_col in df.columns:
        df = df[df[urgency_col] <= max_urgency]
    if search:
        s_term = search.strip().lower()
        df = df[
            df["parcel_id"].str.lower().str.contains(s_term) |
            df["khasra_no"].str.lower().str.contains(s_term) |
            df["village"].str.lower().str.contains(s_term)
        ]

    total_count = len(df)
    # Sort by urgency descending
    if urgency_col in df.columns:
        df = df.sort_values(by=urgency_col, ascending=False)

    paged = df.iloc[offset : offset + limit]

    records = []
    for _, row in paged.iterrows():
        records.append({
            "parcel_id": row["parcel_id"],
            "district": row["district"],
            "tehsil": row["tehsil"],
            "village": row["village"],
            "khasra_no": row["khasra_no"],
            "owner_count": int(row["owner_count"]),
            "recorded_area_ha": float(row["recorded_area_ha"]),
            "measured_area_ha": float(row["measured_area_ha"]),
            "area_mismatch_pct": float(row["area_mismatch_pct"]),
            "perim_mismatch_pct": float(row["perim_mismatch_pct"]),
            "compactness_diff": float(row["compactness_diff"]),
            "centroid_offset_m": float(row["centroid_offset_m"]),
            "vertex_displacement_m": float(row["vertex_displacement_m"]),
            "years_since_resurvey": int(row["years_since_resurvey"]),
            "mutation_count": int(row["mutation_count"]),
            "terrain": row["terrain"],
            "land_use": row["land_use"],
            "irrigation_type": row["irrigation_type"],
            "latitude": float(row["latitude"]),
            "longitude": float(row["longitude"]),
            "urgency_score": float(row.get(urgency_col, row["area_mismatch_pct"])),
            "cluster": int(row.get(cluster_col, 0)) if cluster_col else 0,
            "has_boundary_dispute": bool(row["has_boundary_dispute"]),
            "resurvey_priority_status": row.get("resurvey_priority_status", "Pending")
        })

    return {
        "total": total_count,
        "offset": offset,
        "limit": limit,
        "metric_used": metric,
        "parcels": records
    }

@router.get("/{parcel_id}")
def get_parcel_detail(parcel_id: str, metric: str = "gower"):
    df = get_cached_df()
    matched = df[df["parcel_id"] == parcel_id]
    if matched.empty:
        raise HTTPException(status_code=404, detail=f"Parcel {parcel_id} not found")

    row = matched.iloc[0]
    cadastral_geojson = json.loads(row["cadastral_polygon_geojson"]) if isinstance(row["cadastral_polygon_geojson"], str) else row["cadastral_polygon_geojson"]
    measured_geojson = json.loads(row["measured_polygon_geojson"]) if isinstance(row["measured_polygon_geojson"], str) else row["measured_polygon_geojson"]

    cluster_col = f"cluster_{metric}" if f"cluster_{metric}" in df.columns else "cluster_gower"
    current_cluster = int(row.get(cluster_col, 0))

    # Find 5 similar parcels in same cluster with closest urgency
    urgency_col = f"urgency_score_{metric}" if f"urgency_score_{metric}" in df.columns else "urgency_score_gower"
    current_u = float(row.get(urgency_col, 50.0))

    cluster_peers = df[(df[cluster_col] == current_cluster) & (df["parcel_id"] != parcel_id)].copy()
    if not cluster_peers.empty:
        cluster_peers["u_diff"] = (cluster_peers[urgency_col] - current_u).abs()
        similar = cluster_peers.sort_values(by="u_diff").head(5)
        similar_list = [
            {
                "parcel_id": r["parcel_id"],
                "village": r["village"],
                "khasra_no": r["khasra_no"],
                "urgency_score": float(r[urgency_col]),
                "area_mismatch_pct": float(r["area_mismatch_pct"]),
                "centroid_offset_m": float(r["centroid_offset_m"])
            }
            for _, r in similar.iterrows()
        ]
    else:
        similar_list = []

    return {
        "parcel_id": row["parcel_id"],
        "district": row["district"],
        "tehsil": row["tehsil"],
        "village": row["village"],
        "khasra_no": row["khasra_no"],
        "owner_count": int(row["owner_count"]),
        "recorded_area_ha": float(row["recorded_area_ha"]),
        "measured_area_ha": float(row["measured_area_ha"]),
        "area_mismatch_pct": float(row["area_mismatch_pct"]),
        "perim_mismatch_pct": float(row["perim_mismatch_pct"]),
        "compactness_diff": float(row["compactness_diff"]),
        "centroid_offset_m": float(row["centroid_offset_m"]),
        "vertex_displacement_m": float(row["vertex_displacement_m"]),
        "years_since_survey": int(row["years_since_survey"]),
        "years_since_resurvey": int(row["years_since_resurvey"]),
        "mutation_count": int(row["mutation_count"]),
        "mutation_freq_per_decade": float(row["mutation_freq_per_decade"]),
        "neighbour_count": int(row["neighbour_count"]),
        "land_use": row["land_use"],
        "irrigation_type": row["irrigation_type"],
        "terrain": row["terrain"],
        "latitude": float(row["latitude"]),
        "longitude": float(row["longitude"]),
        "cadastral_polygon_geojson": cadastral_geojson,
        "measured_polygon_geojson": measured_geojson,
        "urgency_score": float(row.get(urgency_col, 50.0)),
        "cluster": current_cluster,
        "has_boundary_dispute": bool(row["has_boundary_dispute"]),
        "dispute_status": row.get("dispute_status", "Clear"),
        "resurvey_priority_status": row.get("resurvey_priority_status", "Pending"),
        "similar_parcels": similar_list
    }

@router.get("/geojson/map")
def get_map_geojson(
    village: Optional[str] = None,
    tehsil: Optional[str] = None,
    cluster: Optional[int] = None,
    metric: str = "gower",
    limit: int = Query(500, le=1500)
):
    df = get_cached_df()
    cluster_col = f"cluster_{metric}" if f"cluster_{metric}" in df.columns else "cluster_gower"
    urgency_col = f"urgency_score_{metric}" if f"urgency_score_{metric}" in df.columns else "urgency_score_gower"

    if village:
        df = df[df["village"] == village]
    if tehsil:
        df = df[df["tehsil"] == tehsil]
    if cluster is not None and cluster_col in df.columns:
        df = df[df[cluster_col] == cluster]

    subset = df.head(limit)
    features = []

    for _, row in subset.iterrows():
        try:
            poly_data = json.loads(row["cadastral_polygon_geojson"]) if isinstance(row["cadastral_polygon_geojson"], str) else row["cadastral_polygon_geojson"]
            u_score = float(row.get(urgency_col, row["area_mismatch_pct"]))
            tier = "High" if u_score >= 60 else ("Medium" if u_score >= 35 else "Low")

            features.append({
                "type": "Feature",
                "geometry": poly_data,
                "properties": {
                    "parcel_id": row["parcel_id"],
                    "village": row["village"],
                    "khasra_no": row["khasra_no"],
                    "urgency_score": u_score,
                    "tier": tier,
                    "cluster": int(row.get(cluster_col, 0)),
                    "area_mismatch_pct": float(row["area_mismatch_pct"]),
                    "centroid_offset_m": float(row["centroid_offset_m"]),
                    "has_boundary_dispute": bool(row["has_boundary_dispute"]),
                    "dispute_status": row.get("dispute_status", "Clear")
                }
            })
        except Exception:
            continue

    return {
        "type": "FeatureCollection",
        "features": features
    }
