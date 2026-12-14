"""Run the whole analysis: tables, figures and headline numbers in reports/.

Usage:  python -m alpr.run [--data data] [--out reports] [--radius 500]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from . import analysis as A
from . import plots
from .geo import read_geojson


def load(data: Path):
    cameras = A.load_cameras(data / "cameras.csv")
    bg, geoms = A.load_block_groups(data / "block_groups.geojson")
    agencies = pd.read_csv(data / "agencies.csv")
    sharing = pd.read_csv(data / "sharing.csv", keep_default_na=False)
    cities = read_geojson(data / "cities.geojson")
    county = read_geojson(data / "county.geojson")[0][1]
    return cameras, bg, geoms, agencies, sharing, cities, county


def run(data: Path, out: Path, radius: int = A.RADIUS_M) -> dict:
    cameras, bg, geoms, agencies, sharing, cities, county = load(data)
    bg = A.add_coverage(bg, geoms, cameras, radius)
    city_area = pd.Series({p["city"]: p["land_km2"] for p, _ in cities})

    tables = {
        "near_by_income": A.by_income(bg),
        "near_by_group": A.by_group(bg),
        "near_by_density_and_income": A.by_density_and_income(bg).reset_index(names="density"),
        "income_gap": A.income_gap(bg),
        "cities": A.by_city(bg, cameras, agencies, city_area),
        "agency_usage": A.agency_usage(agencies),
        "sharing_by_kind": A.sharing_summary(sharing, agencies),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "figures").mkdir(exist_ok=True)
    for name, table in tables.items():
        table.to_csv(out / f"{name}.csv", index=False)

    fig = out / "figures"
    plots.camera_map(read_geojson(data / "block_groups.geojson"), county, cities, cameras,
                     fig / "camera_map.png")
    plots.near_by_income(tables["near_by_income"], radius, fig / "near_by_income.png")
    plots.near_by_group(tables["near_by_group"], radius, fig / "near_by_group.png")
    plots.income_gap(tables["income_gap"], fig / "income_gap.png")
    plots.cities(tables["cities"], fig / "cities.png")
    plots.sharing(tables["sharing_by_kind"], fig / "sharing.png")
    plots.usage(tables["agency_usage"], fig / "agency_usage.png")

    metrics = A.headline(bg, cameras, agencies, sharing)
    metrics["radius_m"] = radius
    metrics["common_recipients_of_big_sharers"] = A.shared_by_big_agencies(sharing, agencies)
    sources = data / "sources.json"
    if sources.exists():
        metrics["sources"] = json.loads(sources.read_text())
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    return metrics


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", type=Path, default=root / "data")
    ap.add_argument("--out", type=Path, default=root / "reports")
    ap.add_argument("--radius", type=int, default=A.RADIUS_M)
    args = ap.parse_args()
    print(json.dumps(run(args.data, args.out, args.radius), indent=2))


if __name__ == "__main__":
    main()
