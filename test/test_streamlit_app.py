"""Behavior-level smoke tests for the Streamlit demonstration app."""

import base64
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.gui


def test_streamlit_app_starts_and_exposes_workflows():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(Path(__file__).parents[1] / "streamlit_app.py", default_timeout=60).run()

    assert not app.exception
    components = app.get("bidi_component")
    assert len(components) == 1
    assert components[0].key == "accert_gui"
    assert components[0].proto.component_name == "accert.shared_gui"
    assert '[data-testid="stVerticalBlock"] { gap: 0; }' in app.markdown[0].value


def test_streamlit_component_preserves_all_workflow_options_and_payload_logic():
    from tutorial.gui.streamlit_component import streamlit_component_assets

    html, _css, javascript = streamlit_component_assets()

    assert '<option value="iat_only">IAT only</option>' in html
    assert '<option value="crt_only">CRT only</option>' in html
    assert '<option value="iat_crt" selected>IAT then CRT</option>' in html
    assert "function payload()" in javascript
    assert 'workflow: $("workflow").value' in javascript
    assert '$("workflow").addEventListener("change", updatePanels)' in javascript


def test_streamlit_component_keeps_atb_cases_in_iat_only_only():
    from tutorial.gui.streamlit_component import streamlit_component_assets

    html, _css, javascript = streamlit_component_assets()

    assert 'value="nrel_atb_large_advanced"' in html
    assert 'value="nrel_atb_smr_conservative"' in html
    assert 'const atbAllowed = $("workflow").value === "iat_only"' in javascript


def test_streamlit_component_reuses_the_existing_gui_assets_and_transport():
    from tutorial.gui.streamlit_component import streamlit_component_assets

    html, css, javascript = streamlit_component_assets()

    assert 'id="workflow"' in html
    assert 'id="iatPanel"' in html
    assert 'id="crtPanel"' in html
    assert 'id="runBtn"' in html
    assert "--sidebar: #082f4a" in css
    assert ":root" not in css
    assert "body {" not in css
    assert css.count(":host {") >= 2
    assert 'fetch("/run"' in javascript
    assert "ACCERT_SUBMIT_WORKFLOW" in javascript
    assert "setTriggerValue('run_payload'" in javascript
    assert "if (!parentElement.__accertApi)" in javascript
    assert 'crt.dashboard_url.startsWith("data:")' in javascript
    assert "function countryComparisonChart" in javascript
    assert 'const tip = row.reference_case ? originalTip : fullTip' in javascript
    assert 'display_foreign_per_kw: isUnitedStates ? 0' in javascript
    assert 'fill="none" stroke="${color}"' in javascript
    assert 'const preferredOrder = ["CRT results CSV", "CRT dashboard"]' in javascript
    assert "function renderCombinedResults" in javascript


def test_streamlit_component_body_and_behavior_are_the_canonical_gui():
    from tutorial.gui.crt_iat_gui import render_gui_html
    from tutorial.gui.streamlit_component import streamlit_component_assets

    canonical = render_gui_html()
    canonical_body = re.search(r"<body>(.*?)</body>", canonical, flags=re.DOTALL).group(1)
    canonical_javascript = re.search(r"<script>(.*?)</script>", canonical_body, flags=re.DOTALL).group(1).strip()
    expected_html = re.sub(r"<script>.*?</script>", "", canonical_body, flags=re.DOTALL).strip()

    html, _css, javascript = streamlit_component_assets()

    assert html == expected_html
    assert canonical_javascript in javascript


def test_component_result_embeds_downloads_without_local_output_routes(tmp_path):
    from streamlit_app import component_result_data

    csv_path = tmp_path / "result.csv"
    png_path = tmp_path / "dashboard.png"
    csv_path.write_text("country,cost\nUnited States,5250\n", encoding="utf-8")
    png_path.write_bytes(b"fake-png")
    result = {
        "files": {
            "IAT CSV": {"path": str(csv_path), "url": "/outputs/result.csv"},
            "CRT dashboard": {"path": str(png_path), "url": "/outputs/dashboard.png"},
        },
        "crt": {"dashboard_url": "/outputs/dashboard.png"},
    }

    prepared = component_result_data(result)

    csv_url = prepared["files"]["IAT CSV"]["url"]
    assert csv_url.startswith("data:text/csv;base64,")
    assert base64.b64decode(csv_url.split(",", 1)[1]) == csv_path.read_bytes()
    assert prepared["crt"]["dashboard_url"].startswith("data:image/png;base64,")
    assert result["files"]["IAT CSV"]["url"] == "/outputs/result.csv"


def test_component_payload_runs_once_for_identical_submissions():
    from streamlit_app import process_component_payload

    calls = []
    payload = {"workflow": "iat_only", "output_name": "repeatable"}
    state = {}

    def runner(request):
        calls.append(request)
        return {"workflow": request["workflow"], "files": {}}

    assert process_component_payload(payload, state, runner=runner) is True
    assert process_component_payload(payload, state, runner=runner) is False
    assert calls == [payload]
    assert state["component_result"]["workflow"] == "iat_only"
    assert state["component_error"] is None


def test_component_payload_returns_calculation_errors_to_the_frontend():
    from streamlit_app import process_component_payload

    state = {}

    def runner(_request):
        raise ValueError("Invalid electric output")

    assert process_component_payload({"workflow": "iat_only"}, state, runner=runner) is True
    assert state["component_result"] is None
    assert state["component_error"] == "Invalid electric output"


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
