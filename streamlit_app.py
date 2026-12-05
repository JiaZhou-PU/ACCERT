"""Streamlit host for the canonical ACCERT IAT/CRT browser interface.

Run from the repository root with::

    python -m streamlit run streamlit_app.py

The interface itself comes from ``tutorial.gui.crt_iat_gui``. This module
only bridges Streamlit session events to the existing ``run_workflow``
calculation entry point and makes generated files browser-downloadable.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import math
import mimetypes
import os
import re
import secrets
import shutil
import stat
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Mapping, MutableMapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import streamlit as st

REPO_ROOT = Path(__file__).resolve().parent
SRC_PATH = REPO_ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from tutorial.gui.crt_iat_gui import (
    DEFAULT_IAT_FACTORS,
    IAT_FACTOR_FIELDS,
    NREL_ATB_CASES,
    REACTOR_CONFIGS,
    run_workflow,
)
from crt.presets import CRT_PRESETS
from tutorial.gui.streamlit_component import streamlit_component_assets

MAX_UPLOAD_BYTES = 5_000_000
MAX_UPLOAD_ROWS = 10_000
MAX_FIRM_ORDERS = 100
MAX_PAYLOAD_BYTES = 11_000_000
MAX_SESSION_RUNS = 20
MAX_ARTIFACT_SESSIONS = 64
MAX_ARTIFACT_BYTES = 512 * 1024 * 1024
ARTIFACT_TTL_SECONDS = 24 * 60 * 60


class _ArtifactStore:
    """Process-shared artifact state reused by every Streamlit script rerun."""

    def __init__(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="accert-streamlit-")).resolve()
        self.lock = threading.RLock()
        self.active_sessions: set[Path] = set()


@st.cache_resource
def _streamlit_artifact_store() -> _ArtifactStore:
    """Return one root, lock, and lease registry for the Streamlit process."""
    return _ArtifactStore()


_ARTIFACT_STORE = _streamlit_artifact_store()
STREAMLIT_OUTPUT_ROOT = _ARTIFACT_STORE.root
_ARTIFACT_CLEANUP_LOCK = _ARTIFACT_STORE.lock
_ACTIVE_SESSION_DIRS = _ARTIFACT_STORE.active_sessions

_TOP_LEVEL_FIELDS = {"workflow", "output_name", "iat", "crt", "levers"}
_IAT_FIELDS = {
    "input_mode", "reactor_type", "countries", "adjustment_factor_overrides",
    "baseline_reactor_type", "year_dollar", "input_csv", "csv_content",
    "csv_filename", "electric_output_mwe", "scenario_count", "occ_values",
    "baseline_case",
}
_CRT_FIELDS = {
    "reactor_type", "baseline_csv", "baseline_csv_content", "baseline_csv_filename",
    "f_22", "f_2321", "land_cost_per_acre_0", "startup_0",
    "construction_duration_0", "total_20s_labor_hours", "staggering_ratio",
    "show_levers",
}
_LEVER_FIELDS = {
    "num_orders", "num_NOAK", "itc_percent", "n_itc", "interest_percent",
    "design_completion_percent", "design_maturity", "proc_exp", "N_proc",
    "ce_exp", "N_cons", "ae_exp", "N_AE", "standardization_percent",
    "modularity_code", "bop_grade_code", "rb_grade_code",
    "preset_id", "preset_modified",
}


class StreamlitInputError(ValueError):
    """Safe, user-facing validation error at the Streamlit boundary."""


def _data_url(path: Path) -> str:
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{media_type};base64,{encoded}"


def component_result_data(result: dict[str, Any]) -> dict[str, Any]:
    """Copy a workflow result and replace local output URLs with data URLs."""
    prepared = copy.deepcopy(result)
    url_replacements: dict[str, str] = {}
    for info in prepared.get("files", {}).values():
        path_value = info.pop("path", None)
        if not path_value:
            continue
        path = Path(path_value)
        if not path.is_file():
            continue
        old_url = str(info.get("url") or "")
        embedded_url = _data_url(path)
        info["url"] = embedded_url
        info["download_name"] = path.name
        if old_url:
            url_replacements[old_url] = embedded_url

    crt = prepared.get("crt")
    if isinstance(crt, dict):
        dashboard_url = str(crt.get("dashboard_url") or "")
        if dashboard_url in url_replacements:
            crt["dashboard_url"] = url_replacements[dashboard_url]
    base_case = prepared.get("base_case")
    if isinstance(base_case, dict):
        source = str(base_case.get("source") or "")
        if Path(source).is_absolute() or "/" in source or "\\" in source:
            base_case["source"] = Path(source.replace("\\", "/")).name
    return prepared


def _section(payload: Mapping[str, Any], name: str, allowed: set[str]) -> dict[str, Any]:
    value = payload.get(name)
    if not isinstance(value, Mapping):
        raise StreamlitInputError(f"{name.upper()} inputs are required.")
    unexpected = sorted(set(value) - allowed)
    if unexpected:
        raise StreamlitInputError(f"Unsupported {name.upper()} field: {unexpected[0]}")
    return copy.deepcopy(dict(value))


def _validate_upload(content: Any, filename: Any, label: str) -> str | None:
    if filename is not None and (not isinstance(filename, str) or len(filename) > 255):
        raise StreamlitInputError("Uploaded CSV filename is invalid.")
    if content in (None, ""):
        return None
    if not isinstance(content, str):
        raise StreamlitInputError(f"{label} must be text.")
    if len(content.encode("utf-8")) > MAX_UPLOAD_BYTES:
        raise StreamlitInputError("Uploaded CSV is too large (maximum 5 MB).")
    if len(content.splitlines()) > MAX_UPLOAD_ROWS:
        raise StreamlitInputError(f"Uploaded CSV has too many rows (maximum {MAX_UPLOAD_ROWS:,}).")
    return content


def _bounded_integer(value: Any, label: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StreamlitInputError(f"{label} must be an integer.")
    number = float(value)
    if not math.isfinite(number) or not number.is_integer() or not minimum <= number <= maximum:
        raise StreamlitInputError(f"{label} must be between {minimum} and {maximum}.")
    return int(number)


def _bounded_number(value: Any, label: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StreamlitInputError(f"{label} must be a number.")
    number = float(value)
    if not math.isfinite(number) or not minimum <= number <= maximum:
        raise StreamlitInputError(f"{label} must be between {minimum:g} and {maximum:g}.")
    return number


def _optional_bounded_number(
    value: Any, label: str, minimum: float, maximum: float
) -> float | None:
    if value in (None, ""):
        return None
    return _bounded_number(value, label, minimum, maximum)


def sanitize_streamlit_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the public component boundary and derive trusted file paths."""
    if not isinstance(payload, Mapping):
        raise StreamlitInputError("The workflow request must be an object.")
    unexpected = sorted(set(payload) - _TOP_LEVEL_FIELDS)
    if unexpected:
        raise StreamlitInputError(f"Unsupported request field: {unexpected[0]}")

    workflow = payload.get("workflow")
    if workflow not in {"iat_only", "crt_only", "iat_crt"}:
        raise StreamlitInputError("Unknown workflow.")
    output_name = payload.get("output_name", "")
    if not isinstance(output_name, str) or len(output_name) > 120:
        raise StreamlitInputError("Output name must be 120 characters or fewer.")

    iat = _section(payload, "iat", _IAT_FIELDS)
    crt = _section(payload, "crt", _CRT_FIELDS)
    levers = _section(payload, "levers", _LEVER_FIELDS)

    if iat.get("input_mode") not in {"occ", "csv"}:
        raise StreamlitInputError("Unsupported IAT input mode.")
    if crt.get("reactor_type") not in REACTOR_CONFIGS:
        raise StreamlitInputError("Unsupported CRT reactor type.")
    iat["year_dollar"] = _bounded_integer(iat.get("year_dollar"), "Dollar year", 1900, 2200)

    countries = iat.get("countries")
    supported_countries = set(DEFAULT_IAT_FACTORS)
    if (
        not isinstance(countries, list)
        or not countries
        or len(countries) > len(supported_countries)
        or any(country not in supported_countries for country in countries)
    ):
        raise StreamlitInputError("Select one or more supported IAT countries.")

    overrides = iat.get("adjustment_factor_overrides", {})
    if not isinstance(overrides, Mapping) or any(country not in supported_countries for country in overrides):
        raise StreamlitInputError("IAT adjustment overrides contain an unsupported country.")
    for country, values in overrides.items():
        if not isinstance(values, Mapping) or set(values) - set(IAT_FACTOR_FIELDS):
            raise StreamlitInputError(f"IAT adjustment overrides for {country} contain an unsupported field.")
        for value in values.values():
            if value is None:
                continue
            _bounded_number(value, f"IAT adjustment override for {country}", 0, 100)

    baseline_case = iat.get("baseline_case")
    allowed_baselines = {"custom", *REACTOR_CONFIGS, *NREL_ATB_CASES}
    if baseline_case not in allowed_baselines:
        raise StreamlitInputError("Unsupported IAT baseline case.")
    iat_content = _validate_upload(iat.get("csv_content"), iat.get("csv_filename"), "IAT CSV")
    submitted_iat_path = iat.get("input_csv")
    if baseline_case in REACTOR_CONFIGS:
        expected_path = f"src/crt/data/{REACTOR_CONFIGS[baseline_case]['baseline_csv']}"
        if submitted_iat_path not in (None, "", expected_path):
            raise StreamlitInputError("IAT source path does not match the selected built-in baseline.")
        iat["input_csv"] = expected_path
        iat["csv_content"] = None
    elif baseline_case in NREL_ATB_CASES:
        if submitted_iat_path not in (None, "", f"src/iat/data/{NREL_ATB_CASES[baseline_case]['baseline_csv']}"):
            raise StreamlitInputError("IAT source path does not match the selected built-in baseline.")
        iat["input_csv"] = None
        iat["csv_content"] = None
    else:
        if submitted_iat_path not in (None, ""):
            raise StreamlitInputError("Custom IAT inputs must be uploaded; server file paths are not accepted.")
        iat["input_csv"] = None
        iat["csv_content"] = iat_content
        if iat.get("input_mode") == "csv" and not iat_content:
            raise StreamlitInputError("Upload an IAT CSV for a custom baseline.")

    if iat.get("input_mode") == "csv" and baseline_case not in NREL_ATB_CASES:
        iat["electric_output_mwe"] = _bounded_number(
            iat.get("electric_output_mwe"), "Electric output", 0.000001, 100_000
        )
    if iat.get("input_mode") == "occ":
        scenario_count = _bounded_integer(iat.get("scenario_count"), "Scenario count", 1, 3)
        occ_values = iat.get("occ_values")
        if not isinstance(occ_values, list) or len(occ_values) != scenario_count:
            raise StreamlitInputError("Standalone OCC values must match the scenario count.")
        iat["occ_values"] = [
            _bounded_number(value, "Standalone OCC", 0.000001, 10_000_000)
            for value in occ_values
        ]
        iat["scenario_count"] = scenario_count

    crt_content = _validate_upload(
        crt.get("baseline_csv_content"), crt.get("baseline_csv_filename"), "CRT baseline CSV"
    )
    if crt.get("baseline_csv") not in (None, ""):
        raise StreamlitInputError("CRT baselines must be uploaded; server file paths are not accepted.")
    crt["baseline_csv"] = None
    crt["baseline_csv_content"] = crt_content
    crt["f_22"] = _optional_bounded_number(crt.get("f_22"), "Account 22", 0, 1_000_000_000_000_000)
    crt["f_2321"] = _optional_bounded_number(
        crt.get("f_2321"), "Account 232.1", 0, 1_000_000_000_000_000
    )
    crt["land_cost_per_acre_0"] = _optional_bounded_number(
        crt.get("land_cost_per_acre_0"), "Land cost", 0, 1_000_000_000
    )
    crt["startup_0"] = _bounded_number(crt.get("startup_0"), "Startup duration", 0, 1200)
    crt["construction_duration_0"] = _bounded_number(
        crt.get("construction_duration_0"), "Construction duration", 1, 1200
    )
    if crt["startup_0"] > crt["construction_duration_0"]:
        raise StreamlitInputError("Startup duration cannot exceed construction duration.")
    crt["total_20s_labor_hours"] = _optional_bounded_number(
        crt.get("total_20s_labor_hours"), "Total labor hours", 0, 1_000_000_000_000
    )
    crt["staggering_ratio"] = _bounded_number(crt.get("staggering_ratio"), "Staggering ratio", 0, 1)

    orders = _bounded_integer(levers.get("num_orders"), "Firm orders", 2, MAX_FIRM_ORDERS)
    levers["n_itc"] = _bounded_integer(levers.get("n_itc"), "ITC units", 0, orders)
    for key, label in (("num_NOAK", "NOAK unit"), ("N_proc", "N supply chain"),
                       ("N_cons", "N construction"), ("N_AE", "N A/E")):
        levers[key] = _bounded_integer(levers.get(key), label, 1, orders)
    levers["num_orders"] = orders
    for key, label in (
        ("itc_percent", "ITC percent"),
        ("interest_percent", "Interest percent"),
        ("design_completion_percent", "Design completion percent"),
        ("standardization_percent", "Standardization percent"),
    ):
        levers[key] = _bounded_number(levers.get(key), label, 0, 100)
    for key, label in (
        ("design_maturity", "Design maturity"),
        ("proc_exp", "Supply-chain proficiency"),
        ("ce_exp", "Construction proficiency"),
        ("ae_exp", "A/E proficiency"),
    ):
        levers[key] = _bounded_number(levers.get(key), label, 0, 2)
    for key, label in (
        ("modularity_code", "Modularity code"),
        ("bop_grade_code", "BOP grade code"),
        ("rb_grade_code", "Reactor-building grade code"),
    ):
        levers[key] = _bounded_integer(levers.get(key), label, 0, 1)

    if "preset_id" in levers:
        preset_id = levers["preset_id"]
        if not isinstance(preset_id, str) or preset_id not in CRT_PRESETS:
            raise StreamlitInputError("Unsupported CRT lever preset.")
        if not isinstance(levers.get("preset_modified"), bool):
            raise StreamlitInputError("CRT preset modified state must be true or false.")
    elif "preset_modified" in levers:
        raise StreamlitInputError("CRT preset modified state requires a preset ID.")

    sanitized = {
        "workflow": workflow,
        "output_name": output_name,
        "iat": iat,
        "crt": crt,
        "levers": levers,
    }
    if len(_canonical_payload_bytes(sanitized)) > MAX_PAYLOAD_BYTES:
        raise StreamlitInputError("The submitted workflow is too large.")
    return sanitized


def _canonical_payload_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _secure_artifact_root(root: Path) -> Path:
    """Create or validate a real, user-owned artifact directory."""
    root = Path(root)
    try:
        if root.is_symlink():
            raise StreamlitInputError("The server artifact directory is not secure.")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        root_stat = root.lstat()
    except OSError as exc:
        raise StreamlitInputError("The server artifact directory is not secure.") from exc
    getuid = getattr(os, "getuid", None)
    if not stat.S_ISDIR(root_stat.st_mode) or (getuid and root_stat.st_uid != getuid()):
        raise StreamlitInputError("The server artifact directory is not secure.")
    return root.resolve()


def _remove_generated_directory(path: Path, root: Path) -> bool:
    try:
        if path.parent.resolve() != root.resolve():
            return False
        if path.is_symlink():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
        else:
            return False
    except (FileNotFoundError, OSError):
        return False
    return True


def _directory_size(path: Path) -> int:
    total = 0
    pending = [path]
    while pending:
        directory = pending.pop()
        try:
            entries = list(os.scandir(directory))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    pending.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    total += entry.stat(follow_symlinks=False).st_size
            except OSError:
                continue
    return total


def _session_artifacts(root: Path) -> list[tuple[Path, float, int]]:
    artifacts = []
    try:
        candidates = list(root.iterdir())
    except OSError:
        return artifacts
    for candidate in candidates:
        if not re.fullmatch(r"[0-9a-f]{32}", candidate.name):
            continue
        try:
            candidate_stat = candidate.lstat()
        except OSError:
            continue
        if stat.S_ISLNK(candidate_stat.st_mode):
            _remove_generated_directory(candidate, root)
        elif stat.S_ISDIR(candidate_stat.st_mode):
            artifacts.append((candidate, candidate_stat.st_mtime, _directory_size(candidate)))
    return artifacts


def _cleanup_stale_sessions(root: Path, current: Path) -> None:
    with _ARTIFACT_CLEANUP_LOCK:
        protected = _ACTIVE_SESSION_DIRS | {current}
        cutoff = time.time() - ARTIFACT_TTL_SECONDS
        for candidate, modified, _size in _session_artifacts(root):
            if candidate not in protected and modified < cutoff:
                _remove_generated_directory(candidate, root)

        artifacts = _session_artifacts(root)
        total_bytes = sum(size for _path, _modified, size in artifacts)
        inactive = sorted(
            (item for item in artifacts if item[0] not in protected),
            key=lambda item: item[1],
        )
        session_count = len(artifacts)
        for candidate, _modified, size in inactive:
            if session_count <= MAX_ARTIFACT_SESSIONS and total_bytes <= MAX_ARTIFACT_BYTES:
                break
            if _remove_generated_directory(candidate, root):
                session_count -= 1
                total_bytes -= size


def _request_output_dir(session_dir: Path, request_key: str) -> Path:
    with _ARTIFACT_CLEANUP_LOCK:
        run_dir = session_dir / request_key
        run_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        now = time.time()
        os.utime(run_dir, (now, now))
        candidates = []
        for child in session_dir.iterdir():
            if not re.fullmatch(r"[0-9a-f]{64}", child.name):
                continue
            try:
                child_stat = child.lstat()
            except OSError:
                continue
            if stat.S_ISDIR(child_stat.st_mode):
                candidates.append((child_stat.st_mtime, child))
        candidates.sort(reverse=True)
        for _modified, expired in candidates[MAX_SESSION_RUNS:]:
            _remove_generated_directory(expired, session_dir)
        return run_dir


def session_output_dir(
    state: MutableMapping[str, Any], *, root: Path = STREAMLIT_OUTPUT_ROOT
) -> Path:
    """Return a private output directory for one Streamlit session."""
    session_id = state.get("component_session_id")
    if not isinstance(session_id, str) or not re.fullmatch(r"[0-9a-f]{32}", session_id):
        session_id = secrets.token_hex(16)
        state["component_session_id"] = session_id
    root = _secure_artifact_root(Path(root))
    output_dir = root / session_id
    output_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.utime(output_dir, None)
    _cleanup_stale_sessions(root, output_dir)
    return output_dir


@contextmanager
def _session_output_lease(
    state: MutableMapping[str, Any], *, root: Path = STREAMLIT_OUTPUT_ROOT
):
    """Protect one session's files from quota cleanup while a run is active."""
    with _ARTIFACT_CLEANUP_LOCK:
        output_dir = session_output_dir(state, root=root)
        _ACTIVE_SESSION_DIRS.add(output_dir)
    try:
        yield output_dir
    finally:
        with _ARTIFACT_CLEANUP_LOCK:
            _ACTIVE_SESSION_DIRS.discard(output_dir)


def run_streamlit_workflow(
    payload: Mapping[str, Any], output_dir: Path, *, validated: bool = False
) -> dict[str, Any]:
    """Run one validated request with session-isolated generated files."""
    sanitized = dict(payload) if validated else sanitize_streamlit_payload(payload)
    request_dir = _request_output_dir(Path(output_dir), _request_key(sanitized))
    return component_result_data(run_workflow(sanitized, output_dir=request_dir))


def _request_key(payload: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_payload_bytes(payload)).hexdigest()


def process_component_payload(
    payload: dict[str, Any],
    state: MutableMapping[str, Any],
    *,
    runner: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> bool:
    """Run one new component payload and update session-like state.

    Returns ``True`` when a calculation was attempted and ``False`` when an
    identical submission already has a result or error in this session.
    """
    try:
        request = payload if runner is not None else sanitize_streamlit_payload(payload)
        key = _request_key(request)
    except StreamlitInputError as exc:
        state["component_result"] = None
        state["component_error"] = str(exc)
        return True
    if state.get("component_request_key") == key:
        return False

    state["component_request_key"] = key
    state["component_result"] = None
    state["component_error"] = None
    try:
        state["component_result"] = (
            runner(request)
            if runner is not None
            else _run_leased_streamlit_workflow(request, state)
        )
    except StreamlitInputError as exc:
        state["component_error"] = str(exc)
    except Exception:
        state["component_error"] = "Analysis failed. Review the inputs and try again."
    return True


def _run_leased_streamlit_workflow(
    request: dict[str, Any], state: MutableMapping[str, Any]
) -> dict[str, Any]:
    with _session_output_lease(state) as output_dir:
        return run_streamlit_workflow(request, output_dir, validated=True)


_COMPONENT_HTML, _COMPONENT_CSS, _COMPONENT_JAVASCRIPT = streamlit_component_assets()
_accert_gui = st.components.v2.component(
    "accert.shared_gui",
    html=_COMPONENT_HTML,
    css=_COMPONENT_CSS,
    js=_COMPONENT_JAVASCRIPT,
    isolate_styles=True,
)


def main() -> None:
    st.set_page_config(
        page_title="ACCERT IAT and CRT GUI",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.markdown(
        """
        <style>
          [data-testid="stHeader"], [data-testid="stSidebar"] { display: none; }
          [data-testid="stMainBlockContainer"] { max-width: none; padding: 0; }
          [data-testid="stVerticalBlock"] { gap: 0; }
          .stApp { background: #edf2f8; }
        </style>
        """,
        unsafe_allow_html=True,
    )

    component_state = _accert_gui(
        data={
            "result": st.session_state.get("component_result"),
            "error": st.session_state.get("component_error"),
        },
        key="accert_gui",
        on_run_payload_change=lambda: None,
    )
    payload = component_state.run_payload
    if isinstance(payload, dict) and process_component_payload(payload, st.session_state):
        st.rerun()


if __name__ == "__main__":
    main()
