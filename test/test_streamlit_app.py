"""Behavior-level smoke tests for the Streamlit demonstration app."""

import pytest
from pathlib import Path

pytestmark = pytest.mark.gui


def test_streamlit_app_starts_and_exposes_workflows():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(Path(__file__).parents[1] / "streamlit_app.py", default_timeout=60).run()

    assert not app.exception
    assert app.title[0].value == "ACCERT Cost Explorer"
    assert app.sidebar.radio[0].options == ["IAT Only", "CRT Only", "Combined IAT + CRT"]


def test_streamlit_app_switches_workflow_without_running_calculation():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(Path(__file__).parents[1] / "streamlit_app.py", default_timeout=60).run()
    app.sidebar.radio[0].set_value("crt_only").run()

    assert not app.exception
    assert app.header[0].value == "CRT Only"
    assert not app.success


def test_streamlit_app_helper_keeps_atb_cases_in_iat_only_only():
    from streamlit_app import _iat_baseline_options

    large_iat = [key for key, _ in _iat_baseline_options("Large Reactor", "iat_only")]
    large_combined = [key for key, _ in _iat_baseline_options("Large Reactor", "iat_crt")]

    assert "nrel_atb_large_advanced" in large_iat
    assert "nrel_atb_large_advanced" not in large_combined


def test_streamlit_component_reuses_the_existing_gui_assets_and_transport():
    from tutorial.gui.streamlit_component import streamlit_component_assets

    html, css, javascript = streamlit_component_assets()

    assert 'id="workflow"' in html
    assert 'id="iatPanel"' in html
    assert 'id="crtPanel"' in html
    assert 'id="runBtn"' in html
    assert "--sidebar: #082f4a" in css
    assert 'fetch("/run"' in javascript
    assert "ACCERT_SUBMIT_WORKFLOW" in javascript
    assert "setTriggerValue('run_payload'" in javascript
    assert "function countryComparisonChart" in javascript
    assert "function renderCombinedResults" in javascript


def test_streamlit_facing_iat_payload_runs_existing_workflow():
    from tutorial.gui.crt_iat_gui import run_workflow

    result = run_workflow(
        {
            "workflow": "iat_only",
            "output_name": "streamlit_test_iat",
            "iat": {
                "input_mode": "occ",
                "reactor_type": "large reactor",
                "countries": ["United States"],
                "country": "United States",
                "year_dollar": 2024,
                "occ_values": [5250.0, 5750.0, 7750.0],
                "scenario_count": 3,
                "baseline_case": "custom",
                "baseline_reactor_type": "custom",
                "adjustment_factor_overrides": {},
            },
            "crt": {"reactor_type": "AP1000"},
            "levers": {"num_orders": 10, "num_NOAK": 8, "itc_percent": 0, "n_itc": 0,
                        "interest_percent": 6, "design_completion_percent": 70,
                        "design_maturity": 1, "proc_exp": 0.5, "N_proc": 3,
                        "ce_exp": 0.5, "N_cons": 5, "ae_exp": 0.5, "N_AE": 4,
                        "standardization_percent": 80, "modularity_code": 0,
                        "bop_grade_code": 0, "rb_grade_code": 0},
        }
    )

    assert result["workflow"] == "iat_only"
    assert result["iat"]["country_results"][0]["country"] == "United States"
    assert len(result["iat"]["comparison_chart"]) == 3
