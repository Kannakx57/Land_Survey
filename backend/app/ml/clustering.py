"""
Clustering and Dimensionality Reduction Engine for Cadastral Survey Records.
Supports:
1. Hierarchical Agglomerative Clustering (Ward / Average / Complete linkage)
2. K-Medoids (PAM) with precomputed distance matrix support
3. DBSCAN for density-based anomaly grouping
4. Automatic k-selection via Silhouette, Davies-Bouldin, and Elbow analysis
5. 2D Manifold Embedding (MDS / PCA) for interactive scatter plots
6. Cluster & Parcel Resurvey Urgency Scoring
"""

from typing import Dict, List, Tuple, Any, Optional
import numpy as np
import pandas as pd
from scipy.spatial.distance import squareform
from scipy.cluster.hierarchy import linkage, fcluster, dendrogram
from sklearn.cluster import AgglomerativeClustering, DBSCAN
from sklearn.metrics import silhouette_score, davies_bouldin_score
from sklearn.manifold import MDS
from sklearn.decomposition import PCA

class KMedoidsPAM:
    """
    Fast, robust Partitioning Around Medoids (PAM) implementation
    operating directly on an N x N precomputed distance matrix.
    """
    def __init__(self, n_clusters: int = 5, max_iter: int = 100, random_state: int = 2026):
        self.n_clusters = n_clusters
        self.max_iter = max_iter
        self.random_state = random_state
        self.medoid_indices_: np.ndarray = np.array([])
        self.labels_: np.ndarray = np.array([])
        self.inertia_: float = 0.0

    def fit(self, D: np.ndarray) -> "KMedoidsPAM":
        n = D.shape[0]
        rng = np.random.default_rng(self.random_state)

        # Initialize medoids with k-means++ style probabilistic distance seeding
        medoids = [int(rng.integers(0, n))]
        for _ in range(1, self.n_clusters):
            min_dists = np.min(D[:, medoids], axis=1)
            probs = min_dists ** 2
            prob_sum = probs.sum()
            if prob_sum > 0:
                probs /= prob_sum
                next_medoid = int(rng.choice(n, p=probs))
            else:
                next_medoid = int(rng.integers(0, n))
            medoids.append(next_medoid)

        medoids = np.array(medoids, dtype=int)

        # Alternating PAM optimization
        for _ in range(self.max_iter):
            # 1. Assign points to nearest medoid
            dists_to_medoids = D[:, medoids]
            labels = np.argmin(dists_to_medoids, axis=1)

            # 2. Update medoids: choose point in cluster minimizing total within-cluster distance
            new_medoids = medoids.copy()
            for k in range(self.n_clusters):
                cluster_members = np.where(labels == k)[0]
                if len(cluster_members) == 0:
                    continue
                # Submatrix of distances among cluster members
                sub_D = D[np.ix_(cluster_members, cluster_members)]
                costs = sub_D.sum(axis=1)
                best_idx = cluster_members[np.argmin(costs)]
                new_medoids[k] = best_idx

            if np.array_equal(new_medoids, medoids):
                break
            medoids = new_medoids

        self.medoid_indices_ = medoids
        dists_to_medoids = D[:, medoids]
        self.labels_ = np.argmin(dists_to_medoids, axis=1)
        self.inertia_ = float(np.sum(np.min(dists_to_medoids, axis=1)))
        return self

def run_clustering_pipeline(
    dist_matrix: np.ndarray,
    algorithm: str = "kmedoids",
    n_clusters: int = 5,
    metric_name: str = "gower",
    X_features: Optional[np.ndarray] = None
) -> Dict[str, Any]:
    """
    Executes specified clustering algorithm on distance matrix.
    Algorithms: 'kmedoids', 'hierarchical', 'dbscan'
    """
    n = dist_matrix.shape[0]

    if algorithm == "kmedoids":
        kmed = KMedoidsPAM(n_clusters=n_clusters, random_state=2026)
        kmed.fit(dist_matrix)
        labels = kmed.labels_
        medoids = kmed.medoid_indices_.tolist()
        inertia = kmed.inertia_
        linkage_matrix = None

    elif algorithm == "hierarchical":
        # Hierarchical agglomerative clustering
        if metric_name == "euclidean" and X_features is not None:
            model = AgglomerativeClustering(n_clusters=n_clusters, metric="euclidean", linkage="ward")
            labels = model.fit_predict(X_features)
            # Ward linkage for dendrogram
            linkage_mat = linkage(X_features, method="ward")
        else:
            condensed_D = squareform(dist_matrix, checks=False)
            linkage_mat = linkage(condensed_D, method="average")
            labels = fcluster(linkage_mat, t=n_clusters, criterion="maxclust") - 1

        medoids = []
        # Find pseudo-medoids (point with minimum total distance to cluster members)
        for k in range(n_clusters):
            members = np.where(labels == k)[0]
            if len(members) > 0:
                sub_D = dist_matrix[np.ix_(members, members)]
                best_member = members[np.argmin(sub_D.sum(axis=1))]
                medoids.append(int(best_member))
        inertia = 0.0
        for k, med in enumerate(medoids):
            members = np.where(labels == k)[0]
            inertia += float(np.sum(dist_matrix[members, med]))

    elif algorithm == "dbscan":
        # Estimate reasonable eps based on distance distribution
        tri_u = dist_matrix[np.triu_indices_from(dist_matrix, k=1)]
        eps = float(np.percentile(tri_u, 15)) if len(tri_u) > 0 else 0.25
        db = DBSCAN(eps=eps, min_samples=10, metric="precomputed")
        labels = db.fit_predict(dist_matrix)
        unique_labels = [l for l in np.unique(labels) if l != -1]
        n_clusters = max(1, len(unique_labels))
        medoids = []
        inertia = 0.0
    else:
        raise ValueError(f"Unknown clustering algorithm: {algorithm}")

    # Cluster quality metrics
    valid_clusters = len(set(labels)) > 1 and len(set(labels)) < n
    if valid_clusters:
        try:
            sil_score = float(silhouette_score(dist_matrix, labels, metric="precomputed"))
        except Exception:
            sil_score = 0.0

        if X_features is not None:
            try:
                db_score = float(davies_bouldin_score(X_features, labels))
            except Exception:
                db_score = 0.0
        else:
            db_score = 0.0
    else:
        sil_score = 0.0
        db_score = 0.0

    return {
        "algorithm": algorithm,
        "n_clusters": int(n_clusters),
        "labels": labels.tolist(),
        "medoid_indices": medoids,
        "inertia": round(inertia, 2),
        "silhouette_score": round(sil_score, 4),
        "davies_bouldin_score": round(db_score, 4)
    }

def auto_select_k_clusters(
    dist_matrix: np.ndarray,
    algorithm: str = "kmedoids",
    k_range: Tuple[int, int] = (2, 8),
    X_features: Optional[np.ndarray] = None
) -> Dict[str, Any]:
    """
    Evaluates cluster configurations across k in [k_min, k_max]
    to discover optimal k using Silhouette, Davies-Bouldin, and Elbow inertia.
    """
    k_evals = []
    best_k = k_range[0]
    best_sil = -1.0

    for k in range(k_range[0], k_range[1] + 1):
        res = run_clustering_pipeline(
            dist_matrix=dist_matrix,
            algorithm=algorithm,
            n_clusters=k,
            X_features=X_features
        )
        sil = res["silhouette_score"]
        db = res["davies_bouldin_score"]
        inertia = res["inertia"]

        k_evals.append({
            "k": k,
            "silhouette_score": sil,
            "davies_bouldin_score": db,
            "inertia": inertia
        })

        if sil > best_sil:
            best_sil = sil
            best_k = k

    return {
        "best_k": best_k,
        "evaluations": k_evals
    }

def compute_2d_projection(
    dist_matrix: np.ndarray,
    X_features: Optional[np.ndarray] = None,
    method: str = "pca",
    sample_limit: int = 1200
) -> List[List[float]]:
    """
    Computes 2D coordinates for visual cluster scatter plot.
    Uses PCA (fast) or MDS (distance-preserving).
    """
    n = dist_matrix.shape[0]
    subsample = n > sample_limit

    if subsample:
        rng = np.random.default_rng(2026)
        sample_indices = rng.choice(n, size=sample_limit, replace=False)
        sub_dist = dist_matrix[np.ix_(sample_indices, sample_indices)]
        sub_X = X_features[sample_indices] if X_features is not None else None
    else:
        sample_indices = np.arange(n)
        sub_dist = dist_matrix
        sub_X = X_features

    if method == "pca" and sub_X is not None:
        pca = PCA(n_components=2, random_state=2026)
        coords_2d = pca.fit_transform(sub_X)
    else:
        mds = MDS(n_components=2, dissimilarity="precomputed", random_state=2026, max_iter=200, n_init=1)
        coords_2d = mds.fit_transform(sub_dist)

    # Normalize to [-100, 100] range for consistent chart rendering
    min_c = coords_2d.min(axis=0)
    max_c = coords_2d.max(axis=0)
    denom = np.where((max_c - min_c) > 1e-6, (max_c - min_c), 1.0)
    normalized = 200.0 * ((coords_2d - min_c) / denom) - 100.0

    # Build full result mapping
    full_coords = [[0.0, 0.0] for _ in range(n)]
    for i, idx in enumerate(sample_indices):
        full_coords[idx] = [round(float(normalized[i, 0]), 2), round(float(normalized[i, 1]), 2)]

    return full_coords

def compute_resurvey_urgency_scores(
    df: pd.DataFrame,
    cluster_labels: List[int]
) -> Tuple[pd.Series, pd.DataFrame]:
    """
    Calculates Resurvey Urgency Index (0 to 100) per parcel and summarizes cluster urgency profiles.
    Components:
    - Area mismatch % (weight 0.28)
    - Centroid offset in meters (weight 0.24)
    - Vertex displacement in meters (weight 0.20)
    - Years since resurvey (weight 0.16)
    - Mutation count / frequency (weight 0.12)
    """
    df_calc = df.copy()
    df_calc["cluster"] = cluster_labels

    # Normalize individual components to [0, 100]
    p_area = np.clip((df_calc["area_mismatch_pct"].fillna(0) / 35.0) * 100.0, 0, 100)
    p_centroid = np.clip((df_calc["centroid_offset_m"].fillna(0) / 25.0) * 100.0, 0, 100)
    p_vertex = np.clip((df_calc["vertex_displacement_m"].fillna(0) / 18.0) * 100.0, 0, 100)
    p_age = np.clip((df_calc["years_since_resurvey"].fillna(0) / 50.0) * 100.0, 0, 100)
    p_mut = np.clip((df_calc["mutation_count"].fillna(0) / 12.0) * 100.0, 0, 100)

    parcel_urgency = (
        0.28 * p_area +
        0.24 * p_centroid +
        0.20 * p_vertex +
        0.16 * p_age +
        0.12 * p_mut
    )
    parcel_urgency = np.clip(parcel_urgency, 0.0, 100.0).round(1)

    df_calc["parcel_urgency_score"] = parcel_urgency

    # Cluster-level profiles
    cluster_summary = df_calc.groupby("cluster").agg(
        total_parcels=("parcel_id", "count"),
        mean_urgency=("parcel_urgency_score", "mean"),
        mean_area_mismatch=("area_mismatch_pct", "mean"),
        mean_centroid_offset=("centroid_offset_m", "mean"),
        mean_vertex_disp=("vertex_displacement_m", "mean"),
        mean_years_resurvey=("years_since_resurvey", "mean"),
        mean_mutations=("mutation_count", "mean"),
        dominant_terrain=("terrain", lambda s: s.mode()[0] if len(s.mode()) > 0 else "Unknown"),
        dominant_land_use=("land_use", lambda s: s.mode()[0] if len(s.mode()) > 0 else "Unknown")
    ).reset_index()

    cluster_summary["mean_urgency"] = cluster_summary["mean_urgency"].round(1)
    cluster_summary["mean_area_mismatch"] = cluster_summary["mean_area_mismatch"].round(2)
    cluster_summary["mean_centroid_offset"] = cluster_summary["mean_centroid_offset"].round(2)
    cluster_summary["mean_vertex_disp"] = cluster_summary["mean_vertex_disp"].round(2)
    cluster_summary["mean_years_resurvey"] = cluster_summary["mean_years_resurvey"].round(1)
    cluster_summary["mean_mutations"] = cluster_summary["mean_mutations"].round(1)

    # Assign priority labels
    # High: Urgency >= 60, Medium: 35-59, Low: < 35
    def get_priority_label(u: float) -> str:
        if u >= 60.0:
            return "High Resurvey Urgency"
        elif u >= 35.0:
            return "Medium Resurvey Urgency"
        else:
            return "Low Resurvey Urgency"

    cluster_summary["resurvey_tier"] = cluster_summary["mean_urgency"].apply(get_priority_label)

    # Blend individual parcel urgency with systemic cluster urgency:
    # 70% parcel-level anomaly + 30% systemic cluster drift
    cluster_mean_map = cluster_summary.set_index("cluster")["mean_urgency"].to_dict()
    cluster_systemic = df_calc["cluster"].map(cluster_mean_map).fillna(df_calc["parcel_urgency_score"])
    
    composite_urgency = (0.70 * parcel_urgency + 0.30 * cluster_systemic).round(1)
    df_calc["parcel_urgency_score"] = composite_urgency

    return composite_urgency, cluster_summary
