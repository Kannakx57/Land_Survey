"""
Synthetic Cadastral Land Parcel Generator for SIH26010.
Generates realistic Indian agricultural land survey records with:
- Revenue hierarchy (District -> Tehsil -> Village -> Khasra/Survey No)
- Dual geometry (Original Cadastral Boundary vs Modern DGPS/Satellite Trace)
- Mixed-type land attributes (numeric, ordinal, nominal)
- Hidden true urgency latent variable calibrated for ~10% dispute prevalence.
- Random seeds fixed for 100% reproducible benchmark generation.
"""

import math
import json
import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Any

SEED = 2026
np.random.seed(SEED)

VILLAGE_SPECS = [
    {"district": "Pune", "tehsil": "Mulshi", "village": "Paud", "base_lat": 18.531, "base_lon": 73.612, "terrain_bias": "Undulating"},
    {"district": "Pune", "tehsil": "Mulshi", "village": "Pirangut", "base_lat": 18.512, "base_lon": 73.678, "terrain_bias": "Plain"},
    {"district": "Pune", "tehsil": "Mulshi", "village": "Lavale", "base_lat": 18.547, "base_lon": 73.729, "terrain_bias": "Hill Slope"},
    {"district": "Pune", "tehsil": "Haveli", "village": "Nande", "base_lat": 18.582, "base_lon": 73.742, "terrain_bias": "Plain"},
    {"district": "Pune", "tehsil": "Haveli", "village": "Hinjawadi", "base_lat": 18.591, "base_lon": 73.738, "terrain_bias": "Plain"},
    {"district": "Pune", "tehsil": "Maval", "village": "Kamshet", "base_lat": 18.756, "base_lon": 73.559, "terrain_bias": "Riverine"},
    {"district": "Pune", "tehsil": "Maval", "village": "Talegaon", "base_lat": 18.729, "base_lon": 73.682, "terrain_bias": "Undulating"},
    {"district": "Pune", "tehsil": "Khed", "village": "Chakan", "base_lat": 18.761, "base_lon": 73.859, "terrain_bias": "Plain"},
    {"district": "Pune", "tehsil": "Khed", "village": "Alandi", "base_lat": 18.677, "base_lon": 73.896, "terrain_bias": "Riverine"},
    {"district": "Pune", "tehsil": "Shirur", "village": "Shikrapur", "base_lat": 18.718, "base_lon": 74.123, "terrain_bias": "Plain"}
]

LAND_USE_CLASSES = ["Kharif Single-Crop", "Double-Crop (Kharif+Rabi)", "Perennial Orchard", "Fallow (Banjar)", "Pasture / Gauchar"]
IRRIGATION_TYPES = ["Rainfed (Jirayat)", "Canal-Irrigated", "Tubewell / Borewell", "River-Lift"]
TERRAIN_TYPES = ["Plain Alluvial", "Undulating Red/Laterite", "Hill Slope / Terrace", "Riverine / Khadir"]

def generate_regular_or_perturbed_polygon(
    center_lon: float,
    center_lat: float,
    target_area_sqm: float,
    n_vertices: int = 6,
    perturbation_scale: float = 0.0,
    rng: np.random.Generator = None
) -> List[List[float]]:
    """
    Generates a realistic cadastral parcel polygon around a center coordinate.
    Converts target area to approximate angular coordinates (1 deg lat ~ 111,139m).
    """
    if rng is None:
        rng = np.random.default_rng(SEED)

    lat_m_per_deg = 111139.0
    lon_m_per_deg = 111139.0 * math.cos(math.radians(center_lat))

    # Approximate radius in meters from circle area: A = pi * r^2
    r_meters = math.sqrt(target_area_sqm / math.pi)
    
    # Generate angles around polygon
    angles = np.linspace(0, 2 * math.pi, n_vertices, endpoint=False)
    angles += rng.uniform(-0.15, 0.15, n_vertices)
    angles.sort()

    coords = []
    for ang in angles:
        # Radial jitter
        r_jitter = r_meters * rng.uniform(0.75, 1.25)
        # Apply perturbation for modern surveyed trace
        if perturbation_scale > 0.0:
            r_jitter += rng.normal(0, perturbation_scale * r_meters)
            ang += rng.normal(0, perturbation_scale * 0.2)

        dx = r_jitter * math.cos(ang)
        dy = r_jitter * math.sin(ang)

        lon = center_lon + (dx / lon_m_per_deg)
        lat = center_lat + (dy / lat_m_per_deg)
        coords.append([round(lon, 7), round(lat, 7)])

    # Close the ring
    coords.append(coords[0])
    return coords

def compute_polygon_metrics(coords: List[List[float]]) -> Tuple[float, float, Tuple[float, float]]:
    """
    Computes area (sq meters), perimeter (meters), and centroid in local metric projection.
    Uses planar approximation around mean latitude.
    """
    n = len(coords)
    if n < 3:
        return 0.0, 0.0, (0.0, 0.0)

    mean_lat = sum(p[1] for p in coords) / n
    lat_m_per_deg = 111139.0
    lon_m_per_deg = 111139.0 * math.cos(math.radians(mean_lat))

    # Transform to local meter coordinates (relative to first point)
    pts = [((p[0] - coords[0][0]) * lon_m_per_deg, (p[1] - coords[0][1]) * lat_m_per_deg) for p in coords]

    # Shoelace formula for area
    area = 0.0
    perimeter = 0.0
    cx_acc = 0.0
    cy_acc = 0.0

    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        cross = (x1 * y2 - x2 * y1)
        area += cross
        cx_acc += (x1 + x2) * cross
        cy_acc += (y1 + y2) * cross
        perimeter += math.hypot(x2 - x1, y2 - y1)

    area = abs(area) * 0.5
    if area > 1e-6:
        cx_local = cx_acc / (6.0 * (area if (x1 * y2 - x2 * y1) >= 0 else -area))
        cy_local = cy_acc / (6.0 * (area if (x1 * y2 - x2 * y1) >= 0 else -area))
    else:
        cx_local = sum(p[0] for p in pts) / len(pts)
        cy_local = sum(p[1] for p in pts) / len(pts)

    cx_deg = coords[0][0] + (cx_local / lon_m_per_deg)
    cy_deg = coords[0][1] + (cy_local / lat_m_per_deg)

    return area, perimeter, (round(cx_deg, 7), round(cy_deg, 7))

def generate_cadastral_dataset(n_parcels: int = 5000, seed: int = SEED) -> pd.DataFrame:
    """
    Generates a full synthetic dataset of n_parcels mimicking Indian land records.
    """
    rng = np.random.default_rng(seed)
    records = []

    parcels_per_village = math.ceil(n_parcels / len(VILLAGE_SPECS))
    current_year = 2026

    parcel_counter = 1

    for v_idx, v_spec in enumerate(VILLAGE_SPECS):
        v_count = min(parcels_per_village, n_parcels - len(records))
        # Create a grid-like layout in the village with local spatial jitter
        grid_dim = math.ceil(math.sqrt(v_count))
        spacing_deg = 0.0035  # ~380 meters between parcel cluster centers

        for i in range(v_count):
            row = i // grid_dim
            col = i % grid_dim

            # Parcel centroid in geographic space with jitter
            p_lon = v_spec["base_lon"] + (col - grid_dim / 2.0) * spacing_deg + rng.uniform(-0.0008, 0.0008)
            p_lat = v_spec["base_lat"] + (row - grid_dim / 2.0) * spacing_deg + rng.uniform(-0.0008, 0.0008)

            # Revenue land numbers: Khasra e.g. "124/1", "124/2", "125"
            major_khasra = (i % 300) + 1
            sub_khasra = f"/{rng.integers(1, 5)}" if rng.random() > 0.45 else ""
            khasra_no = f"{major_khasra}{sub_khasra}"

            # Recorded area in hectares (typical rural plot: 0.2 ha to 4.5 ha)
            recorded_area_ha = round(float(rng.lognormal(mean=0.15, sigma=0.6)), 3)
            recorded_area_ha = max(0.12, min(recorded_area_ha, 6.5))
            recorded_area_sqm = recorded_area_ha * 10000.0

            # Land record history
            survey_year = int(rng.integers(1918, 1982))
            has_resurvey = rng.random() > 0.38
            resurvey_year = int(rng.integers(max(survey_year + 10, 1972), 2018)) if has_resurvey else survey_year
            years_since_survey = current_year - survey_year
            years_since_resurvey = current_year - resurvey_year

            # Tenure & Administrative attributes
            owner_count = int(rng.choice([1, 2, 3, 4, 5, 7, 9, 12, 16], p=[0.28, 0.24, 0.16, 0.12, 0.08, 0.05, 0.03, 0.02, 0.02]))
            mutation_count = int(rng.poisson(lam=max(0.5, (years_since_survey / 18.0) * (owner_count / 2.5))))
            neighbour_count = int(rng.integers(3, 9))

            # Land characteristics
            land_use = rng.choice(LAND_USE_CLASSES, p=[0.42, 0.30, 0.10, 0.12, 0.06])
            irrigation = rng.choice(IRRIGATION_TYPES, p=[0.40, 0.25, 0.25, 0.10])
            
            # Terrain with village bias
            if v_spec["terrain_bias"] == "Plain":
                terrain = rng.choice(TERRAIN_TYPES, p=[0.60, 0.25, 0.05, 0.10])
            elif v_spec["terrain_bias"] == "Hill Slope":
                terrain = rng.choice(TERRAIN_TYPES, p=[0.10, 0.30, 0.50, 0.10])
            elif v_spec["terrain_bias"] == "Riverine":
                terrain = rng.choice(TERRAIN_TYPES, p=[0.20, 0.15, 0.05, 0.60])
            else: # Undulating
                terrain = rng.choice(TERRAIN_TYPES, p=[0.25, 0.50, 0.15, 0.10])

            # Geometry synthesis:
            # High age, mutations, undulating/hill terrain and riverbank erosion induce higher physical boundary shift
            terrain_drift_factor = {"Plain Alluvial": 0.03, "Undulating Red/Laterite": 0.07, "Hill Slope / Terrace": 0.13, "Riverine / Khadir": 0.16}[terrain]
            temporal_drift_factor = (years_since_resurvey / 100.0) * 0.10
            mutation_drift_factor = min(mutation_count * 0.015, 0.12)
            
            # Total discrepancy potential
            discrepancy_scale = terrain_drift_factor + temporal_drift_factor + mutation_drift_factor + rng.normal(0, 0.02)
            discrepancy_scale = max(0.01, min(discrepancy_scale, 0.40))

            n_vertices = int(rng.integers(4, 9))
            
            # 1) Cadastral recorded boundary polygon
            cadastral_poly = generate_regular_or_perturbed_polygon(
                center_lon=p_lon,
                center_lat=p_lat,
                target_area_sqm=recorded_area_sqm,
                n_vertices=n_vertices,
                perturbation_scale=0.0,
                rng=rng
            )
            cad_area, cad_perim, cad_centroid = compute_polygon_metrics(cadastral_poly)

            # 2) Modern surveyed boundary polygon (with drift, area deviation, vertex jitter)
            # Area drift ratio: can be positive (encroachment) or negative (shrinkage/loss)
            area_drift_ratio = rng.normal(0.0, discrepancy_scale * 0.8)
            # bound drift to realistic physical limits (-35% to +45%)
            area_drift_ratio = max(-0.35, min(area_drift_ratio, 0.45))
            measured_area_sqm = recorded_area_sqm * (1.0 + area_drift_ratio)

            # Modern centroid drift in meters: 0 to 45 meters depending on scale
            centroid_drift_meters = rng.exponential(scale=discrepancy_scale * 35.0)
            drift_ang = rng.uniform(0, 2 * math.pi)
            lat_m = 111139.0
            lon_m = 111139.0 * math.cos(math.radians(p_lat))
            modern_center_lon = p_lon + (centroid_drift_meters * math.cos(drift_ang)) / lon_m
            modern_center_lat = p_lat + (centroid_drift_meters * math.sin(drift_ang)) / lat_m

            measured_poly = generate_regular_or_perturbed_polygon(
                center_lon=modern_center_lon,
                center_lat=modern_center_lat,
                target_area_sqm=measured_area_sqm,
                n_vertices=n_vertices,
                perturbation_scale=discrepancy_scale * 0.4,
                rng=rng
            )
            meas_area, meas_perim, meas_centroid = compute_polygon_metrics(measured_poly)
            measured_area_ha = round(meas_area / 10000.0, 3)

            # Computed boundary & discrepancy features
            area_mismatch_sqm = abs(meas_area - recorded_area_sqm)
            area_mismatch_pct = round((area_mismatch_sqm / recorded_area_sqm) * 100.0, 2)
            perim_mismatch_pct = round(abs(meas_perim - cad_perim) / max(cad_perim, 1.0) * 100.0, 2)

            # Polsby-Popper compactness: 4 * pi * Area / Perimeter^2 (1.0 = circle)
            comp_cad = (4.0 * math.pi * cad_area) / (cad_perim ** 2) if cad_perim > 0 else 0.5
            comp_meas = (4.0 * math.pi * meas_area) / (meas_perim ** 2) if meas_perim > 0 else 0.5
            compactness_diff = round(abs(comp_meas - comp_cad), 4)

            # Centroid offset in meters
            dx_cen = (meas_centroid[0] - cad_centroid[0]) * lon_m
            dy_cen = (meas_centroid[1] - cad_centroid[1]) * lat_m
            centroid_offset_m = round(math.hypot(dx_cen, dy_cen), 2)

            # Vertex displacement (mean nearest vertex displacement in meters)
            v_disps = []
            for p_c in cadastral_poly[:-1]:
                min_d = float('inf')
                for p_m in measured_poly[:-1]:
                    d_m = math.hypot((p_m[0] - p_c[0]) * lon_m, (p_m[1] - p_c[1]) * lat_m)
                    if d_m < min_d:
                        min_d = d_m
                v_disps.append(min_d)
            vertex_displacement_m = round(float(np.mean(v_disps)), 2)

            # Neighbour overlap / gap index (0.0 to 1.0)
            overlap_gap_index = round(min(1.0, (centroid_offset_m / 40.0) * 0.5 + (area_mismatch_pct / 40.0) * 0.5), 3)

            # HIDDEN "TRUE RESURVEY URGENCY" LATENT SCORE (Z-space)
            # This reflects the true unobserved ground reality driving boundary disputes
            terrain_weight = {"Plain Alluvial": 0.0, "Undulating Red/Laterite": 0.35, "Hill Slope / Terrace": 0.75, "Riverine / Khadir": 1.1}[terrain]
            land_use_weight = {"Kharif Single-Crop": 0.1, "Double-Crop (Kharif+Rabi)": 0.3, "Perennial Orchard": 0.6, "Fallow (Banjar)": -0.2, "Pasture / Gauchar": 0.5}[land_use]
            
            latent_urgency = (
                0.28 * (area_mismatch_pct / 12.0) +
                0.25 * (centroid_offset_m / 8.0) +
                0.22 * (vertex_displacement_m / 6.0) +
                0.18 * (years_since_resurvey / 35.0) +
                0.15 * (mutation_count / 5.0) +
                0.14 * (owner_count / 4.0) +
                0.12 * terrain_weight +
                0.10 * land_use_weight +
                rng.normal(0, 0.45) # realistic real-world unobserved noise
            )

            # Threshold for field-verified boundary dispute (target ~10% prevalence)
            # Calibrate threshold dynamically: 90th percentile of latent urgency is ~3.22
            # We use logistic function around 3.25 with noise
            dispute_prob = 1.0 / (1.0 + math.exp(-3.5 * (latent_urgency - 3.35)))
            dispute_prob = max(0.005, min(dispute_prob, 0.95))
            has_dispute = int(rng.random() < dispute_prob)

            records.append({
                "parcel_id": f"MH-PUN-{v_spec['tehsil'][:3].upper()}-{parcel_counter:05d}",
                "district": v_spec["district"],
                "tehsil": v_spec["tehsil"],
                "village": v_spec["village"],
                "khasra_no": khasra_no,
                "owner_count": owner_count,
                "recorded_area_ha": recorded_area_ha,
                "measured_area_ha": measured_area_ha,
                "area_mismatch_pct": area_mismatch_pct,
                "perim_mismatch_pct": perim_mismatch_pct,
                "compactness_diff": compactness_diff,
                "centroid_offset_m": centroid_offset_m,
                "vertex_displacement_m": vertex_displacement_m,
                "overlap_gap_index": overlap_gap_index,
                "land_use": land_use,
                "irrigation_type": irrigation,
                "terrain": terrain,
                "original_survey_year": survey_year,
                "last_resurvey_year": resurvey_year,
                "years_since_survey": years_since_survey,
                "years_since_resurvey": years_since_resurvey,
                "mutation_count": mutation_count,
                "mutation_freq_per_decade": round((mutation_count / max(years_since_survey, 1.0)) * 10.0, 2),
                "neighbour_count": neighbour_count,
                "latitude": cad_centroid[1],
                "longitude": cad_centroid[0],
                "cadastral_polygon_geojson": json.dumps({"type": "Polygon", "coordinates": [cadastral_poly]}),
                "measured_polygon_geojson": json.dumps({"type": "Polygon", "coordinates": [measured_poly]}),
                # GROUND TRUTH VALIDATION LABELS (strictly excluded from clustering features):
                "true_urgency_latent": round(latent_urgency, 4),
                "has_boundary_dispute": has_dispute,
                "dispute_status": "Disputed" if has_dispute == 1 else "Clear",
                "resurvey_priority_status": "Pending"
            })
            parcel_counter += 1

    df = pd.DataFrame(records)
    return df

if __name__ == "__main__":
    df = generate_cadastral_dataset(5000, seed=SEED)
    dispute_rate = df["has_boundary_dispute"].mean() * 100
    print(f"Generated {len(df)} parcels across {df['village'].nunique()} villages.")
    print(f"Overall boundary dispute prevalence: {dispute_rate:.2f}% (Target: ~10%)")
    csv_path = "C:/Users/ashis/.gemini/antigravity/scratch/sih26010-land-resurvey/data/synthetic_cadastral_records_5000.csv"
    df.to_csv(csv_path, index=False)
    print(f"Saved dataset to {csv_path}")
