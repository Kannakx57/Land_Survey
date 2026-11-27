import math
import pytest
from app.core.geometry import (
    polygon_area_and_perimeter,
    polsby_popper_compactness,
    vertex_displacement_metrics,
    centroid_offset_distance
)

def test_polygon_area_and_perimeter():
    # Regular 100m x 100m square (approx 0.0009 deg)
    coords = [
        [73.60, 18.50],
        [73.6009, 18.50],
        [73.6009, 18.5009],
        [73.60, 18.5009],
        [73.60, 18.50]
    ]
    area, perim = polygon_area_and_perimeter(coords)
    assert area > 8000 and area < 12000
    assert perim > 350 and perim < 450

def test_polsby_popper_compactness():
    # Square has compactness = 4 * pi * s^2 / (4s)^2 = pi / 4 ~ 0.785
    comp = polsby_popper_compactness(10000.0, 400.0)
    assert math.isclose(comp, math.pi / 4.0, rel_tol=0.01)

def test_vertex_displacement():
    ring_a = [[73.60, 18.50], [73.61, 18.50], [73.61, 18.51], [73.60, 18.50]]
    ring_b = [[73.60, 18.50], [73.61, 18.50], [73.61, 18.51], [73.60, 18.50]]
    res = vertex_displacement_metrics(ring_a, ring_b)
    assert res["mean_displacement_m"] == 0.0
    assert res["hausdorff_distance_m"] == 0.0
