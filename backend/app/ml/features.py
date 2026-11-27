"""
Feature Engineering and Preprocessing Pipeline for Land Resurvey Prioritization.
Maintains strict separation between:
1. Numeric (continuous/discrete) features
2. Ordinal features
3. Nominal (categorical) features
Excludes any validation labels (disputes) from feature matrices.
Provides skewness analysis, transformation options, and correlation diagnostics.
"""

from typing import Dict, List, Tuple, Any, Optional
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.preprocessing import StandardScaler, RobustScaler, OneHotEncoder

NUMERIC_FEATURES = [
    "area_mismatch_pct",
    "perim_mismatch_pct",
    "compactness_diff",
    "centroid_offset_m",
    "vertex_displacement_m",
    "overlap_gap_index",
    "years_since_survey",
    "years_since_resurvey",
    "mutation_count",
    "mutation_freq_per_decade",
    "owner_count",
    "neighbour_count"
]

ORDINAL_FEATURES = {
    "terrain": {
        "Plain Alluvial": 0,
        "Undulating Red/Laterite": 1,
        "Hill Slope / Terrace": 2,
        "Riverine / Khadir": 3
    }
}

NOMINAL_FEATURES = [
    "land_use",
    "irrigation_type"
]

METADATA_COLUMNS = [
    "parcel_id", "district", "tehsil", "village", "khasra_no",
    "latitude", "longitude", "recorded_area_ha", "measured_area_ha",
    "cadastral_polygon_geojson", "measured_polygon_geojson",
    "resurvey_priority_status"
]

GROUND_TRUTH_COLUMNS = [
    "true_urgency_latent",
    "has_boundary_dispute",
    "dispute_status"
]

class LandFeaturePipeline:
    def __init__(self, apply_skew_transform: bool = True, scaler_type: str = "robust"):
        self.apply_skew_transform = apply_skew_transform
        self.scaler_type = scaler_type
        self.num_imputer_values: Dict[str, float] = {}
        self.cat_imputer_values: Dict[str, str] = {}
        self.skew_shifts: Dict[str, float] = {}
        self.skew_lambdas: Dict[str, float] = {}
        self.scaler = RobustScaler() if scaler_type == "robust" else StandardScaler()
        self.ohe = OneHotEncoder(sparse_output=False, handle_unknown="ignore")
        self.is_fitted = False
        self.encoded_feature_names: List[str] = []

    def fit(self, df: pd.DataFrame) -> "LandFeaturePipeline":
        df_copy = df.copy()

        # 1. Learn imputation medians & modes
        for col in NUMERIC_FEATURES:
            if col in df_copy.columns:
                val = float(df_copy[col].median(skipna=True))
                self.num_imputer_values[col] = 0.0 if np.isnan(val) else val

        for col in NOMINAL_FEATURES:
            if col in df_copy.columns:
                mode_val = df_copy[col].mode(dropna=True)
                self.cat_imputer_values[col] = str(mode_val.iloc[0]) if len(mode_val) > 0 else "Unknown"

        # 2. Skewness check & log1p transformation parameters
        transformed_numeric = []
        for col in NUMERIC_FEATURES:
            if col in df_copy.columns:
                series = df_copy[col].fillna(self.num_imputer_values.get(col, 0.0)).values.astype(float)
                if self.apply_skew_transform:
                    min_val = float(np.min(series))
                    shift = abs(min_val) + 1e-4 if min_val <= 0 else 0.0
                    self.skew_shifts[col] = shift
                    # Apply log1p transform
                    series_t = np.log1p(series + shift)
                else:
                    self.skew_shifts[col] = 0.0
                    series_t = series
                transformed_numeric.append(series_t)

        X_num = np.column_stack(transformed_numeric)
        self.scaler.fit(X_num)

        # 3. Fit OneHotEncoder for categoricals
        cat_data = []
        for col in NOMINAL_FEATURES:
            if col in df_copy.columns:
                cat_data.append(df_copy[col].fillna(self.cat_imputer_values.get(col, "Unknown")).astype(str).values)
            else:
                cat_data.append(np.array(["Unknown"] * len(df_copy)))
        X_cat = np.column_stack(cat_data)
        self.ohe.fit(X_cat)

        self.encoded_feature_names = (
            [f"num_{c}" for c in NUMERIC_FEATURES] +
            ["ord_terrain"] +
            [f"cat_{name}" for name in self.ohe.get_feature_names_out(NOMINAL_FEATURES)]
        )

        self.is_fitted = True
        return self

    def transform_for_euclidean(self, df: pd.DataFrame) -> Tuple[np.ndarray, List[str]]:
        """
        Transforms data into a standardized, one-hot encoded matrix suitable for Euclidean distance.
        """
        if not self.is_fitted:
            self.fit(df)

        df_copy = df.copy()

        # Transform numerics
        transformed_numeric = []
        for col in NUMERIC_FEATURES:
            series = df_copy[col].fillna(self.num_imputer_values.get(col, 0.0)).values.astype(float)
            if self.apply_skew_transform:
                shift = self.skew_shifts.get(col, 0.0)
                series_t = np.log1p(series + shift)
            else:
                series_t = series
            transformed_numeric.append(series_t)

        X_num = np.column_stack(transformed_numeric)
        X_num_scaled = self.scaler.transform(X_num)

        # Ordinal feature normalized to [0, 1]
        ord_col = "terrain"
        ord_mapping = ORDINAL_FEATURES["terrain"]
        max_ord = max(ord_mapping.values())
        ord_vals = df_copy[ord_col].map(ord_mapping).fillna(0).values / max_ord
        ord_vals_scaled = (ord_vals - 0.5) * 2.0  # Center around 0
        X_ord = ord_vals_scaled.reshape(-1, 1)

        # Categoricals
        cat_data = []
        for col in NOMINAL_FEATURES:
            cat_data.append(df_copy[col].fillna(self.cat_imputer_values.get(col, "Unknown")).astype(str).values)
        X_cat = np.column_stack(cat_data)
        X_cat_ohe = self.ohe.transform(X_cat)

        # Full concatenated matrix
        X_euclidean = np.hstack([X_num_scaled, X_ord, X_cat_ohe])
        return X_euclidean, self.encoded_feature_names

    def get_mixed_type_dataframe(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, str]]:
        """
        Returns a clean DataFrame for Gower's distance with explicit column type tagging:
        'numeric', 'ordinal', 'nominal'.
        """
        df_clean = pd.DataFrame(index=df.index)
        col_types: Dict[str, str] = {}

        # Numeric columns (clean imputed raw or log-transformed)
        for col in NUMERIC_FEATURES:
            if col in df.columns:
                med = self.num_imputer_values.get(col, float(df[col].median(skipna=True)))
                df_clean[col] = df[col].fillna(med).astype(float)
                col_types[col] = "numeric"

        # Ordinal columns (mapped to integers)
        for col, mapping in ORDINAL_FEATURES.items():
            if col in df.columns:
                df_clean[col] = df[col].map(mapping).fillna(0).astype(int)
                col_types[col] = "ordinal"

        # Nominal categorical columns (strings)
        for col in NOMINAL_FEATURES:
            if col in df.columns:
                mode_v = self.cat_imputer_values.get(col, "Unknown")
                df_clean[col] = df[col].fillna(mode_v).astype(str)
                col_types[col] = "nominal"

        return df_clean, col_types

    def compute_feature_diagnostics(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Computes skewness, kurtosis, missing values, and Pearson correlation matrix.
        """
        diag = {}
        corr_df = df[NUMERIC_FEATURES].corr(numeric_only=True).round(3)
        corr_matrix = {
            "columns": NUMERIC_FEATURES,
            "values": corr_df.values.tolist()
        }

        dist_stats = []
        for col in NUMERIC_FEATURES:
            if col in df.columns:
                s = df[col].dropna()
                skew_raw = float(stats.skew(s))
                kurt_raw = float(stats.kurtosis(s))
                s_log = np.log1p(np.maximum(0, s))
                skew_trans = float(stats.skew(s_log))
                kurt_trans = float(stats.kurtosis(s_log))

                dist_stats.append({
                    "feature": col,
                    "mean": round(float(s.mean()), 2),
                    "std": round(float(s.std()), 2),
                    "min": round(float(s.min()), 2),
                    "p25": round(float(np.percentile(s, 25)), 2),
                    "median": round(float(s.median()), 2),
                    "p75": round(float(np.percentile(s, 75)), 2),
                    "max": round(float(s.max()), 2),
                    "skew_raw": round(skew_raw, 3),
                    "skew_transformed": round(skew_trans, 3),
                    "kurt_raw": round(kurt_raw, 3),
                    "kurt_transformed": round(kurt_trans, 3),
                    "missing_pct": round(float(df[col].isna().mean() * 100.0), 2)
                })

        return {
            "distribution_stats": dist_stats,
            "correlation_matrix": corr_matrix,
            "numeric_count": len(NUMERIC_FEATURES),
            "categorical_count": len(NOMINAL_FEATURES) + len(ORDINAL_FEATURES)
        }
