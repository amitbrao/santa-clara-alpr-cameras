"""Who lives near Santa Clara County's license-plate cameras, and how the data is used.

The core measure: for each Census block group, the share of its land within
``radius`` metres of a mapped camera. Multiplying by the block group's residents
(and assuming they are spread evenly across it) gives the number of people who
live near a camera. Summing by income or race/ethnicity gives each group's share.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from alpr.geo import coverage_area, covered_fraction, read_geojson, to_metres

RADIUS_M = 500
GROUPS = {
    "hispanic": "Hispanic or Latino",
    "asian": "Asian",
    "white": "White",
    "black": "Black",
    "other": "Other or multiracial",
}
INCOME_LABELS = ["Lowest fifth", "Second", "Middle", "Fourth", "Highest fifth"]


# --- loading ---------------------------------------------------------------

def load_cameras(path) -> pd.DataFrame:
    cams = pd.read_csv(path, dtype={"brand": str, "operator": str, "mount": str},
                       keep_default_na=False)
    cams["brand"] = cams["brand"].replace("", "Unknown")
    return cams


def load_block_groups(path) -> tuple[pd.DataFrame, list]:
    """Block group attributes plus their outlines in metres (same order)."""
    rows = read_geojson(path)
    props = pd.DataFrame([p for p, _ in rows])
    props["median_income"] = pd.to_numeric(props["median_income"], errors="coerce")
    props["density"] = props["population"] / props["land_km2"].clip(lower=0.01)
    props["street_density"] = props["street_km"] / props["land_km2"].clip(lower=0.01)
    return props, [to_metres(g) for _, g in rows]


# --- the coverage measure --------------------------------------------------

def add_coverage(bg: pd.DataFrame, geoms: list, cameras: pd.DataFrame,
                 radius: float = RADIUS_M) -> pd.DataFrame:
    """Add ``near`` (share of land within ``radius`` m of a camera) and ``near_pop``."""
    out = bg.copy()
    cover = coverage_area(cameras["lon"], cameras["lat"], radius)
    out["near"] = covered_fraction(geoms, cover)
    out["near_pop"] = out["near"] * out["population"]
    return out


def share_near(df: pd.DataFrame, weight: str = "population") -> float:
    """Percent of ``weight`` (people of some group) living near a camera."""
    total = df[weight].sum()
    return float((df["near"] * df[weight]).sum() / total * 100) if total else float("nan")


def weighted_groups(values: pd.Series, weights: pd.Series, n: int) -> pd.Series:
    """Split rows into ``n`` groups with (roughly) equal total weight, 1 = lowest value.

    Used for income fifths: each fifth holds about a fifth of the county's
    residents, not a fifth of its block groups.
    """
    order = values.sort_values(kind="mergesort").index
    cum = weights.loc[order].cumsum() / weights.loc[order].sum()
    groups = np.ceil(cum * n).clip(1, n).astype(int)
    return pd.Series(groups.values, index=order).reindex(values.index)


def with_income_fifths(bg: pd.DataFrame) -> pd.DataFrame:
    out = bg[(bg["population"] > 0) & bg["median_income"].notna()].copy()
    out["income_fifth"] = weighted_groups(out["median_income"], out["population"], 5)
    return out


# --- summaries -------------------------------------------------------------

def by_income(bg: pd.DataFrame) -> pd.DataFrame:
    """Share of residents near a camera, by income fifth; countywide and San Jose."""
    rows = []
    for area, df in [("Santa Clara County", bg), ("San Jose", bg[bg["city"] == "San Jose"])]:
        df = with_income_fifths(df)
        for q, g in df.groupby("income_fifth"):
            rows.append({
                "area": area,
                "income_fifth": int(q),
                "label": INCOME_LABELS[int(q) - 1],
                "income_range": f"${g['median_income'].min() / 1000:,.0f}k–${g['median_income'].max() / 1000:,.0f}k",
                "residents": int(g["population"].sum()),
                "pct_near_camera": round(share_near(g), 1),
            })
    return pd.DataFrame(rows)


def by_group(bg: pd.DataFrame) -> pd.DataFrame:
    """Share of each race/ethnicity group living near a camera."""
    rows = []
    for area, df in [("Santa Clara County", bg), ("San Jose", bg[bg["city"] == "San Jose"])]:
        for col, label in GROUPS.items():
            rows.append({"area": area, "group": label, "residents": int(df[col].sum()),
                         "pct_near_camera": round(share_near(df, col), 1)})
    return pd.DataFrame(rows)


def by_density_and_income(bg: pd.DataFrame) -> pd.DataFrame:
    """Coverage by income fifth within thirds of population density.

    If the income gap were only because poorer neighborhoods are more crowded,
    it would vanish when comparing neighborhoods of similar density.
    """
    df = with_income_fifths(bg)
    df["density_third"] = weighted_groups(df["density"], df["population"], 3)
    names = {1: "Least dense third", 2: "Middle third", 3: "Most dense third"}
    table = (df.groupby(["density_third", "income_fifth"])
               .apply(share_near, include_groups=False).round(1).unstack())
    table.index = [names[i] for i in table.index]
    table.columns = INCOME_LABELS[: len(table.columns)]
    return table


def _design(df: pd.DataFrame, controls: bool) -> pd.DataFrame:
    X = pd.get_dummies(df["income_fifth"], prefix="fifth", drop_first=True).astype(float)
    if controls:
        X["log_density"] = np.log(df["density"].clip(lower=1))
        X["log_street_density"] = np.log(df["street_density"].clip(lower=0.1))
        X["near_highway"] = (df["highway_distance_m"] < 500).astype(float)
        X = X.join(pd.get_dummies(df["city"], prefix="city", drop_first=True).astype(float))
    X.insert(0, "const", 1.0)
    return X


def _wls(X: pd.DataFrame, y: pd.Series, w: pd.Series) -> np.ndarray:
    sw = np.sqrt(w.to_numpy(float))
    beta, *_ = np.linalg.lstsq(X.to_numpy(float) * sw[:, None], y.to_numpy(float) * sw, rcond=None)
    return beta


def income_gap(bg: pd.DataFrame, n_boot: int = 300, seed: int = 0) -> pd.DataFrame:
    """How much less likely each income fifth is to live near a camera than the lowest.

    Two versions, both population-weighted linear regressions on block groups:
    "raw" (income only) and "adjusted" (also population density, street density,
    nearness to a highway and which city). 95% intervals come from resampling
    block groups (a bootstrap); neighbouring block groups are alike, so these
    intervals are, if anything, too narrow.
    """
    df = with_income_fifths(bg)
    rng = np.random.default_rng(seed)
    rows = []
    for name, controls in [("raw", False), ("adjusted", True)]:
        X = _design(df, controls)
        cols = [c for c in X.columns if c.startswith("fifth_")]
        est = _wls(X, df["near"], df["population"])[1:1 + len(cols)] * 100
        boots = []
        for _ in range(n_boot):
            idx = rng.integers(0, len(df), len(df))
            b = _wls(X.iloc[idx], df["near"].iloc[idx], df["population"].iloc[idx])
            boots.append(b[1:1 + len(cols)] * 100)
        lo, hi = np.percentile(np.array(boots), [2.5, 97.5], axis=0)
        for c, e, l, h in zip(cols, est, lo, hi):
            q = int(c.split("_")[1])
            rows.append({"model": name, "income_fifth": q, "label": INCOME_LABELS[q - 1],
                         "points_vs_lowest": round(e, 1), "ci_low": round(l, 1), "ci_high": round(h, 1)})
    return pd.DataFrame(rows)


def by_city(bg: pd.DataFrame, cameras: pd.DataFrame, agencies: pd.DataFrame,
            city_area: pd.Series) -> pd.DataFrame:
    """Cameras, coverage and (where a police portal exists) usage for each city."""
    people = bg.groupby("city").agg(residents=("population", "sum"), near=("near_pop", "sum"))
    table = people.join(cameras.groupby("city").size().rename("cameras_mapped")).fillna(0)
    table["land_km2"] = city_area.reindex(table.index)
    table["cameras_per_10k_residents"] = table["cameras_mapped"] / table["residents"] * 1e4
    table["pct_near_camera"] = table["near"] / table["residents"] * 100

    police = agencies.assign(city=agencies["agency"].str.replace(r" CA (PD|SO)$", "", regex=True))
    police = police[police["type"] == "pd"].set_index("city")
    table = table.join(police[["portal_cameras", "plates_30d", "hotlist_hits_30d", "shares_with"]])
    table = table.drop(columns="near").sort_values("cameras_per_10k_residents", ascending=False)
    table.index.name = "city"
    return table.round(1).reset_index()


def agency_usage(agencies: pd.DataFrame) -> pd.DataFrame:
    """Per-agency figures from the transparency portals (last 30 days).

    Rates such as plates per camera or hits per 1,000 plates are deliberately
    left out: portals count "vehicles detected" as unique plates, so an agency
    with more cameras sees the same car more often and looks less busy per
    camera, and agencies appear to count hotlist hits differently.
    """
    a = agencies[(agencies["portal_cameras"] > 0) & (agencies["plates_30d"] > 0)].copy()
    a["searches_per_day"] = a["searches_30d"] / 30
    cols = ["agency", "portal_cameras", "plates_30d", "hotlist_hits_30d", "searches_30d",
            "searches_per_day", "shares_with", "shares_outside_ca", "receives_from"]
    return a[cols].sort_values("plates_30d", ascending=False).round(1).reset_index(drop=True)


def sharing_summary(sharing: pd.DataFrame, agencies: pd.DataFrame) -> pd.DataFrame:
    """For each agency: how many others it shares with, by kind of recipient."""
    kinds = {"pd": "City police", "so": "Sheriff", "school": "University or school police"}
    s = sharing.assign(kind=sharing["recipient_type"].map(kinds).fillna("Other (state, DA, task force…)"))
    table = s.groupby(["agency_id", "kind"]).size().unstack(fill_value=0)
    names = agencies.set_index("agency_id")["agency"]
    table.index = names.reindex(table.index)
    table["total"] = table.sum(axis=1)
    table["outside_california"] = (s[s["recipient_state"].ne("CA") & s["recipient_state"].ne("")]
                                   .groupby("agency_id").size()
                                   .reindex(names.index).fillna(0).astype(int)
                                   .rename(index=names).reindex(table.index).fillna(0).astype(int))
    table.index.name = "agency"
    return table.sort_values("total", ascending=False).reset_index()


def shared_by_big_agencies(sharing: pd.DataFrame, agencies: pd.DataFrame, min_list: int = 250) -> dict:
    """Recipients common to every agency with a long (>= ``min_list``) sharing list."""
    big = agencies.loc[agencies["shares_with"] >= min_list, "agency_id"].tolist()
    sets = [set(sharing.loc[sharing["agency_id"] == a, "recipient_id"]) for a in big]
    common = set.intersection(*sets) if sets else set()
    return {"agencies": big, "common_recipients": len(common)}


def headline(bg, cameras, agencies, sharing) -> dict:
    """The numbers quoted in the README."""
    inc = by_income(bg)
    county = inc[inc["area"] == "Santa Clara County"].set_index("income_fifth")["pct_near_camera"]
    sj = inc[inc["area"] == "San Jose"].set_index("income_fifth")["pct_near_camera"]
    grp = by_group(bg).set_index(["area", "group"])["pct_near_camera"]
    usage = agencies[agencies["plates_30d"] > 0]
    return {
        "cameras_mapped": int(len(cameras)),
        "flock_share_pct": round(float((cameras["brand"] == "Flock Safety").mean() * 100), 1),
        "residents": int(bg["population"].sum()),
        "pct_residents_near_camera": round(share_near(bg), 1),
        "pct_near_lowest_income_fifth": float(county[1]),
        "pct_near_highest_income_fifth": float(county[5]),
        "san_jose_pct_near_lowest_fifth": float(sj.get(1, float("nan"))),
        "san_jose_pct_near_highest_fifth": float(sj.get(5, float("nan"))),
        "pct_near_by_group_county": {g: float(grp[("Santa Clara County", g)]) for g in GROUPS.values()},
        "portal_agencies": int(len(agencies)),
        "portal_cameras_total": int(agencies["portal_cameras"].sum()),
        "plates_30d_total": int(usage["plates_30d"].sum()),
        "hotlist_hits_30d_total": int(usage["hotlist_hits_30d"].sum()),
        "max_shares_with": int(agencies["shares_with"].max()),
        "sharing_links_outside_ca": int(agencies["shares_outside_ca"].sum()),
        "radius_m": RADIUS_M,
    }
