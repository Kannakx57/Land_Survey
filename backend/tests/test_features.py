import pandas as pd
import numpy as np
from app.ml.features import LandFeaturePipeline

def test_feature_pipeline_fit_transform():
    data = {
        "area_mismatch_pct": [5.2, 12.4, np.nan, 25.1, 18.0],
        "perim_mismatch_pct": [3.1, 7.2, 10.5, 14.2, 8.9],
        "compactness_diff": [0.01, 0.05, 0.12, 0.08, 0.03],
        "centroid_offset_m": [2.5, 6.1, 14.2, 18.5, 9.4],
        "vertex_displacement_m": [1.8, 4.2, 8.5, 11.2, 6.7],
        "overlap_gap_index": [0.1, 0.2, 0.5, 0.6, 0.3],
        "years_since_survey": [45, 62, 50, 75, 40],
        "years_since_resurvey": [20, 35, 15, 45, 25],
        "mutation_count": [2, 5, 8, 12, 4],
        "mutation_freq_per_decade": [0.4, 0.8, 1.6, 1.6, 1.0],
        "owner_count": [1, 2, 4, 7, 3],
        "neighbour_count": [4, 5, 6, 7, 5],
        "terrain": ["Plain Alluvial", "Undulating Red/Laterite", "Hill Slope / Terrace", "Riverine / Khadir", "Plain Alluvial"],
        "land_use": ["Kharif Single-Crop", "Double-Crop (Kharif+Rabi)", "Perennial Orchard", "Fallow (Banjar)", "Pasture / Gauchar"],
        "irrigation_type": ["Canal-Irrigated", "Rainfed (Jirayat)", "Tubewell / Borewell", "River-Lift", "Rainfed (Jirayat)"]
    }
    df = pd.DataFrame(data)
    pipe = LandFeaturePipeline()
    pipe.fit(df)

    X_euc, names = pipe.transform_for_euclidean(df)
    assert X_euc.shape[0] == 5
    assert not np.isnan(X_euc).any(), "NaN values found in transformed matrix"

    df_mixed, col_types = pipe.get_mixed_type_dataframe(df)
    assert len(df_mixed) == 5
    assert col_types["area_mismatch_pct"] == "numeric"
    assert col_types["terrain"] == "ordinal"
    assert col_types["land_use"] == "nominal"
