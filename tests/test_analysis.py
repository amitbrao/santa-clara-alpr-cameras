import numpy as np
import pandas as pd
import pytest

from alpr import analysis as A


@pytest.fixture
def loaded(data_dir):
    cams = A.load_cameras(data_dir / "cameras.csv")
    bg, geoms = A.load_block_groups(data_dir / "block_groups.geojson")
    agencies = pd.read_csv(data_dir / "agencies.csv")
    sharing = pd.read_csv(data_dir / "sharing.csv", keep_default_na=False)
    return cams, bg, geoms, agencies, sharing


def test_load_cameras_fills_unknown_brand(loaded):
    cams = loaded[0]
    assert (cams["brand"] == "Unknown").sum() == 2
    assert len(cams) == 8


def test_weighted_groups_balance_people_not_rows():
    values = pd.Series([1, 2, 3, 4])
    weights = pd.Series([1, 1, 1, 3])  # the richest row holds half the people
    groups = A.weighted_groups(values, weights, 2)
    assert groups.tolist() == [1, 1, 1, 2]


def test_coverage_is_full_where_cameras_are_and_zero_far_away(loaded):
    cams, bg, geoms, *_ = loaded
    out = A.add_coverage(bg, geoms, cams, radius=800)
    west = out[out["median_income"] == 60_000]
    east = out[out["median_income"] == 260_000]
    assert (west["near"] > 0.95).all()
    assert (east["near"] == 0).all()
    assert np.allclose(out["near_pop"], out["near"] * out["population"])


def test_share_near_and_groups(loaded):
    cams, bg, geoms, *_ = loaded
    out = A.add_coverage(bg, geoms, cams, radius=800)
    total = A.share_near(out)
    assert 40 < total < 60  # two of five columns covered, plus a little spill-over
    grp = A.by_group(out).set_index(["area", "group"])["pct_near_camera"]
    # Hispanic residents are concentrated in the covered west, White residents in the east.
    assert grp[("Santa Clara County", "Hispanic or Latino")] > grp[("Santa Clara County", "White")]
    assert A.share_near(out.assign(population=0)) != A.share_near(out.assign(population=0))  # NaN


def test_by_income_falls_with_income(loaded):
    cams, bg, geoms, *_ = loaded
    out = A.add_coverage(bg, geoms, cams, radius=800)
    inc = A.by_income(out)
    county = inc[inc["area"] == "Santa Clara County"].sort_values("income_fifth")
    assert county["pct_near_camera"].is_monotonic_decreasing
    assert county["pct_near_camera"].iloc[0] > 95
    assert county["pct_near_camera"].iloc[-1] == 0
    assert county["residents"].sum() == 20_000


def test_by_density_and_income_shape(loaded):
    cams, bg, geoms, *_ = loaded
    out = A.add_coverage(bg, geoms, cams, radius=800)
    table = A.by_density_and_income(out)
    assert table.shape[1] == 5
    assert table.iloc[:, 0].min() > table.iloc[:, -1].max()


def test_income_gap_is_negative_with_intervals(loaded):
    cams, bg, geoms, *_ = loaded
    out = A.add_coverage(bg, geoms, cams, radius=800)
    gap = A.income_gap(out, n_boot=50)
    raw = gap[gap["model"] == "raw"].set_index("income_fifth")
    assert raw.loc[5, "points_vs_lowest"] < -90
    assert (gap["ci_low"] <= gap["points_vs_lowest"] + 1e-9).all()
    assert (gap["points_vs_lowest"] <= gap["ci_high"] + 1e-9).all()
    assert set(gap["model"]) == {"raw", "adjusted"}


def test_by_city(loaded, data_dir):
    cams, bg, geoms, agencies, _ = loaded
    out = A.add_coverage(bg, geoms, cams, radius=800)
    area = pd.Series({"Westville": 5.3, "Eastburg": 3.5})
    table = A.by_city(out, cams, agencies, area).set_index("city")
    assert table.loc["Westville", "cameras_mapped"] == 8
    assert table.loc["Eastburg", "cameras_mapped"] == 0
    assert table.loc["Westville", "cameras_per_10k_residents"] == pytest.approx(8 / 12000 * 1e4, abs=0.1)
    assert table.loc["Westville", "portal_cameras"] == 8


def test_agency_usage_skips_inactive_portals(loaded):
    agencies = loaded[3]
    usage = A.agency_usage(agencies)
    assert usage["agency"].tolist() == ["Westville CA PD"]
    assert usage.loc[0, "searches_per_day"] == 10.0


def test_sharing_summary_counts_kinds_and_out_of_state(loaded):
    *_, agencies, sharing = loaded
    s = A.sharing_summary(sharing, agencies).set_index("agency")
    assert s.loc["Westville CA PD", "total"] == 3
    assert s.loc["Westville CA PD", "outside_california"] == 0
    assert s.loc["Eastburg CA PD", "outside_california"] == 1
    common = A.shared_by_big_agencies(sharing, agencies, min_list=1)
    assert common == {"agencies": ["westville-ca-pd", "eastburg-ca-pd"], "common_recipients": 0}


def test_headline(loaded):
    cams, bg, geoms, agencies, sharing = loaded
    out = A.add_coverage(bg, geoms, cams, radius=800)
    h = A.headline(out, cams, agencies, sharing)
    assert h["cameras_mapped"] == 8
    assert h["flock_share_pct"] == 75.0
    assert h["pct_near_lowest_income_fifth"] > h["pct_near_highest_income_fifth"]
    assert h["sharing_links_outside_ca"] == 1
