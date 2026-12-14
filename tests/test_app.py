"""Headless runs of the Streamlit dashboard on the committed data snapshot."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture(scope="module")
def app():
    at = AppTest.from_file(str(APP), default_timeout=180).run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def test_dashboard_renders(app):
    labels = [m.label for m in app.metric]
    assert labels[0] == "Cameras mapped"
    assert len(app.tabs) == 5


def test_radius_slider_changes_coverage(app):
    before = float(app.metric[1].value.rstrip("%"))
    app.sidebar.slider[0].set_value(250).run()
    assert not app.exception
    after = float(app.metric[1].value.rstrip("%"))
    assert after < before


def test_map_filters_work(app):
    app.selectbox[0].set_value("Gilroy").run()
    app.checkbox[0].check().run()
    assert not app.exception
