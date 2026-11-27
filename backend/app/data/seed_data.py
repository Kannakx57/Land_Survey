"""
Seed and Pre-computation Pipeline for SIH26010 Demo.
Pre-computes Euclidean vs. Gower clustering, 2D coordinates, urgency scoring,
and full statistical validation so the application is instantly demo-ready on first boot.
"""

import sys
import json
import time
from pathlib import Path
import pandas as pd
import numpy as np

# Ensure backend package is in python path
current_dir = Path(__file__).resolve().parent
backend_dir = current_dir.parent.parent
sys.path.insert(0, str(backend_dir))

from app.core.config import settings
from app.data.synthetic_generator import generate_cadastral_dataset, SEED
from app.ml.features import LandFeaturePipeline
from app.ml.distances import (
    compute_gower_distance_matrix,
    compute_euclidean_distance_matrix,
    compare_distance_matrices
)
from app.ml.clustering import (
    run_clustering_pipeline,
    compute_2d_projection,
    compute_resurvey_urgency_scores,
    auto_select_k_clusters
)
from app.ml.validation import full_comparative_validation

def run_seed_and_precompute():
    print(f"=== [SIH26010] Starting Seed and Pre-computation Engine ===")
    start_time = time.time()

    csv_path = settings.DEFAULT_CSV_PATH
    if not csv_path.exists():
        print(f"1. Generating synthetic cadastral dataset (5,000 parcels, seed={SEED})...")
        df = generate_cadastral_dataset(5000, seed=SEED)
        df.to_csv(csv_path, index=False)
        print(f"   Saved to {csv_path}")
    else:
        print(f"1. Loading existing cadastral dataset from {csv_path}...")
        df = pd.read_csv(csv_path)

    print(f"   Loaded {len(df)} records across {df['village'].nunique()} villages.")
    dispute_count = int(df["has_boundary_dispute"].sum())
    print(f"   Ground-truth dispute count: {dispute_count} ({dispute_count/len(df)*100:.2f}%)")

    # 2. Fit feature pipeline & extract representations
    print("2. Extracting discrepancy, topological, and mixed-type features...")
    pipeline = LandFeaturePipeline(apply_skew_transform=True, scaler_type="robust")
    pipeline.fit(df)

    X_euc, euc_feat_names = pipeline.transform_for_euclidean(df)
    df_mixed, col_types = pipeline.get_mixed_type_dataframe(df)

    # Compute diagnostics
    diagnostics = pipeline.compute_feature_diagnostics(df)
    with open(settings.CACHE_DIR / "feature_diagnostics.json", "w") as f:
        json.dump(diagnostics, f, indent=2)
    print("   Feature diagnostics and correlation matrix cached.")

    # 3. Compute distance matrices (using 2,500 sample for instant ultra-responsive demo, full 5k data retained)
    benchmark_n = min(2500, len(df))
    df_bench = df.iloc[:benchmark_n].copy()
    X_euc_bench = X_euc[:benchmark_n]
    df_mixed_bench = df_mixed.iloc[:benchmark_n]

    print(f"3. Computing Distance Matrices for {benchmark_n} benchmark parcels...")
    t0 = time.time()
    D_gow = compute_gower_distance_matrix(df_mixed_bench, col_types, chunk_size=500)
    print(f"   Gower matrix ({benchmark_n}x{benchmark_n}) computed in {time.time()-t0:.2f}s")

    t0 = time.time()
    D_euc = compute_euclidean_distance_matrix(X_euc_bench)
    print(f"   Euclidean matrix ({benchmark_n}x{benchmark_n}) computed in {time.time()-t0:.2f}s")

    dist_comparison = compare_distance_matrices(D_euc, D_gow, k_nn=10)
    with open(settings.CACHE_DIR / "distance_comparison.json", "w") as f:
        json.dump(dist_comparison, f, indent=2)

    # 4. Run Clustering (K-Medoids PAM with k=5)
    print("4. Executing K-Medoids Clustering on Euclidean and Gower matrices...")
    k = 5
    clust_gow = run_clustering_pipeline(D_gow, algorithm="kmedoids", n_clusters=k, metric_name="gower")
    clust_euc = run_clustering_pipeline(D_euc, algorithm="kmedoids", n_clusters=k, metric_name="euclidean", X_features=X_euc_bench)

    # 5. Compute Resurvey Urgency Scores
    print("5. Computing Resurvey Urgency Index & Cluster Urgency Profiles...")
    u_gow, cluster_summary_gow = compute_resurvey_urgency_scores(df_bench, clust_gow["labels"])
    u_euc, cluster_summary_euc = compute_resurvey_urgency_scores(df_bench, clust_euc["labels"])

    df_bench["urgency_score_gower"] = u_gow.values
    df_bench["urgency_score_euclidean"] = u_euc.values
    df_bench["cluster_gower"] = clust_gow["labels"]
    df_bench["cluster_euclidean"] = clust_euc["labels"]

    # Assign priority rank
    df_bench["priority_rank_gower"] = df_bench["urgency_score_gower"].rank(ascending=False, method="min").astype(int)
    df_bench["priority_rank_euclidean"] = df_bench["urgency_score_euclidean"].rank(ascending=False, method="min").astype(int)

    # 6. Compute 2D Manifold Projection for Visual Exploration
    print("6. Projecting high-dimensional parcel vectors to 2D coordinates...")
    proj_coords_gow = compute_2d_projection(D_gow, X_euc_bench, method="pca")
    proj_coords_euc = compute_2d_projection(D_euc, X_euc_bench, method="pca")

    df_bench["proj_x_gower"] = [c[0] for c in proj_coords_gow]
    df_bench["proj_y_gower"] = [c[1] for c in proj_coords_gow]
    df_bench["proj_x_euclidean"] = [c[0] for c in proj_coords_euc]
    df_bench["proj_y_euclidean"] = [c[1] for c in proj_coords_euc]

    # 7. Run Comprehensive Statistical Validation
    print("7. Running ground-truth validation suite against boundary disputes...")
    validation_results = full_comparative_validation(
        df=df_bench,
        labels_euc=clust_euc["labels"],
        labels_gow=clust_gow["labels"],
        scores_euc=u_euc.values,
        scores_gow=u_gow.values
    )

    # 8. Save Precomputed Artifacts
    print("8. Saving all precomputed results to cache directory...")
    # Save enriched benchmark dataframe
    df_bench.to_csv(settings.CACHE_DIR / "precomputed_parcels.csv", index=False)

    clustering_summary = {
        "k": k,
        "algorithm": "kmedoids",
        "benchmark_sample_size": benchmark_n,
        "gower": {
            "silhouette_score": clust_gow["silhouette_score"],
            "davies_bouldin_score": clust_gow["davies_bouldin_score"],
            "inertia": clust_gow["inertia"],
            "clusters": cluster_summary_gow.to_dict(orient="records")
        },
        "euclidean": {
            "silhouette_score": clust_euc["silhouette_score"],
            "davies_bouldin_score": clust_euc["davies_bouldin_score"],
            "inertia": clust_euc["inertia"],
            "clusters": cluster_summary_euc.to_dict(orient="records")
        }
    }

    with open(settings.CACHE_DIR / "clustering_summary.json", "w") as f:
        json.dump(clustering_summary, f, indent=2)

    with open(settings.CACHE_DIR / "validation_summary.json", "w") as f:
        json.dump(validation_results, f, indent=2)

    total_time = time.time() - start_time
    print(f"=== Pre-computation Complete in {total_time:.2f}s! Application is Demo-Ready. ===")

if __name__ == "__main__":
    run_seed_and_precompute()
