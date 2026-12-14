"""Static figures for the README (the interactive versions live in app.py)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from .analysis import INCOME_LABELS  # noqa: E402

CAMERA = "#c92a2a"   # red for cameras
COUNTY = "#1c7ed6"   # blue for countywide figures
SAN_JOSE = "#e8590c"  # orange for San Jose
GREY = "#868e96"
INCOME_COLORS = ["#f1f3f5", "#dee2e6", "#ced4da", "#adb5bd", "#868e96"]
KIND_COLORS = {
    "City police": "#1c7ed6",
    "Sheriff": "#74c0fc",
    "University or school police": "#ffa94d",
    "Other (state, DA, task force…)": "#adb5bd",
}


def _style(ax):
    ax.spines[["top", "right"]].set_visible(False)


def _save(fig, path: Path) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _rings(geom):
    polys = geom.geoms if geom.geom_type == "MultiPolygon" else [geom]
    return [np.asarray(p.exterior.coords) for p in polys if not p.is_empty]


def camera_map(bg_rows, county, cities, cameras: pd.DataFrame, path: Path) -> None:
    """Cameras over block groups shaded by median household income."""
    fig, ax = plt.subplots(figsize=(9, 8.2))
    incomes = pd.Series([p.get("median_income") for p, _ in bg_rows], dtype=float)
    bins = [0, 100_000, 150_000, 200_000, 250_000, 1e9]
    cmap = ListedColormap(INCOME_COLORS)
    norm = BoundaryNorm(bins, cmap.N)
    verts, values = [], []
    for (props, geom), inc in zip(bg_rows, incomes):
        for ring in _rings(geom):
            verts.append(ring)
            values.append(inc if not np.isnan(inc) else -1)
    values = np.array(values)
    colors = [cmap(norm(v)) if v >= 0 else (1, 1, 1, 1) for v in values]
    ax.add_collection(PolyCollection(verts, facecolors=colors, edgecolors="white", linewidths=0.15))
    for _, geom in cities:
        ax.add_collection(PolyCollection(_rings(geom), facecolors="none", edgecolors="#495057",
                                         linewidths=0.6))
    ax.add_collection(PolyCollection(_rings(county), facecolors="none", edgecolors="#212529",
                                     linewidths=1.0))
    ax.scatter(cameras["lon"], cameras["lat"], s=3, color=CAMERA, alpha=0.8, lw=0, zorder=3)
    for props, geom in cities:
        if props["city"] in {"San Jose", "Gilroy", "Morgan Hill", "Palo Alto", "Saratoga",
                             "Milpitas", "Sunnyvale", "Mountain View", "Los Gatos", "Cupertino"}:
            pt = geom.representative_point()
            ax.text(pt.x, pt.y, props["city"], fontsize=7.5, ha="center", va="center",
                    color="#212529", zorder=4,
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.7))
    # Crop to the valley and the western hills: the far east of the county is
    # rangeland with almost no residents (and two cameras).
    minx, miny, _, maxy = county.bounds
    maxx = -121.42
    ax.set_xlim(minx - 0.01, maxx)
    ax.set_ylim(miny - 0.01, maxy + 0.01)
    ax.set_aspect(1 / np.cos(np.radians((miny + maxy) / 2)))
    ax.set_axis_off()
    labels = ["Under $100k", "$100k–150k", "$150k–200k", "$200k–250k", "$250k or more"]
    handles = [Patch(fc=c, ec="#adb5bd", label=lab) for c, lab in zip(INCOME_COLORS, labels)]
    handles.append(plt.Line2D([], [], marker="o", ls="", color=CAMERA, ms=4,
                              label=f"License-plate camera ({len(cameras):,})"))
    ax.legend(handles=handles, title="Median household income", loc="upper right",
              fontsize=8, title_fontsize=8, frameon=True, framealpha=0.9)
    ax.set_title("License-plate cameras in Santa Clara County", fontsize=13)
    ax.text(0.0, 0.0, "Cameras: © OpenStreetMap contributors (via DeFlock).  Income: ACS 2019–2023.",
            transform=ax.transAxes, fontsize=7, color=GREY)
    _save(fig, path)


def near_by_income(table: pd.DataFrame, radius: int, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 4.4))
    x = np.arange(5)
    for i, (area, color) in enumerate([("Santa Clara County", COUNTY), ("San Jose", SAN_JOSE)]):
        d = table[table["area"] == area].sort_values("income_fifth")
        if len(d) != 5:
            continue
        bars = ax.bar(x + (i - 0.5) * 0.38, d["pct_near_camera"], 0.38, color=color, label=area)
        ax.bar_label(bars, fmt="%.0f%%", fontsize=8, padding=2)
    ax.set_xticks(x, [f"{lab}\nof neighborhoods" if j in (0, 4) else lab
                      for j, lab in enumerate(INCOME_LABELS)])
    ax.set_ylabel(f"Residents within {radius} m of a camera (%)")
    ax.set_xlabel("Neighbourhoods grouped by median household income (each group ≈ 20% of residents)")
    ax.set_title("Lower-income neighborhoods are much more likely to have a camera nearby")
    ax.set_ylim(0, 100)
    ax.legend(frameon=False)
    _style(ax)
    _save(fig, path)


def near_by_group(table: pd.DataFrame, radius: int, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 4))
    order = table[table["area"] == "Santa Clara County"].sort_values("pct_near_camera")["group"].tolist()
    y = np.arange(len(order))
    for i, (area, color) in enumerate([("Santa Clara County", COUNTY), ("San Jose", SAN_JOSE)]):
        d = table[table["area"] == area].set_index("group").reindex(order)
        if d["pct_near_camera"].isna().all():
            continue
        bars = ax.barh(y + (0.5 - i) * 0.38, d["pct_near_camera"], 0.38, color=color, label=area)
        ax.bar_label(bars, fmt="%.0f%%", fontsize=8, padding=2)
    ax.set_yticks(y, order)
    ax.set_xlabel(f"Share of each group's residents living within {radius} m of a camera (%)")
    ax.set_title("Who lives near a license-plate camera?")
    ax.set_xlim(0, 75)
    ax.legend(frameon=False, loc="lower right")
    _style(ax)
    _save(fig, path)


def income_gap(table: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    styles = {"raw": ("Income only", GREY, -0.12), "adjusted": (
        "Adjusted for density, streets, highway access and city", COUNTY, 0.12)}
    for model, (label, color, off) in styles.items():
        d = table[table["model"] == model].sort_values("income_fifth")
        y = d["income_fifth"] + off
        ax.errorbar(d["points_vs_lowest"], y,
                    xerr=[d["points_vs_lowest"] - d["ci_low"], d["ci_high"] - d["points_vs_lowest"]],
                    fmt="o", color=color, capsize=3, label=label)
    ax.axvline(0, color="#212529", lw=0.8)
    ax.set_yticks(range(2, 6), INCOME_LABELS[1:])
    ax.invert_yaxis()
    ax.set_xlabel("Percentage points fewer residents near a camera than the lowest-income fifth")
    ax.set_title("The income gap shrinks only a little after allowing for density and roads")
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=2)
    _style(ax)
    _save(fig, path)


def cities(table: pd.DataFrame, path: Path) -> None:
    d = table[table["city"] != "Unincorporated"].sort_values("cameras_per_10k_residents")
    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    bars = ax.barh(d["city"], d["cameras_per_10k_residents"], color=CAMERA, alpha=0.85)
    for bar, cams, near in zip(bars, d["cameras_mapped"], d["pct_near_camera"]):
        ax.text(bar.get_width() + 0.6, bar.get_y() + bar.get_height() / 2,
                f"{cams:,.0f} cameras · {near:.0f}% of residents nearby", va="center", fontsize=8)
    ax.set_xlabel("Mapped cameras per 10,000 residents")
    ax.set_title("Camera density varies widely between cities")
    ax.set_xlim(0, d["cameras_per_10k_residents"].max() * 1.7)
    _style(ax)
    _save(fig, path)


def sharing(table: pd.DataFrame, path: Path) -> None:
    d = table.sort_values("total")
    fig, ax = plt.subplots(figsize=(9, 4.8))
    left = np.zeros(len(d))
    for kind, color in KIND_COLORS.items():
        if kind in d:
            ax.barh(d["agency"], d[kind], left=left, color=color, label=kind)
            left += d[kind].to_numpy()
    for y, total in enumerate(d["total"]):
        ax.text(total + 4, y, f"{total}", va="center", fontsize=8)
    ax.set_xlabel("Number of other agencies granted access to this agency's camera data")
    ax.set_title("Who can search each agency's license-plate data?")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    _style(ax)
    _save(fig, path)


def usage(table: pd.DataFrame, path: Path) -> None:
    d = table.sort_values("plates_30d")
    fig, ax = plt.subplots(figsize=(9, 4.6))
    bars = ax.barh(d["agency"], d["plates_30d"] / 1e6, color=COUNTY)
    for bar, cams, searches in zip(bars, d["portal_cameras"], d["searches_30d"]):
        ax.text(bar.get_width() + 0.03, bar.get_y() + bar.get_height() / 2,
                f"{cams} cameras · {searches:,} searches", va="center", fontsize=8)
    ax.set_xlabel("Vehicles detected in the last 30 days (millions)")
    ax.set_title("Police license-plate camera activity, last 30 days")
    ax.set_xlim(0, d["plates_30d"].max() / 1e6 * 1.45)
    _style(ax)
    _save(fig, path)
