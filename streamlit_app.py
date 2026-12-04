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
import json
import mimetypes
import sys
from collections.abc import Callable, MutableMapping
from pathlib import Path
from typing import Any

import streamlit as st

REPO_ROOT = Path(__file__).resolve().parent
SRC_PATH = REPO_ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from tutorial.gui.crt_iat_gui import run_workflow
from tutorial.gui.streamlit_component import streamlit_component_assets


def _data_url(path: Path) -> str:
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{media_type};base64,{encoded}"


def component_result_data(result: dict[str, Any]) -> dict[str, Any]:
    """Copy a workflow result and replace local output URLs with data URLs."""
    prepared = copy.deepcopy(result)
    url_replacements: dict[str, str] = {}
    for info in prepared.get("files", {}).values():
        path_value = info.get("path")
        if not path_value:
            continue
        path = Path(path_value)
        if not path.is_file():
            continue
        old_url = str(info.get("url") or "")
        embedded_url = _data_url(path)
        info["url"] = embedded_url
        if old_url:
            url_replacements[old_url] = embedded_url

    crt = prepared.get("crt")
    if isinstance(crt, dict):
        dashboard_url = str(crt.get("dashboard_url") or "")
        if dashboard_url in url_replacements:
            crt["dashboard_url"] = url_replacements[dashboard_url]
    return prepared


def _request_key(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def process_component_payload(
    payload: dict[str, Any],
    state: MutableMapping[str, Any],
    *,
    runner: Callable[[dict[str, Any]], dict[str, Any]] = run_workflow,
) -> bool:
    """Run one new component payload and update session-like state.

    Returns ``True`` when a calculation was attempted and ``False`` when an
    identical submission already has a result or error in this session.
    """
    key = _request_key(payload)
    if state.get("component_request_key") == key:
        return False

    state["component_request_key"] = key
    state["component_result"] = None
    state["component_error"] = None
    try:
        state["component_result"] = component_result_data(runner(payload))
    except Exception as exc:  # The UI boundary reports backend validation errors.
        state["component_error"] = str(exc)
    return True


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
