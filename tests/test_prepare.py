"""Tests for scripts/prepare_data.py using small fake raw files (no downloads)."""

import importlib.util
import json
from pathlib import Path

import pytest
from shapely.geometry import box

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def prep(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("prepare_data", ROOT / "scripts" / "prepare_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "RAW", tmp_path)
    return mod


def test_read_acs_keeps_county_block_groups_and_blanks_missing(prep, tmp_path):
    (tmp_path / "t.dat").write_text(
        "GEO_ID|B19013_E001|B19013_M001\n"
        "1500000US060855001001|98712|1000\n"
        "1500000US060855001002|-666666666|-222222222\n"
        "1500000US060010001001|50000|100\n"      # Alameda County: dropped
        "1400000US06085500100|70000|100\n")      # a tract, not a block group: dropped
    out = prep.read_acs("t.dat", {"median_income": "B19013_E001"})
    assert out == {"060855001001": {"median_income": 98712.0},
                   "060855001002": {"median_income": None}}


def test_build_cameras_keeps_only_points_inside_county(prep, tmp_path):
    feats = [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-121.9, 37.3]},
         "properties": {"osmId": 1, "osmType": "node", "brand": "Flock Safety",
                        "osmTimestamp": "2026-03-04T05:06:07Z", "direction": 90}},
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-120.0, 37.3]},
         "properties": {"osmId": 2, "osmType": "node"}},
    ]
    (tmp_path / "cameras.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    county = box(-122.0, 37.0, -121.5, 37.5)
    rows = prep.build_cameras(county, lambda pt: "Testville")
    assert len(rows) == 1
    assert rows[0] == {"osm_id": "node/1", "lat": 37.3, "lon": -121.9, "brand": "Flock Safety",
                       "operator": "", "mount": "", "direction": 90, "city": "Testville",
                       "osm_last_edit": "2026-03-04"}


def test_build_agencies_counts_sharing(prep, tmp_path):
    def node(i, name, state, lon, lat, portal=True, **kw):
        props = {"id": i, "name": name, "state": state, "type": "pd", "isPortal": portal,
                 "isInactive": False, "portalSlug": i if portal else None, "cameras": 5,
                 "vehiclesCaptured": 100, "searches": 3, "hotlistHits": 1, "population": 10}
        props.update(kw)
        return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": props}

    nodes = [node("a-ca-pd", "A CA PD", "CA", -121.9, 37.3),
             node("b-ca-pd", "B CA PD", "CA", -118.0, 34.0),
             node("c-nv-pd", "C NV PD", "NV", -115.0, 36.0, portal=False)]
    (tmp_path / "sharing-network-nodes.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": nodes}))
    (tmp_path / "sharing-network-adjacency.json").write_text(
        json.dumps({"a-ca-pd": ["b-ca-pd", "c-nv-pd"], "b-ca-pd": ["a-ca-pd"]}))
    agencies, sharing = prep.build_agencies(box(-122.0, 37.0, -121.5, 37.5))
    assert len(agencies) == 1
    a = agencies[0]
    assert (a["agency_id"], a["shares_with"], a["shares_outside_ca"], a["receives_from"]) == (
        "a-ca-pd", 2, 1, 1)
    assert {s["recipient_state"] for s in sharing} == {"CA", "NV"}
