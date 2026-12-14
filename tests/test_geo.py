import io
import math
import zipfile

import numpy as np
import shapefile
from shapely.geometry import Point, box

from alpr.geo import (coverage_area, covered_fraction, read_geojson, read_shapefile_zip,
                      to_lonlat, to_metres, write_geojson, xy_metres)


def test_projection_round_trip_and_scale():
    sq = box(-121.9, 37.2, -121.89, 37.21)
    back = to_lonlat(to_metres(sq))
    assert np.allclose(np.array(back.exterior.coords), np.array(sq.exterior.coords))
    # 0.01 degrees of latitude is about 1.1 km.
    m = to_metres(sq)
    assert abs((m.bounds[3] - m.bounds[1]) - 1105.7) < 2


def test_xy_metres_matches_geometry_projection():
    x, y = xy_metres([-121.9], [37.2])
    p = to_metres(Point(-121.9, 37.2))
    assert math.isclose(x[0], p.x) and math.isclose(y[0], p.y)


def test_coverage_area_is_union_of_circles():
    one = coverage_area([-121.9], [37.2], 100)
    assert abs(one.area - math.pi * 100 ** 2) / (math.pi * 100 ** 2) < 0.01
    # Two cameras at the same spot don't double count.
    two = coverage_area([-121.9, -121.9], [37.2, 37.2], 100)
    assert math.isclose(one.area, two.area, rel_tol=1e-6)
    assert coverage_area([], [], 100).is_empty


def test_covered_fraction():
    left_half = box(0, 0, 50, 100)
    polys = [box(0, 0, 100, 100), box(200, 200, 300, 300), box(0, 0, 0, 0)]
    frac = covered_fraction(polys, left_half)
    assert np.allclose(frac, [0.5, 0.0, 0.0])
    assert np.allclose(covered_fraction(polys, box(0, 0, 0, 0).buffer(0)), 0)


def _zip_shapefile(polys_with_holes):
    shp, shx, dbf = io.BytesIO(), io.BytesIO(), io.BytesIO()
    w = shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shapefile.POLYGON)
    w.field("NAME", "C")
    for name, shell, hole in polys_with_holes:
        rings = [shell] + ([hole] if hole else [])
        w.poly(rings)
        w.record(name)
    w.close()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for ext, b in [("shp", shp), ("shx", shx), ("dbf", dbf)]:
            z.writestr(f"test.{ext}", b.getvalue())
    return buf


def test_read_shapefile_zip_handles_holes_and_filter(tmp_path):
    # Shapefile convention: outer ring clockwise, hole counter-clockwise.
    shell = [(0, 0), (0, 10), (10, 10), (10, 0), (0, 0)]
    hole = [(4, 4), (6, 4), (6, 6), (4, 6), (4, 4)]
    path = tmp_path / "t.zip"
    path.write_bytes(_zip_shapefile([("A", shell, hole), ("B", shell, None)]).getvalue())
    rows = read_shapefile_zip(path)
    areas = {a["NAME"]: g.area for a, g in rows}
    assert areas == {"A": 96.0, "B": 100.0}
    only_b = read_shapefile_zip(path, keep=lambda a: a["NAME"] == "B")
    assert [a["NAME"] for a, _ in only_b] == ["B"]


def test_geojson_round_trip(tmp_path):
    path = tmp_path / "x.geojson"
    write_geojson(path, [({"name": "a"}, box(-121.9, 37.2, -121.8, 37.3))])
    (props, geom), = read_geojson(path)
    assert props == {"name": "a"}
    assert math.isclose(geom.area, 0.01, rel_tol=1e-6)
