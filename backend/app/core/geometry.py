"""
Planar Cadastral Geometry Engine.
High-precision polygon metrics without heavy C-dependencies:
- Shoelace area (sq meters)
- Perimeter & Polsby-Popper compactness ratio
- Planar centroid calculation with spherical-to-metric projection
- Vertex displacement (mean nearest-vertex distance)
- Hausdorff distance between cadastral recorded boundary and modern survey trace
- Bounding box intersection and overlap index
"""

import math
from typing import List, Tuple, Dict, Any
import numpy as np

LAT_METERS_PER_DEG = 111139.0

def get_metric_scales(lat: float) -> Tuple[float, float]:
    """Returns (meters_per_deg_lon, meters_per_deg_lat) at given latitude."""
    rad = math.radians(lat)
    return LAT_METERS_PER_DEG * math.cos(rad), LAT_METERS_PER_DEG

def polygon_area_and_perimeter(coords: List[List[float]]) -> Tuple[float, float]:
    """
    Computes area (in sq meters) and perimeter (in meters) for a polygon ring.
    Coordinates are assumed [lon, lat].
    """
    if len(coords) < 3:
        return 0.0, 0.0

    mean_lat = sum(c[1] for c in coords) / len(coords)
    lon_scale, lat_scale = get_metric_scales(mean_lat)

    pts = [(c[0] * lon_scale, c[1] * lat_scale) for c in coords]

    area = 0.0
    perimeter = 0.0
    n = len(pts)

    for i in range(n - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        area += (x1 * y2 - x2 * y1)
        perimeter += math.hypot(x2 - x1, y2 - y1)

    area = abs(area) * 0.5
    return area, perimeter

def polygon_centroid(coords: List[List[float]]) -> Tuple[float, float]:
    """
    Computes geographic centroid [lon, lat] of a closed polygon.
    """
    if len(coords) < 3:
        return (coords[0][0], coords[0][1]) if coords else (0.0, 0.0)

    area = 0.0
    cx = 0.0
    cy = 0.0
    n = len(coords)

    for i in range(n - 1):
        x1, y1 = coords[i][0], coords[i][1]
        x2, y2 = coords[i + 1][0], coords[i + 1][1]
        cross = (x1 * y2 - x2 * y1)
        area += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross

    area *= 0.5
    if abs(area) < 1e-12:
        return (sum(c[0] for c in coords) / n, sum(c[1] for c in coords) / n)

    return (cx / (6.0 * area), cy / (6.0 * area))

def polsby_popper_compactness(area_sqm: float, perimeter_m: float) -> float:
    """
    Computes Polsby-Popper score: 4 * pi * Area / Perimeter^2.
    Value is 1.0 for a perfect circle, approaches 0 for highly convoluted shapes.
    """
    if perimeter_m <= 0 or area_sqm <= 0:
        return 0.0
    return min(1.0, max(0.0, (4.0 * math.pi * area_sqm) / (perimeter_m ** 2)))

def vertex_displacement_metrics(
    ring_a: List[List[float]],
    ring_b: List[List[float]]
) -> Dict[str, float]:
    """
    Computes mean vertex displacement and directed/undirected Hausdorff distances
    between original boundary ring_a and modern survey ring_b in meters.
    """
    if not ring_a or not ring_b:
        return {"mean_displacement_m": 0.0, "hausdorff_distance_m": 0.0}

    mean_lat = (sum(c[1] for c in ring_a) / len(ring_a) + sum(c[1] for c in ring_b) / len(ring_b)) / 2.0
    lon_scale, lat_scale = get_metric_scales(mean_lat)

    pts_a = np.array([[c[0] * lon_scale, c[1] * lat_scale] for c in ring_a[:-1] or ring_a])
    pts_b = np.array([[c[0] * lon_scale, c[1] * lat_scale] for c in ring_b[:-1] or ring_b])

    # Pairwise euclidean distances
    diff = pts_a[:, np.newaxis, :] - pts_b[np.newaxis, :, :]
    dists = np.linalg.norm(diff, axis=2)

    # For each vertex in A, find closest in B
    min_a_to_b = dists.min(axis=1)
    # For each vertex in B, find closest in A
    min_b_to_a = dists.min(axis=0)

    mean_displacement = float(np.mean(min_a_to_b))
    hausdorff = float(max(np.max(min_a_to_b), np.max(min_b_to_a)))

    return {
        "mean_displacement_m": round(mean_displacement, 3),
        "hausdorff_distance_m": round(hausdorff, 3)
    }

def centroid_offset_distance(c1: Tuple[float, float], c2: Tuple[float, float]) -> float:
    """Distance between two centroids [lon, lat] in meters."""
    mean_lat = (c1[1] + c2[1]) / 2.0
    lon_scale, lat_scale = get_metric_scales(mean_lat)
    dx = (c2[0] - c1[0]) * lon_scale
    dy = (c2[1] - c1[1]) * lat_scale
    return round(math.hypot(dx, dy), 3)
