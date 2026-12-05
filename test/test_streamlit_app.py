"""Behavior-level smoke tests for the Streamlit demonstration app."""

import base64
import copy
import importlib
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

pytestmark = pytest.mark.gui


def _browser_payload() -> dict:
    return {
        "workflow": "iat_only",
        "output_name": "streamlit security test",
        "iat": {
            "input_mode": "occ",
            "reactor_type": "large reactor",
            "countries": ["United States"],
            "adjustment_factor_overrides": {},
            "baseline_reactor_type": "custom",
            "year_dollar": 2025,
            "input_csv": None,
            "csv_content": None,
            "csv_filename": None,
            "electric_output_mwe": 2234,
            "scenario_count": 3,
            "occ_values": [5250.0, 5750.0, 7750.0],
            "baseline_case": "custom",
        },
        "crt": {
            "reactor_type": "AP1000",
            "baseline_csv": None,
            "baseline_csv_content": None,
            "baseline_csv_filename": None,
            "f_22": 250_000_000,
            "f_2321": 150_000_000,
            "land_cost_per_acre_0": 22_000,
            "startup_0": 25,
            "construction_duration_0": 76,
            "total_20s_labor_hours": 51_110_000,
            "staggering_ratio": 0.75,
            "show_levers": False,
        },
        "levers": {
            "num_orders": 10,
            "num_NOAK": 8,
            "itc_percent": 0,
            "n_itc": 0,
            "interest_percent": 6,
            "design_completion_percent": 70,
            "design_maturity": 1,
            "proc_exp": 0.5,
            "N_proc": 3,
            "ce_exp": 0.5,
            "N_cons": 5,
            "ae_exp": 0.5,
            "N_AE": 4,
            "standardization_percent": 80,
            "modularity_code": 0,
            "bop_grade_code": 0,
            "rb_grade_code": 0,
        },
    }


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


def test_streamlit_component_exposes_shared_crt_preset_state_without_resetting_on_render():
    from tutorial.gui.streamlit_component import streamlit_component_assets

    html, _css, javascript = streamlit_component_assets()

    assert 'id="leverPreset"' in html
    assert 'id="leverPresetStatus"' in html
    assert 'function applyLeverPreset(presetId, source = "manual")' in javascript
    assert 'function markLeverPresetModified()' in javascript
    assert 'if (!parentElement.__accertApi)' in javascript
    assert 'parentElement.__accertApi = { render, $, esc, setProcessingStage, setWorkflowStep };' in javascript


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
    assert 'download="${esc(info.download_name || "")}"' in javascript
    assert 'const raw = c.format ? c.format(row[c.key]) : esc(row[c.key] ?? "")' in javascript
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
        "base_case": {"source": "/private/session/uploaded-baseline.csv"},
    }

    prepared = component_result_data(result)

    csv_url = prepared["files"]["IAT CSV"]["url"]
    assert csv_url.startswith("data:text/csv;base64,")
    assert base64.b64decode(csv_url.split(",", 1)[1]) == csv_path.read_bytes()
    assert prepared["crt"]["dashboard_url"].startswith("data:image/png;base64,")
    assert prepared["files"]["IAT CSV"]["download_name"] == "result.csv"
    assert "path" not in prepared["files"]["IAT CSV"]
    assert prepared["base_case"]["source"] == "uploaded-baseline.csv"
    assert result["files"]["IAT CSV"]["url"] == "/outputs/result.csv"


def test_streamlit_payload_rejects_private_fields_and_forged_paths():
    from streamlit_app import sanitize_streamlit_payload

    private_payload = _browser_payload()
    private_payload["iat"]["_prepared_input_csv"] = "/etc/passwd"
    with pytest.raises(ValueError, match="Unsupported IAT field"):
        sanitize_streamlit_payload(private_payload)

    forged_path = _browser_payload()
    forged_path["iat"].update(
        {
            "input_mode": "csv",
            "baseline_case": "AP1000",
            "baseline_reactor_type": "AP1000",
            "input_csv": "/etc/passwd",
        }
    )
    with pytest.raises(ValueError, match="does not match the selected built-in baseline"):
        sanitize_streamlit_payload(forged_path)


@pytest.mark.parametrize(
    "preset_id",
    [
        "default",
        "china_benchmark",
        "us_fast_learning",
        "us_medium_transferability",
        "us_low_transferability",
        "custom",
    ],
)
def test_streamlit_payload_accepts_only_trusted_crt_preset_ids(preset_id):
    from streamlit_app import sanitize_streamlit_payload

    payload = _browser_payload()
    payload["levers"].update({"preset_id": preset_id, "preset_modified": preset_id != "default"})

    sanitized = sanitize_streamlit_payload(payload)

    assert sanitized["levers"]["preset_id"] == preset_id
    assert sanitized["levers"]["preset_modified"] is (preset_id != "default")


def test_streamlit_payload_rejects_unknown_or_private_crt_preset_state():
    from streamlit_app import sanitize_streamlit_payload

    unknown = _browser_payload()
    unknown["levers"].update({"preset_id": "forged", "preset_modified": False})
    with pytest.raises(ValueError, match="Unsupported CRT lever preset"):
        sanitize_streamlit_payload(unknown)

    non_boolean = _browser_payload()
    non_boolean["levers"].update({"preset_id": "default", "preset_modified": "false"})
    with pytest.raises(ValueError, match="preset modified state must be true or false"):
        sanitize_streamlit_payload(non_boolean)

    private_profile = _browser_payload()
    private_profile["levers"]["unit_profile"] = [{"design_completion": 1}]
    with pytest.raises(ValueError, match="Unsupported LEVERS field"):
        sanitize_streamlit_payload(private_profile)


def test_streamlit_payload_keeps_legacy_requests_without_preset_metadata_valid():
    from streamlit_app import sanitize_streamlit_payload

    payload = _browser_payload()
    sanitized = sanitize_streamlit_payload(payload)

    assert "preset_id" not in sanitized["levers"]
    assert "preset_modified" not in sanitized["levers"]


def test_streamlit_payload_derives_packaged_baseline_server_side():
    from streamlit_app import sanitize_streamlit_payload
    from tutorial.gui.crt_iat_gui import REACTOR_CONFIGS

    payload = _browser_payload()
    expected_path = f"src/crt/data/{REACTOR_CONFIGS['AP1000']['baseline_csv']}"
    payload["iat"].update(
        {
            "input_mode": "csv",
            "baseline_case": "AP1000",
            "baseline_reactor_type": "AP1000",
            "input_csv": expected_path,
        }
    )

    sanitized = sanitize_streamlit_payload(payload)

    assert sanitized["iat"]["input_csv"] == expected_path
    assert sanitized is not payload


def test_streamlit_payload_preserves_supported_blank_fixed_cost_defaults():
    from streamlit_app import sanitize_streamlit_payload

    payload = _browser_payload()
    payload["crt"].update(f_22=None, f_2321=None, land_cost_per_acre_0=None, total_20s_labor_hours=None)

    sanitized = sanitize_streamlit_payload(payload)

    assert sanitized["crt"]["f_22"] is None
    assert sanitized["crt"]["f_2321"] is None
    assert sanitized["crt"]["land_cost_per_acre_0"] is None
    assert sanitized["crt"]["total_20s_labor_hours"] is None


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda payload: payload["levers"].update(num_orders=101), "Firm orders must be between"),
        (lambda payload: payload["iat"].update(csv_content="x" * 5_000_001), "Uploaded CSV is too large"),
        (lambda payload: payload["iat"].update(csv_content="x\n" * 10_001), "too many rows"),
        (lambda payload: payload["iat"].update(csv_content="x\r" * 10_001), "too many rows"),
        (lambda payload: payload["iat"].update(csv_filename="x" * 256), "filename is invalid"),
    ],
)
def test_streamlit_payload_limits_public_workloads(mutate, message):
    from streamlit_app import sanitize_streamlit_payload

    payload = _browser_payload()
    mutate(payload)

    with pytest.raises(ValueError, match=message):
        sanitize_streamlit_payload(payload)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda payload: payload["crt"].update(reactor_type="unknown"), "Unsupported CRT reactor type"),
        (lambda payload: payload["levers"].update(itc_percent=101), "ITC percent must be between"),
        (lambda payload: payload["crt"].update(staggering_ratio=-0.1), "Staggering ratio must be between"),
        (lambda payload: payload["iat"].update(occ_values=[-1], scenario_count=1), "Standalone OCC must be between"),
    ],
)
def test_streamlit_payload_validates_result_affecting_numeric_ranges(mutate, message):
    from streamlit_app import sanitize_streamlit_payload

    payload = _browser_payload()
    mutate(payload)

    with pytest.raises(ValueError, match=message):
        sanitize_streamlit_payload(payload)


@pytest.mark.parametrize(
    ("field", "label"),
    [
        ("num_NOAK", "NOAK unit"),
        ("N_proc", "N supply chain"),
        ("N_cons", "N construction"),
        ("N_AE", "N A/E"),
    ],
)
def test_streamlit_payload_rejects_zero_for_positive_only_crt_counts(field, label):
    from streamlit_app import sanitize_streamlit_payload

    payload = _browser_payload()
    payload["levers"][field] = 0

    with pytest.raises(ValueError, match=rf"{label} must be between 1 and"):
        sanitize_streamlit_payload(payload)


def test_streamlit_sessions_receive_distinct_output_directories(tmp_path):
    from streamlit_app import session_output_dir

    first_state = {}
    second_state = {}

    first = session_output_dir(first_state, root=tmp_path)
    second = session_output_dir(second_state, root=tmp_path)

    assert first != second
    assert first.parent == tmp_path
    assert second.parent == tmp_path


def test_streamlit_process_reuses_one_artifact_store_across_reruns():
    import streamlit_app

    first = streamlit_app._streamlit_artifact_store()
    reloaded = importlib.reload(streamlit_app)
    second = reloaded._streamlit_artifact_store()

    assert first is second
    assert first.root == reloaded.STREAMLIT_OUTPUT_ROOT
    assert first.lock is second.lock
    assert first.active_sessions is second.active_sessions


def test_streamlit_session_rejects_a_symlink_artifact_root(tmp_path):
    from streamlit_app import StreamlitInputError, session_output_dir

    outside = tmp_path / "outside"
    outside.mkdir()
    root_link = tmp_path / "artifact-root"
    root_link.symlink_to(outside, target_is_directory=True)

    with pytest.raises(StreamlitInputError, match="artifact directory is not secure"):
        session_output_dir({}, root=root_link)


def test_streamlit_session_cleanup_removes_only_expired_artifacts(tmp_path):
    from streamlit_app import ARTIFACT_TTL_SECONDS, session_output_dir

    stale = tmp_path / ("0" * 32)
    fresh = tmp_path / ("1" * 32)
    stale.mkdir()
    fresh.mkdir()
    old = time.time() - ARTIFACT_TTL_SECONDS - 60
    os.utime(stale, (old, old))

    current = session_output_dir({}, root=tmp_path)

    assert not stale.exists()
    assert fresh.exists()
    assert current.exists()


def test_streamlit_session_cleanup_enforces_root_session_quota(monkeypatch, tmp_path):
    import streamlit_app

    monkeypatch.setattr(streamlit_app, "MAX_ARTIFACT_SESSIONS", 3)
    monkeypatch.setattr(streamlit_app, "MAX_ARTIFACT_BYTES", 1_000_000)
    now = time.time()
    inactive = []
    for index in range(4):
        candidate = tmp_path / f"{index:032x}"
        candidate.mkdir()
        (candidate / "result.csv").write_text(str(index), encoding="utf-8")
        os.utime(candidate, (now + index, now + index))
        inactive.append(candidate)

    current_state = {"component_session_id": "f" * 32}
    current = streamlit_app.session_output_dir(current_state, root=tmp_path)

    remaining = {path.name for path in tmp_path.iterdir() if path.is_dir()}
    assert current.name in remaining
    assert len(remaining) == 3
    assert inactive[0].name not in remaining
    assert inactive[-1].name in remaining


def test_streamlit_session_cleanup_enforces_root_byte_quota(monkeypatch, tmp_path):
    import streamlit_app

    monkeypatch.setattr(streamlit_app, "MAX_ARTIFACT_SESSIONS", 10)
    monkeypatch.setattr(streamlit_app, "MAX_ARTIFACT_BYTES", 10)
    now = time.time()
    old = tmp_path / ("0" * 32)
    recent = tmp_path / ("1" * 32)
    for candidate, modified in ((old, now - 2), (recent, now - 1)):
        candidate.mkdir()
        (candidate / "result.csv").write_bytes(b"12345678")
        os.utime(candidate, (modified, modified))

    current = streamlit_app.session_output_dir(
        {"component_session_id": "f" * 32}, root=tmp_path
    )

    assert current.exists()
    assert not old.exists()
    assert recent.exists()


def test_streamlit_session_cleanup_preserves_another_active_session(monkeypatch, tmp_path):
    import streamlit_app

    monkeypatch.setattr(streamlit_app, "MAX_ARTIFACT_SESSIONS", 1)
    monkeypatch.setattr(streamlit_app, "MAX_ARTIFACT_BYTES", 1)
    active_state = {"component_session_id": "a" * 32}
    competing_state = {"component_session_id": "b" * 32}

    with streamlit_app._session_output_lease(active_state, root=tmp_path) as active:
        (active / "in-progress.csv").write_bytes(b"still-writing")
        competing = streamlit_app.session_output_dir(competing_state, root=tmp_path)

        assert active.exists()
        assert competing.exists()


def test_request_key_is_a_digest_not_raw_uploaded_content():
    from streamlit_app import _request_key

    key = _request_key({"csv_content": "private-marker"})

    assert len(key) == 64
    assert "private-marker" not in key


def test_streamlit_session_keeps_a_bounded_number_of_run_directories(tmp_path):
    from streamlit_app import MAX_SESSION_RUNS, _request_output_dir

    newest = None
    for index in range(MAX_SESSION_RUNS + 3):
        newest = _request_output_dir(tmp_path, f"{index:064x}")

    run_directories = [path for path in tmp_path.iterdir() if path.is_dir()]
    assert len(run_directories) == MAX_SESSION_RUNS
    assert newest in run_directories


def test_concurrent_streamlit_runs_isolate_identical_output_names(tmp_path):
    from tutorial.gui.crt_iat_gui import run_workflow

    payload = _browser_payload()
    payload["output_name"] = "same-name"
    output_dirs = [tmp_path / "first", tmp_path / "second"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda directory: run_workflow(payload, output_dir=directory), output_dirs))

    for result, expected_dir in zip(results, output_dirs, strict=True):
        paths = [Path(info["path"]) for info in result["files"].values()]
        assert paths
        assert all(path.parent == expected_dir for path in paths)


def test_same_session_cache_keeps_artifacts_for_each_distinct_request(tmp_path):
    from streamlit_app import run_streamlit_workflow

    first_payload = _browser_payload()
    first_payload["output_name"] = "same-name"
    first_payload["iat"].update(scenario_count=1, occ_values=[5250.0])
    second_payload = copy.deepcopy(first_payload)
    second_payload["iat"]["occ_values"] = [7750.0]

    first = run_streamlit_workflow(first_payload, tmp_path)
    second = run_streamlit_workflow(second_payload, tmp_path)
    first_again = run_streamlit_workflow(first_payload, tmp_path)

    first_url = first["files"]["IAT CSV (United States)"]["url"]
    second_url = second["files"]["IAT CSV (United States)"]["url"]
    assert first_url != second_url
    assert first_again["files"]["IAT CSV (United States)"]["url"] == first_url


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
    from streamlit_app import StreamlitInputError, process_component_payload

    state = {}

    def runner(_request):
        raise StreamlitInputError("Invalid electric output")

    assert process_component_payload({"workflow": "iat_only"}, state, runner=runner) is True
    assert state["component_result"] is None
    assert state["component_error"] == "Invalid electric output"


def test_component_payload_hides_unexpected_backend_details():
    from streamlit_app import process_component_payload

    state = {}

    def runner(_request):
        raise RuntimeError("private path: /srv/accert/session/output.csv")

    assert process_component_payload({"workflow": "iat_only"}, state, runner=runner) is True
    assert state["component_result"] is None
    assert state["component_error"] == "Analysis failed. Review the inputs and try again."


def test_streamlit_facing_iat_payload_runs_existing_workflow(tmp_path):
    from tutorial.gui.crt_iat_gui import run_workflow

    payload = copy.deepcopy(_browser_payload())
    payload["output_name"] = "streamlit_test_iat"
    result = run_workflow(payload, output_dir=tmp_path)

    assert result["workflow"] == "iat_only"
    assert result["iat"]["country_results"][0]["country"] == "United States"
    assert len(result["iat"]["comparison_chart"]) == 3
