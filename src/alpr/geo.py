"""Small geometry helpers: reading Census shapefiles, a local metric projection,
and the "how much of this area is near a camera" calculation.

Santa Clara County is small enough (about 100 km across) that a simple flat
projection centred on the county is accurate to well under 1%, so we don't need
a full projection library.
"""

from __future__ import annotations

import io
import json
import math
import zipfile
from pathlib import Path

import numpy as np
import shapefile  # pyshp
from shapely import affinity
from shapely.geometry import MultiPolygon, Point, Polygon, mapping, shape
from shapely.ops import unary_union

# Centre of Santa Clara County, used for the flat projection.
LAT0 = 37.25
LON0 = -121.75
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(LAT0))


def to_metres(geom):
    """Lon/lat geometry -> metres east/north of the county centre."""
    return affinity.affine_transform(
        geom, [M_PER_DEG_LON, 0, 0, M_PER_DEG_LAT, -LON0 * M_PER_DEG_LON, -LAT0 * M_PER_DEG_LAT]
    )


def to_lonlat(geom):
    """Inverse of :func:`to_metres`."""
    return affinity.affine_transform(
        geom, [1 / M_PER_DEG_LON, 0, 0, 1 / M_PER_DEG_LAT, LON0, LAT0]
    )


def xy_metres(lon, lat):
    """Vectorised lon/lat -> metres, for arrays of points."""
    lon = np.asarray(lon, dtype=float)
    lat = np.asarray(lat, dtype=float)
    return (lon - LON0) * M_PER_DEG_LON, (lat - LAT0) * M_PER_DEG_LAT


def _shape_to_polygon(shp) -> Polygon | MultiPolygon:
    """pyshp shape -> shapely (Multi)Polygon, sorting rings into shells and holes."""
    points = shp.points
    parts = list(shp.parts) + [len(points)]
    rings = [points[parts[i]:parts[i + 1]] for i in range(len(parts) - 1)]
    shells, holes = [], []
    for ring in rings:
        if len(ring) < 4:
            continue
        # Shapefiles store outer rings clockwise, holes counter-clockwise.
        area2 = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:]))
        (shells if area2 < 0 else holes).append(ring)
    polys = []
    for shell in shells:
        sp = Polygon(shell)
        inner = [h for h in holes if sp.contains(Point(h[0]))]
        polys.append(Polygon(shell, inner).buffer(0))
    if not polys:
        return Polygon()
    return polys[0] if len(polys) == 1 else unary_union(polys)


def read_shapefile_zip(path: Path, keep=None) -> list[tuple[dict, Polygon | MultiPolygon]]:
    """Read a zipped shapefile into (attributes, geometry) pairs.

    ``keep`` is an optional function of the attribute dict that decides which
    records to load, so we never build geometry for the whole state.
    """
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        stem = next(n[:-4] for n in names if n.endswith(".shp"))
        reader = shapefile.Reader(
            shp=io.BytesIO(z.read(stem + ".shp")),
            dbf=io.BytesIO(z.read(stem + ".dbf")),
            shx=io.BytesIO(z.read(stem + ".shx")),
        )
        fields = [f[0] for f in reader.fields[1:]]
        out = []
        for i, rec in enumerate(reader.iterRecords()):
            attrs = dict(zip(fields, rec))
            if keep is not None and not keep(attrs):
                continue
            out.append((attrs, _shape_to_polygon(reader.shape(i))))
        return out


def coverage_area(lon, lat, radius_m: float):
    """Union of circles of ``radius_m`` around each point, in metres."""
    x, y = xy_metres(lon, lat)
    if len(x) == 0:
        return Polygon()
    return unary_union([Point(a, b).buffer(radius_m, quad_segs=16) for a, b in zip(x, y)])


def covered_fraction(areas_m, cover) -> np.ndarray:
    """Share of each polygon's area that falls inside ``cover`` (0-1)."""
    out = np.zeros(len(areas_m))
    if cover.is_empty:
        return out
    for i, poly in enumerate(areas_m):
        if poly.is_empty or poly.area == 0 or not poly.intersects(cover):
            continue
        out[i] = poly.intersection(cover).area / poly.area
    return np.clip(out, 0.0, 1.0)


def write_geojson(path: Path, rows: list[tuple[dict, object]], digits: int = 5) -> None:
    """Write (properties, lon/lat geometry) pairs as a compact GeoJSON file."""

    def rnd(obj):
        if isinstance(obj, float):
            return round(obj, digits)
        if isinstance(obj, (list, tuple)):
            return [rnd(o) for o in obj]
        if isinstance(obj, dict):
            return {k: rnd(v) for k, v in obj.items()}
        return obj

    features = [
        {"type": "Feature", "properties": props, "geometry": rnd(mapping(geom))}
        for props, geom in rows
    ]
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features},
                               separators=(",", ":")))


def read_geojson(path: Path) -> list[tuple[dict, object]]:
    data = json.loads(Path(path).read_text())
    return [(f["properties"], shape(f["geometry"])) for f in data["features"]]
