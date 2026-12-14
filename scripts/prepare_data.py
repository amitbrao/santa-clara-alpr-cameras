"""Download the source data and build the small files the analysis uses.

Sources (all free, no account or API key needed):

* License-plate camera locations: OpenStreetMap, via the DeFlock project's daily
  US extract published by deflock-data (https://github.com/flockhopper3/deflock-data).
* Police agency statistics and data-sharing lists: the EyesOnFlock snapshot of
  Flock Safety transparency portals, also published by deflock-data.
* Population, race/ethnicity and income by block group: U.S. Census Bureau,
  American Community Survey 2019-2023 5-year estimates (table-based summary file).
* Block group, city and county outlines: U.S. Census Bureau cartographic
  boundary files, 2023.

Raw downloads are cached in data/raw/ (not committed). The outputs in data/ are
small and are committed, so the analysis and dashboard run offline.

Usage:  python scripts/prepare_data.py
"""

from __future__ import annotations

import csv
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from shapely.geometry import Point  # noqa: E402
from shapely.prepared import prep  # noqa: E402

from alpr.geo import read_shapefile_zip, to_metres, write_geojson  # noqa: E402

RAW = ROOT / "data" / "raw"
OUT = ROOT / "data"
USER_AGENT = "santa-clara-alpr-analysis/0.1 (student data science project)"

STATE, COUNTY = "06", "085"
CENSUS_GEO = "https://www2.census.gov/geo/tiger/GENZ2023/shp/"
ACS = "https://www2.census.gov/programs-surveys/acs/summary_file/2023/table-based-SF/data/5YRData/"
DEFLOCK = "https://data.dontgetflocked.com/"
NETWORK = "https://deflockdata.dontgetflocked.com/"

DOWNLOADS = {
    "cameras.geojson": DEFLOCK + "cameras.geojson.gz",
    "sharing-network-nodes.geojson": NETWORK + "sharing-network-nodes.geojson",
    "sharing-network-adjacency.json": NETWORK + "sharing-network-adjacency.json",
    "sharing-network-meta.json": NETWORK + "sharing-network-meta.json",
    "cb_2023_06_bg_500k.zip": CENSUS_GEO + "cb_2023_06_bg_500k.zip",
    "cb_2023_06_place_500k.zip": CENSUS_GEO + "cb_2023_06_place_500k.zip",
    "cb_2023_us_county_500k.zip": CENSUS_GEO + "cb_2023_us_county_500k.zip",
    "acsdt5y2023-b01003.dat": ACS + "acsdt5y2023-b01003.dat",  # total population
    "acsdt5y2023-b19013.dat": ACS + "acsdt5y2023-b19013.dat",  # median household income
    "acsdt5y2023-b03002.dat": ACS + "acsdt5y2023-b03002.dat",  # race and Hispanic origin
    "tl_2023_06085_roads.zip": "https://www2.census.gov/geo/tiger/TIGER2023/ROADS/tl_2023_06085_roads.zip",
}

# Census road classes: S1100 = interstates/freeways, S1200 = other numbered highways,
# S1400 = local and city streets (city arterials are in this class too).
MAJOR_ROADS = {"S1100", "S1200"}
STREETS = {"S1100", "S1200", "S1400"}

# City and town governments (Census "LSAD" codes); leaves out unincorporated places.
CITY_LSAD = {"25", "43"}

# Simplification tolerance for the saved outlines, in degrees (about 5 m).
SIMPLIFY = 0.00005


def download(name: str, url: str) -> Path:
    """Fetch ``url`` into data/raw/``name`` unless it is already there."""
    path = RAW / name
    if path.exists() and path.stat().st_size > 0:
        return path
    RAW.mkdir(parents=True, exist_ok=True)
    print(f"downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                               "Accept-Encoding": "identity"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = resp.read()
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    if data[:2] == b"\x1f\x8b":  # some servers send the .gz without decoding it
        import gzip
        data = gzip.decompress(data)
    path.write_bytes(data)
    time.sleep(1)
    return path


def read_acs(name: str, columns: dict[str, str]) -> dict[str, dict[str, float | None]]:
    """Block-group rows for Santa Clara County from an ACS table-based summary file."""
    prefix = f"1500000US{STATE}{COUNTY}"
    out = {}
    with open(RAW / name, newline="") as f:
        reader = csv.reader(f, delimiter="|")
        header = next(reader)
        idx = {col: header.index(code) for col, code in columns.items()}
        for row in reader:
            if not row[0].startswith(prefix):
                continue
            values = {}
            for col, i in idx.items():
                try:
                    v = float(row[i])
                except ValueError:
                    v = None
                # The Census uses large negative numbers for "not available".
                values[col] = v if v is not None and v >= 0 else None
            out[row[0].split("US", 1)[1]] = values
    return out


def county_outline():
    rows = read_shapefile_zip(RAW / "cb_2023_us_county_500k.zip",
                              keep=lambda a: a["STATEFP"] == STATE and a["COUNTYFP"] == COUNTY)
    assert len(rows) == 1, "Santa Clara County not found"
    return rows[0][1]


def cities_in(county):
    pc = prep(county)
    rows = read_shapefile_zip(RAW / "cb_2023_06_place_500k.zip",
                              keep=lambda a: a["LSAD"] in CITY_LSAD)
    return [(a, g) for a, g in rows if pc.contains(g.representative_point())]


def city_lookup(cities):
    prepared = [(a["NAME"], prep(g)) for a, g in cities]

    def lookup(pt) -> str:
        for name, pg in prepared:
            if pg.contains(pt):
                return name
        return "Unincorporated"

    return lookup


def read_roads():
    """Census road centre lines for the county, in metres: (major roads, all streets)."""
    import io
    import zipfile

    import shapefile
    from shapely.geometry import LineString

    major, streets = [], []
    with zipfile.ZipFile(RAW / "tl_2023_06085_roads.zip") as z:
        stem = next(n[:-4] for n in z.namelist() if n.endswith(".shp"))
        reader = shapefile.Reader(shp=io.BytesIO(z.read(stem + ".shp")),
                                  dbf=io.BytesIO(z.read(stem + ".dbf")),
                                  shx=io.BytesIO(z.read(stem + ".shx")))
        for rec, shp in zip(reader.iterRecords(), reader.iterShapes()):
            if rec["MTFCC"] not in STREETS or len(shp.points) < 2:
                continue
            line = to_metres(LineString(shp.points))
            streets.append(line)
            if rec["MTFCC"] in MAJOR_ROADS:
                major.append(line)
    return major, streets


def road_measures(geom_lonlat, major_tree, major, street_tree, streets):
    """Street length inside a block group (km) and distance to the nearest highway (m)."""
    g = to_metres(geom_lonlat)
    street_km = sum(streets[i].intersection(g).length for i in street_tree.query(g)) / 1000
    near = major_tree.query(g.buffer(5000))
    dist = min((major[i].distance(g) for i in near), default=5000.0)
    return round(street_km, 3), round(min(dist, 5000.0), 1)


def build_block_groups(cities, lookup):
    pop = read_acs("acsdt5y2023-b01003.dat", {"population": "B01003_E001"})
    inc = read_acs("acsdt5y2023-b19013.dat", {"median_income": "B19013_E001"})
    race = read_acs("acsdt5y2023-b03002.dat", {
        "race_total": "B03002_E001",
        "white": "B03002_E003",   # not Hispanic or Latino, White alone
        "black": "B03002_E004",   # not Hispanic or Latino, Black alone
        "asian": "B03002_E006",   # not Hispanic or Latino, Asian alone
        "hispanic": "B03002_E012",
    })
    rows = read_shapefile_zip(RAW / "cb_2023_06_bg_500k.zip",
                              keep=lambda a: a["STATEFP"] == STATE and a["COUNTYFP"] == COUNTY)
    from shapely.strtree import STRtree

    major, streets = read_roads()
    major_tree, street_tree = STRtree(major), STRtree(streets)
    out = []
    for attrs, geom in rows:
        geoid = attrs["GEOID"]
        r = race.get(geoid, {})
        total = r.get("race_total") or 0
        named = sum(r.get(k) or 0 for k in ("white", "black", "asian", "hispanic"))
        props = {
            "geoid": geoid,
            "city": lookup(geom.representative_point()),
            "land_km2": round(attrs["ALAND"] / 1e6, 4),
            "population": int(pop.get(geoid, {}).get("population") or 0),
            "median_income": inc.get(geoid, {}).get("median_income"),
            "hispanic": int(r.get("hispanic") or 0),
            "white": int(r.get("white") or 0),
            "asian": int(r.get("asian") or 0),
            "black": int(r.get("black") or 0),
            "other": int(max(total - named, 0)),
        }
        props["street_km"], props["highway_distance_m"] = road_measures(
            geom, major_tree, major, street_tree, streets)
        out.append((props, geom.simplify(SIMPLIFY, preserve_topology=True)))
    out.sort(key=lambda x: x[0]["geoid"])
    return out


def build_cameras(county, lookup):
    data = json.loads((RAW / "cameras.geojson").read_text())
    pc = prep(county)
    minx, miny, maxx, maxy = county.bounds
    rows = []
    for f in data["features"]:
        lon, lat = f["geometry"]["coordinates"][:2]
        if not (minx <= lon <= maxx and miny <= lat <= maxy):
            continue
        pt = Point(lon, lat)
        if not pc.contains(pt):
            continue
        p = f["properties"]
        rows.append({
            "osm_id": f"{p.get('osmType', 'node')}/{p.get('osmId')}",
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "brand": p.get("brand") or "",
            "operator": p.get("operator") or "",
            "mount": p.get("mountType") or "",
            "direction": p.get("direction") if p.get("direction") is not None else "",
            "city": lookup(pt),
            "osm_last_edit": (p.get("osmTimestamp") or "")[:10],
        })
    rows.sort(key=lambda r: r["osm_id"])
    return rows


def build_agencies(county):
    nodes = {f["properties"]["id"]: (f["properties"], f["geometry"]["coordinates"])
             for f in json.loads((RAW / "sharing-network-nodes.geojson").read_text())["features"]}
    adjacency = json.loads((RAW / "sharing-network-adjacency.json").read_text())
    pc = prep(county.buffer(0.01))
    local = {i: p for i, (p, (lon, lat)) in nodes.items()
             if p.get("isPortal") and pc.contains(Point(lon, lat))}

    def outbound(p):
        return adjacency.get(p["portalSlug"]) or adjacency.get(p["id"]) or []

    inbound = {}
    for src, targets in adjacency.items():
        for t in targets:
            inbound.setdefault(t, set()).add(src)

    agencies, sharing = [], []
    for i, p in sorted(local.items()):
        targets = outbound(p)
        states = [nodes[t][0]["state"] for t in targets if t in nodes]
        agencies.append({
            "agency_id": i,
            "agency": p["name"],
            "type": p["type"],
            "inactive": p["isInactive"],
            "portal_cameras": p["cameras"],
            "plates_30d": p["vehiclesCaptured"],
            "searches_30d": p["searches"],
            "hotlist_hits_30d": p["hotlistHits"],
            "population_served": p["population"],
            "shares_with": len(targets),
            "shares_outside_ca": sum(1 for s in states if s and s != "CA"),
            "receives_from": len(inbound.get(i, set()) | inbound.get(p["portalSlug"], set())),
        })
        for t in targets:
            tp = nodes.get(t, ({"name": t, "state": "", "type": ""}, None))[0]
            sharing.append({"agency_id": i, "recipient_id": t, "recipient": tp["name"],
                            "recipient_state": tp["state"], "recipient_type": tp["type"]})
    return agencies, sharing


def write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    for name, url in DOWNLOADS.items():
        download(name, url)

    county = county_outline()
    cities = cities_in(county)
    lookup = city_lookup(cities)

    write_geojson(OUT / "county.geojson",
                  [({"name": "Santa Clara County"}, county.simplify(SIMPLIFY))])
    write_geojson(OUT / "cities.geojson", sorted(
        [({"city": a["NAME"], "land_km2": round(a["ALAND"] / 1e6, 3)},
          g.simplify(SIMPLIFY, preserve_topology=True)) for a, g in cities],
        key=lambda x: x[0]["city"]))

    bgs = build_block_groups(cities, lookup)
    write_geojson(OUT / "block_groups.geojson", bgs)

    cameras = build_cameras(county, lookup)
    write_csv(OUT / "cameras.csv", cameras)

    agencies, sharing = build_agencies(county)
    write_csv(OUT / "agencies.csv", agencies)
    write_csv(OUT / "sharing.csv", sharing)

    meta = json.loads((RAW / "sharing-network-meta.json").read_text())
    sources = {
        "cameras_file_downloaded": time.strftime("%Y-%m-%d", time.localtime((RAW / "cameras.geojson").stat().st_mtime)),
        "portal_snapshot_generated": meta.get("generatedAt", "")[:10],
        "acs": "American Community Survey 2019-2023 5-year estimates",
        "boundaries": "Census cartographic boundary files 2023",
    }
    (OUT / "sources.json").write_text(json.dumps(sources, indent=2) + "\n")

    print(f"{len(cities)} cities, {len(bgs)} block groups, {len(cameras)} cameras, "
          f"{len(agencies)} agencies, {len(sharing)} sharing links")


if __name__ == "__main__":
    main()
