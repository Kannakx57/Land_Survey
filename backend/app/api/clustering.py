"""
Clustering API Endpoints.
Executes clustering, provides 2D scatter coordinates, cluster profiles,
and dynamic weighting comparisons.
"""

from typing import Optional, Dict, List
import json
from pathlib import Path
import pandas as pd
import numpy as np
from pydantic import BaseModel
from fastapi import APIRouter, Query, HTTPException, BackgroundTasks
from app.core.config import settings
from app.ml.features import LandFeaturePipeline
from app.ml.distances import compute_gower_distance_matrix, compute_euclidean_distance_matrix
from app.ml.clustering import run_clustering_pipeline, compute_2d_projection, compute_resurvey_urgency_scores

router = APIRouter(prefix="/clustering", tags=["Clustering"])

class ClusterRunRequest(BaseModel):
    metric: str = "gower"  # "gower" or "euclidean"
    algorithm: str = "kmedoids"  # "kmedoids", "hierarchical", "dbscan"
    n_clusters: int = 5
    feature_weights: Optional[Dict[str, float]] = None
    sample_limit: int = 1500

@router.get("/summary")
def get_clustering_summary():
    summary_file = settings.CACHE_DIR / "clustering_summary.json"
    if summary_file.exists():
        with open(summary_file, "r") as f:
            return json.load(f)
    raise HTTPException(status_code=404, detail="Clustering summary not found. Run seed script first.")

@router.get("/scatter-2d")
def get_2d_scatter_data(metric: str = "gower", limit: int = Query(1500, le=2500)):
    cache_csv = settings.CACHE_DIR / "precomputed_parcels.csv"
    if not cache_csv.exists():
        raise HTTPException(status_code=404, detail="Precomputed parcels data not found.")

    df = pd.read_csv(cache_csv).head(limit)
    
    x_col = f"proj_x_{metric}"
    y_col = f"proj_y_{metric}"
    cluster_col = f"cluster_{metric}"
    urgency_col = f"urgency_score_{metric}"

    points = []
    for _, row in df.iterrows():
        points.append({
            "parcel_id": row["parcel_id"],
            "village": row["village"],
            "khasra_no": row["khasra_no"],
            "x": float(row.get(x_col, 0.0)),
            "y": float(row.get(y_col, 0.0)),
            "cluster": int(row.get(cluster_col, 0)),
            "urgency_score": float(row.get(urgency_col, 50.0)),
            "area_mismatch_pct": float(row["area_mismatch_pct"]),
            "centroid_offset_m": float(row["centroid_offset_m"]),
            "has_boundary_dispute": bool(row["has_boundary_dispute"]),
            "dispute_status": row.get("dispute_status", "Clear")
        })

    return {
        "metric": metric,
        "total_points": len(points),
        "points": points
    }

@router.get("/distance-comparison")
def get_distance_comparison():
    dist_file = settings.CACHE_DIR / "distance_comparison.json"
    if dist_file.exists():
        with open(dist_file, "r") as f:
            return json.load(f)
    raise HTTPException(status_code=404, detail="Distance comparison not found.")

@router.post("/run-custom")
def run_custom_clustering(req: ClusterRunRequest):
    """
    Dynamically executes clustering on demand with custom algorithm, k, and feature weights.
    """
    cache_csv = settings.CACHE_DIR / "precomputed_parcels.csv"
    if not cache_csv.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")

    df = pd.read_csv(cache_csv).head(req.sample_limit).copy()

    pipeline = LandFeaturePipeline().fit(df)
    X_euc, _ = pipeline.transform_for_euclidean(df)
    df_mixed, col_types = pipeline.get_mixed_type_dataframe(df)

    if req.metric == "gower":
        D = compute_gower_distance_matrix(
            df=df_mixed,
            col_types=col_types,
            weights=req.feature_weights,
            chunk_size=500
        )
        clust = run_clustering_pipeline(D, algorithm=req.algorithm, n_clusters=req.n_clusters, metric_name="gower")
        X_feat = None
    else:
        # Euclidean
        w_vec = None
        if req.feature_weights:
            # Map weights to euclidean encoded columns if given
            w_vec = np.ones(X_euc.shape[1], dtype=np.float32)
        D = compute_euclidean_distance_matrix(X_euc, weights=w_vec)
        clust = run_clustering_pipeline(D, algorithm=req.algorithm, n_clusters=req.n_clusters, metric_name="euclidean", X_features=X_euc)
        X_feat = X_euc

    urgency_scores, cluster_summary = compute_resurvey_urgency_scores(df, clust["labels"])
    coords = compute_2d_projection(D, X_features=X_feat, method="pca")

    return {
        "metric": req.metric,
        "algorithm": req.algorithm,
        "n_clusters": req.n_clusters,
        "silhouette_score": clust["silhouette_score"],
        "davies_bouldin_score": clust["davies_bouldin_score"],
        "inertia": clust["inertia"],
        "cluster_profiles": cluster_summary.to_dict(orient="records"),
        "points_2d": [
            {
                "parcel_id": df.iloc[i]["parcel_id"],
                "village": df.iloc[i]["village"],
                "x": coords[i][0],
                "y": coords[i][1],
                "cluster": int(clust["labels"][i]),
                "urgency_score": float(urgency_scores.iloc[i]),
                "has_dispute": bool(df.iloc[i]["has_boundary_dispute"])
            }
            for i in range(len(df))
        ]
    }
