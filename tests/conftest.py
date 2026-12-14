"""A small synthetic county: a 5 x 4 grid of block groups split between two cities.

Income rises from west to east, and cameras are placed only in the two western
(poorest) columns, so the expected answers are easy to reason about.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from shapely.geometry import box

from alpr.geo import write_geojson

LON0, LAT0, STEP = -121.95, 37.25, 0.01
NCOL, NROW = 5, 4
INCOMES = [60_000, 110_000, 160_000, 210_000, 260_000]


def cell(col, row):
    return box(LON0 + col * STEP, LAT0 + row * STEP, LON0 + (col + 1) * STEP, LAT0 + (row + 1) * STEP)


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    d = tmp_path / "data"
    d.mkdir()
    bgs = []
    for col in range(NCOL):
        for row in range(NROW):
            pop = 1000
            props = {
                "geoid": f"06085{col}{row:06d}",
                "city": "Westville" if col < 3 else "Eastburg",
                "land_km2": round(cell(col, row).area * 111.32 * 88.6 * 100, 4) / 100,
                "population": pop,
                "median_income": INCOMES[col],
                "hispanic": 600 if col < 2 else 200,
                "white": 100 if col < 2 else 500,
                "asian": 200,
                "black": 50,
                "other": 50,
                "street_km": 8.0,
                "highway_distance_m": 100.0 if row == 0 else 2000.0,
            }
            bgs.append((props, cell(col, row)))
    write_geojson(d / "block_groups.geojson", bgs)

    west = box(LON0, LAT0, LON0 + 3 * STEP, LAT0 + NROW * STEP)
    east = box(LON0 + 3 * STEP, LAT0, LON0 + NCOL * STEP, LAT0 + NROW * STEP)
    write_geojson(d / "cities.geojson", [({"city": "Eastburg", "land_km2": 3.5}, east),
                                         ({"city": "Westville", "land_km2": 5.3}, west)])
    write_geojson(d / "county.geojson", [({"name": "Test County"}, west.union(east))])

    cams = []
    for col in range(2):
        for row in range(NROW):
            cams.append({"osm_id": f"node/{col}{row}", "lat": LAT0 + (row + 0.5) * STEP,
                         "lon": LON0 + (col + 0.5) * STEP,
                         "brand": "Flock Safety" if row else "", "operator": "", "mount": "pole",
                         "direction": 90, "city": "Westville", "osm_last_edit": "2026-01-01"})
    _write_csv(d / "cameras.csv", cams)

    agencies = [
        {"agency_id": "westville-ca-pd", "agency": "Westville CA PD", "type": "pd", "inactive": False,
         "portal_cameras": 8, "plates_30d": 400_000, "searches_30d": 300, "hotlist_hits_30d": 900,
         "population_served": 12000, "shares_with": 3, "shares_outside_ca": 0, "receives_from": 2},
        {"agency_id": "eastburg-ca-pd", "agency": "Eastburg CA PD", "type": "pd", "inactive": False,
         "portal_cameras": 2, "plates_30d": 0, "searches_30d": 0, "hotlist_hits_30d": 0,
         "population_served": 8000, "shares_with": 1, "shares_outside_ca": 1, "receives_from": 1},
    ]
    _write_csv(d / "agencies.csv", agencies)
    sharing = [
        {"agency_id": "westville-ca-pd", "recipient_id": "eastburg-ca-pd", "recipient": "Eastburg CA PD",
         "recipient_state": "CA", "recipient_type": "pd"},
        {"agency_id": "westville-ca-pd", "recipient_id": "county-ca-so", "recipient": "County CA SO",
         "recipient_state": "CA", "recipient_type": "so"},
        {"agency_id": "westville-ca-pd", "recipient_id": "state-uni-ca", "recipient": "State Uni CA PD",
         "recipient_state": "CA", "recipient_type": "school"},
        {"agency_id": "eastburg-ca-pd", "recipient_id": "faraway-nv-pd", "recipient": "Faraway NV PD",
         "recipient_state": "NV", "recipient_type": "pd"},
    ]
    _write_csv(d / "sharing.csv", sharing)
    (d / "sources.json").write_text(json.dumps({
        "cameras_file_downloaded": "2026-12-13", "portal_snapshot_generated": "2026-12-07",
        "acs": "test", "boundaries": "test"}))
    return d


def _write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
