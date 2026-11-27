"""
High-Performance Distance Metric Engine for Land Survey Records.
Implements:
1. Native Mixed-Type Gower's Distance with customizable feature weighting and chunked processing.
2. Standardized Euclidean Distance over continuous and one-hot encoded variables.
3. Comparative Distance Diagnostics (Mantel correlation, k-NN agreement).
"""

from typing import Dict, List, Tuple, Any, Optional
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist, squareform, pdist
from scipy import stats

def compute_euclidean_distance_matrix(
    X: np.ndarray,
    weights: Optional[np.ndarray] = None
) -> np.ndarray:
    """
    Computes pairwise Euclidean distance matrix.
    If weights is provided, scales columns by sqrt(weight).
    """
    if weights is not None:
        scaled_X = X * np.sqrt(weights.reshape(1, -1))
        D = cdist(scaled_X, scaled_X, metric="euclidean")
    else:
        D = cdist(X, X, metric="euclidean")
    
    np.fill_diagonal(D, 0.0)
    return D.astype(np.float32)

def compute_gower_distance_matrix(
    df: pd.DataFrame,
    col_types: Dict[str, str],
    weights: Optional[Dict[str, float]] = None,
    chunk_size: int = 1000
) -> np.ndarray:
    """
    Computes native Gower distance matrix for mixed numeric, ordinal, and nominal data.
    Formula:
        S_ij = sum_k (w_k * s_ijk) / sum_k (w_k)
        D_ij = 1 - S_ij
    Supports chunked evaluation for scalability to thousands of parcels without OOM.
    """
    n = len(df)
    columns = list(df.columns)
    
    # Process weights
    if weights is None:
        w_dict = {col: 1.0 for col in columns}
    else:
        w_dict = {col: weights.get(col, 1.0) for col in columns}

    # Normalize weights so sum is positive
    total_w = sum(w_dict.values())
    if total_w <= 0:
        total_w = 1.0

    # Pre-extract column matrices and ranges
    num_cols = [c for c in columns if col_types.get(c) == "numeric"]
    ord_cols = [c for c in columns if col_types.get(c) == "ordinal"]
    nom_cols = [c for c in columns if col_types.get(c) == "nominal"]

    # Pre-compute numeric ranges
    num_arrays = {}
    num_ranges = {}
    for c in num_cols:
        arr = df[c].to_numpy(dtype=np.float32)
        rng = float(np.ptp(arr))  # max - min
        num_ranges[c] = rng if rng > 1e-7 else 1.0
        num_arrays[c] = arr

    # Pre-compute ordinal max ranks
    ord_arrays = {}
    ord_max = {}
    for c in ord_cols:
        arr = df[c].to_numpy(dtype=np.float32)
        m = float(np.max(arr))
        ord_max[c] = m if m > 0 else 1.0
        ord_arrays[c] = arr

    # Pre-compute nominal codes
    nom_arrays = {}
    for c in nom_cols:
        # Factorize strings to fast integer codes
        codes, _ = pd.factorize(df[c])
        nom_arrays[c] = codes.astype(np.int32)

    # Initialize symmetric distance matrix
    dist_matrix = np.zeros((n, n), dtype=np.float32)

    # Chunked computation over rows to minimize memory footprint
    for i_start in range(0, n, chunk_size):
        i_end = min(i_start + chunk_size, n)
        n_chunk = i_end - i_start
        
        # Accumulate weighted similarity for this chunk against all rows
        sim_chunk = np.zeros((n_chunk, n), dtype=np.float32)

        # 1. Numeric features: s_ijk = 1 - |x_i - x_j| / R_k
        for c in num_cols:
            w = w_dict[c]
            if w <= 0:
                continue
            col_chunk = num_arrays[c][i_start:i_end, np.newaxis]  # (n_chunk, 1)
            col_all = num_arrays[c][np.newaxis, :]                # (1, n)
            diff = np.abs(col_chunk - col_all) / num_ranges[c]
            sim_chunk += w * (1.0 - diff)

        # 2. Ordinal features: s_ijk = 1 - |r_i - r_j| / max_rank
        for c in ord_cols:
            w = w_dict[c]
            if w <= 0:
                continue
            col_chunk = ord_arrays[c][i_start:i_end, np.newaxis]
            col_all = ord_arrays[c][np.newaxis, :]
            diff = np.abs(col_chunk - col_all) / ord_max[c]
            sim_chunk += w * (1.0 - diff)

        # 3. Nominal features: s_ijk = 1 if equal else 0
        for c in nom_cols:
            w = w_dict[c]
            if w <= 0:
                continue
            col_chunk = nom_arrays[c][i_start:i_end, np.newaxis]
            col_all = nom_arrays[c][np.newaxis, :]
            matches = (col_chunk == col_all).astype(np.float32)
            sim_chunk += w * matches

        # Convert similarity to Gower distance: D = 1 - (Similarity / Total_Weight)
        dist_chunk = 1.0 - (sim_chunk / total_w)
        # Ensure values stay strictly in [0, 1]
        np.clip(dist_chunk, 0.0, 1.0, out=dist_chunk)
        dist_matrix[i_start:i_end, :] = dist_chunk

    # Ensure zero diagonal and exact symmetry
    np.fill_diagonal(dist_matrix, 0.0)
    dist_matrix = (dist_matrix + dist_matrix.T) * 0.5
    return dist_matrix.astype(np.float32)

def compare_distance_matrices(
    D_euc: np.ndarray,
    D_gow: np.ndarray,
    k_nn: int = 10,
    sample_size: int = 1500
) -> Dict[str, Any]:
    """
    Compares Euclidean and Gower distance matrices:
    - Pearson and Spearman correlation of pairwise distances
    - Top k-NN agreement (Jaccard similarity of nearest neighbors)
    - Distance distribution quantiles
    """
    n = D_euc.shape[0]
    
    # Subsample if large for fast correlation computation
    if n > sample_size:
        idx = np.random.choice(n, size=sample_size, replace=False)
        sub_euc = D_euc[np.ix_(idx, idx)]
        sub_gow = D_gow[np.ix_(idx, idx)]
    else:
        sub_euc = D_euc
        sub_gow = D_gow

    # Extract upper triangular pairs
    tri_u = np.triu_indices_from(sub_euc, k=1)
    pairs_euc = sub_euc[tri_u]
    pairs_gow = sub_gow[tri_u]

    # Pearson & Spearman correlation (Mantel test analogue)
    pearson_r, p_pearson = stats.pearsonr(pairs_euc, pairs_gow)
    spearman_rho, p_spearman = stats.spearmanr(pairs_euc, pairs_gow)

    # k-NN Neighborhood overlap
    # Exclude self by setting diagonal to infinity
    euc_copy = sub_euc.copy()
    np.fill_diagonal(euc_copy, np.inf)
    gow_copy = sub_gow.copy()
    np.fill_diagonal(gow_copy, np.inf)

    top_euc = np.argsort(euc_copy, axis=1)[:, :k_nn]
    top_gow = np.argsort(gow_copy, axis=1)[:, :k_nn]

    jaccard_scores = []
    for i in range(len(top_euc)):
        set_euc = set(top_euc[i])
        set_gow = set(top_gow[i])
        intersection = len(set_euc.intersection(set_gow))
        union = len(set_euc.union(set_gow))
        jaccard_scores.append(intersection / union if union > 0 else 1.0)

    mean_knn_jaccard = float(np.mean(jaccard_scores))

    return {
        "pearson_r": round(float(pearson_r), 4),
        "spearman_rho": round(float(spearman_rho), 4),
        "mean_knn_jaccard_agreement": round(mean_knn_jaccard, 4),
        "k_nn": k_nn,
        "sample_size": len(sub_euc),
        "euclidean_quantiles": {
            "min": round(float(np.min(pairs_euc)), 3),
            "median": round(float(np.median(pairs_euc)), 3),
            "p95": round(float(np.percentile(pairs_euc, 95)), 3),
            "max": round(float(np.max(pairs_euc)), 3)
        },
        "gower_quantiles": {
            "min": round(float(np.min(pairs_gow)), 3),
            "median": round(float(np.median(pairs_gow)), 3),
            "p95": round(float(np.percentile(pairs_gow, 95)), 3),
            "max": round(float(np.max(pairs_gow)), 3)
        }
    }
