import json

from alpr.run import run


def test_run_end_to_end(data_dir, tmp_path):
    out = tmp_path / "reports"
    metrics = run(data_dir, out, radius=800)
    for name in ["near_by_income", "near_by_group", "near_by_density_and_income", "income_gap",
                 "cities", "agency_usage", "sharing_by_kind"]:
        assert (out / f"{name}.csv").exists()
    for fig in ["camera_map", "near_by_income", "near_by_group", "income_gap", "cities",
                "sharing", "agency_usage"]:
        assert (out / "figures" / f"{fig}.png").stat().st_size > 5_000
    saved = json.loads((out / "metrics.json").read_text())
    assert saved["cameras_mapped"] == metrics["cameras_mapped"] == 8
    assert saved["radius_m"] == 800
    assert saved["sources"]["portal_snapshot_generated"] == "2026-12-07"
