import math
import pandas as pd
import numpy as np
from app.ml.distances import compute_gower_distance_matrix, compute_euclidean_distance_matrix

def test_gower_distance_properties():
    data = {
        "num1": [1.0, 2.0, 5.0, 10.0],
        "ord1": [0, 1, 2, 3],
        "nom1": ["A", "B", "A", "C"]
    }
    df = pd.DataFrame(data)
    col_types = {"num1": "numeric", "ord1": "ordinal", "nom1": "nominal"}

    D = compute_gower_distance_matrix(df, col_types)

    # 1. Square matrix
    assert D.shape == (4, 4)
    # 2. Diagonal is zero
    assert np.allclose(np.diag(D), 0.0)
    # 3. Symmetry
    assert np.allclose(D, D.T)
    # 4. Values in [0, 1]
    assert np.all(D >= 0.0) and np.all(D <= 1.0)

def test_euclidean_distance_properties():
    X = np.array([
        [0.0, 0.0],
        [1.0, 0.0],
        [0.0, 2.0]
    ])
    D = compute_euclidean_distance_matrix(X)
    assert D.shape == (3, 3)
    assert np.allclose(np.diag(D), 0.0)
    assert np.allclose(D, D.T)
    assert math.isclose(D[0, 1], 1.0, rel_tol=1e-5)
    assert math.isclose(D[0, 2], 2.0, rel_tol=1e-5)
