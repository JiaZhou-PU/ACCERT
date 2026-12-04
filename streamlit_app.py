"""Streamlit demonstration interface for the ACCERT IAT/CRT workflows.

Run from the repository root with::

    python -m streamlit run streamlit_app.py

This module is intentionally a presentation layer. Scientific calculations and
workflow validation remain in ``src`` and ``tutorial.gui.crt_iat_gui``.
"""

from __future__ import annotations

import re
import sys
import uuid
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parent
SRC_PATH = REPO_ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from iat import NREL_ATB_CASES, available_countries
from iat.data_loader import load_assumptions
from tutorial.gui.crt_iat_gui import (
    DEFAULT_CONSTRUCTION_DURATIONS,
    DEFAULT_IAT_YEAR_DOLLAR,
    DEFAULT_LAND_COST_PER_ACRE,
    DEFAULT_20S_LABOR_HOURS,
    LABOR_HOURS_PER_MILLION,
    REACTOR_CONFIGS,
    _records,
    run_workflow,
)


WORKFLOW_LABELS = {
    "iat_only": "IAT Only",
    "crt_only": "CRT Only",
    "iat_crt": "Combined IAT + CRT",
}
COUNTRY_OPTIONS = available_countries()
COST_FACTOR_LABELS = {
    "import_tariff": "Import tariff",
    "equipment": "Equipment",
    "material": "Material",
    "labor": "Labor",
    "labor_o_and_m": "Labor O&M",
    "land": "Land",
    "catchall": "Other / catch-all",
}


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value).strip()).strip("._") or "run"


def _session_prefix() -> str:
    if "accert_session_id" not in st.session_state:
        st.session_state.accert_session_id = uuid.uuid4().hex[:10]
    return st.session_state.accert_session_id


def _unique_output_name(value: str) -> str:
    return f"streamlit_{_session_prefix()}_{_safe_name(value)}"


def _uploaded_csv(uploaded_file: Any) -> tuple[str | None, str | None]:
    if uploaded_file is None:
        return None, None
    content = uploaded_file.getvalue().decode("utf-8-sig")
    filename = f"{_session_prefix()}_{uploaded_file.name}"
    return content, filename


def _builtin_baseline(case: str) -> Path | None:
    if case in REACTOR_CONFIGS:
        return SRC_PATH / "crt" / "data" / REACTOR_CONFIGS[case]["baseline_csv"]
    return None


def _iat_baseline_options(reactor_family: str, workflow: str) -> list[tuple[str, str]]:
    options: list[tuple[str, str]] = []
    if reactor_family == "Large Reactor":
        options.append(("AP1000", "AP1000 · built-in ACCERT baseline"))
        if workflow == "iat_only":
            options.extend(
                (key, metadata["label"])
                for key, metadata in NREL_ATB_CASES.items()
                if metadata["reactor_family"] == "LR"
            )
    else:
        options.extend(
            [("SFR", "SFR · built-in ACCERT baseline"), ("HTGR", "HTGR · built-in ACCERT baseline")]
        )
        if workflow == "iat_only":
            options.extend(
                (key, metadata["label"])
                for key, metadata in NREL_ATB_CASES.items()
                if metadata["reactor_family"] == "SMR"
            )
    options.append(("custom", "Custom ACCERT output / uploaded CSV"))
    return options


def _iat_api_type(reactor_family: str, input_mode: str) -> str:
    family = "LR" if reactor_family == "Large Reactor" else "SMR"
    return f"ACCERT output-{family}" if input_mode == "csv" else ("large reactor" if family == "LR" else "SMR")


def _factor_overrides(country: str) -> dict[str, float]:
    defaults = load_assumptions()["adjustment_factors"][country]
    with st.expander(f"Advanced IAT assumptions · {country}"):
        st.caption("These are adjustment multipliers. The existing IAT calculation engine applies them by cost category.")
        values = {}
        columns = st.columns(3)
        for index, (key, label) in enumerate(COST_FACTOR_LABELS.items()):
            with columns[index % 3]:
                values[key] = st.number_input(
                    label,
                    min_value=0.0,
                    value=float(defaults[key]),
                    step=0.01,
                    format="%.4f",
                    key=f"factor_{country}_{key}",
                )
        return values


def _render_iat_inputs(workflow: str) -> dict[str, Any]:
    connected = workflow == "iat_crt"
    reactor_family = st.selectbox("IAT reactor family", ["Large Reactor", "SMR"], key="iat_family")
    input_mode = "csv" if connected else st.radio(
        "IAT source",
        ["occ", "csv"],
        format_func={"occ": "Standalone OCC", "csv": "ACCERT output / COA CSV"}.get,
        horizontal=True,
        key="iat_input_mode",
    )
    baseline_options = _iat_baseline_options(reactor_family, workflow)
    baseline_keys = [key for key, _ in baseline_options]
    baseline_labels = dict(baseline_options)
    baseline_case = st.selectbox(
        "Reference cost case",
        baseline_keys,
        format_func=baseline_labels.get,
        key="iat_baseline",
    )

    if connected:
        countries = [st.selectbox("Country", COUNTRY_OPTIONS, index=COUNTRY_OPTIONS.index("China"), key="combined_country")]
    else:
        countries = st.multiselect(
            "Countries",
            COUNTRY_OPTIONS,
            default=["United States"],
            help="Select one or more countries for IAT comparison.",
            key="iat_countries",
        )

    uploaded = None
    if baseline_case == "custom":
        uploaded = st.file_uploader("Upload ACCERT output CSV", type=["csv"], key=f"iat_upload_{workflow}")
    elif input_mode == "csv":
        st.caption(f"Using the packaged {baseline_case} COA baseline.")

    if input_mode == "occ":
        scenario_count = st.number_input("Number of OCC scenarios", min_value=1, max_value=3, value=3, step=1)
        default_values = [5500.0, 8000.0, 10000.0] if reactor_family == "SMR" else [5250.0, 5750.0, 7750.0]
        occ_values = []
        columns = st.columns(3)
        for index in range(3):
            with columns[index]:
                occ_values.append(
                    st.number_input(
                        f"Scenario {index + 1} ($/kWe)",
                        min_value=0.0,
                        value=default_values[index],
                        step=50.0,
                        key=f"occ_{index + 1}",
                    )
                )
        input_csv = None
        csv_content = None
        csv_filename = None
    else:
        scenario_count = None
        occ_values = []
        csv_content, csv_filename = _uploaded_csv(uploaded)
        if baseline_case == "custom":
            input_csv = None
        else:
            input_csv = str(_builtin_baseline(baseline_case)) if _builtin_baseline(baseline_case) else None
        electric_default = 0.0001 if baseline_case in NREL_ATB_CASES else float(REACTOR_CONFIGS.get(baseline_case, {}).get("power_mwe", 2234.0))
        st.number_input("Electric output (MWe)", min_value=0.0001, value=electric_default, step=1.0, key="iat_electric_output")

    factor_country = countries[0] if countries else "United States"
    overrides = {factor_country: _factor_overrides(factor_country)} if countries else {}
    return {
        "input_mode": input_mode,
        "reactor_family": reactor_family,
        "reactor_type": _iat_api_type(reactor_family, input_mode),
        "countries": countries,
        "country": countries[0] if countries else "United States",
        "baseline_case": baseline_case,
        "baseline_reactor_type": baseline_case if baseline_case in REACTOR_CONFIGS else "custom",
        "input_csv": input_csv,
        "csv_content": csv_content,
        "csv_filename": csv_filename,
        "electric_output_mwe": st.session_state.get("iat_electric_output", 0.0001),
        "scenario_count": int(scenario_count) if scenario_count is not None else None,
        "occ_values": occ_values[: int(scenario_count)] if scenario_count is not None else [],
        "adjustment_factor_overrides": overrides,
        "year_dollar": DEFAULT_IAT_YEAR_DOLLAR,
    }


def _render_crt_inputs(workflow: str) -> dict[str, Any]:
    if workflow == "iat_only":
        return {"reactor_type": "AP1000"}
    if workflow == "iat_crt":
        compatible = ["AP1000"] if st.session_state.get("iat_family") == "Large Reactor" else ["SFR", "HTGR"]
    else:
        compatible = list(REACTOR_CONFIGS)
    reactor_type = st.selectbox("CRT reactor type", compatible, key="crt_reactor")
    uploaded = None
    if workflow == "crt_only":
        uploaded = st.file_uploader("Optional CRT baseline CSV", type=["csv"], key="crt_upload")
    construction = float(DEFAULT_CONSTRUCTION_DURATIONS[reactor_type])
    labor_millions = float(DEFAULT_20S_LABOR_HOURS[reactor_type]) / LABOR_HOURS_PER_MILLION
    with st.expander("CRT fixed inputs", expanded=True):
        f22 = st.number_input("Account 22 ($M)", min_value=0.0, value=250.0, step=10.0)
        f2321 = st.number_input("Account 232.1 ($M)", min_value=0.0, value=150.0, step=10.0)
        land_cost = st.number_input("Land cost ($k/acre)", min_value=0.0, value=DEFAULT_LAND_COST_PER_ACRE / 1000.0, step=0.1)
        startup = st.number_input("Startup months", min_value=0.0, value=25.0 if reactor_type == "AP1000" else 16.0, step=1.0)
        duration = st.number_input("Construction duration (months)", min_value=0.0, value=construction, step=1.0)
        labor_hours = st.number_input("Total labor hours (million)", min_value=0.0, value=labor_millions, step=0.1)
        staggering = st.number_input("Staggering ratio", min_value=0.0, max_value=1.0, value=0.75, step=0.05)
        show_levers = st.checkbox("Include lever table in dashboard", value=False)
    with st.expander("Advanced CRT assumptions"):
        orders = st.number_input("Firm orders", min_value=2, value=10, step=1)
        noak = st.number_input("NOAK unit", min_value=1, value=8, step=1)
        itc_percent = st.number_input("ITC (%)", min_value=0.0, max_value=100.0, value=0.0, step=1.0)
        n_itc = st.number_input("ITC units", min_value=0, value=0, step=1)
        interest = st.number_input("Interest (%)", min_value=0.0, value=6.0, step=0.5)
        design_completion = st.number_input("Design completion (%)", min_value=0.0, max_value=100.0, value=70.0, step=5.0)
        design_maturity = st.number_input("Design maturity", min_value=0.0, max_value=2.0, value=1.0, step=0.1)
        proc_exp, n_proc = st.number_input("Supply-chain proficiency", min_value=0.0, max_value=2.0, value=0.5, step=0.1), st.number_input("N supply chain", min_value=0.0, value=3.0, step=1.0)
        ce_exp, n_cons = st.number_input("Construction proficiency", min_value=0.0, max_value=2.0, value=0.5, step=0.1), st.number_input("N construction", min_value=0.0, value=5.0, step=1.0)
        ae_exp, n_ae = st.number_input("A/E proficiency", min_value=0.0, max_value=2.0, value=0.5, step=0.1), st.number_input("N A/E", min_value=0.0, value=4.0, step=1.0)
        standardization = st.number_input("Standardization (%)", min_value=0.0, max_value=100.0, value=80.0, step=5.0)
        modularity = st.selectbox("Modular civil construction", [0, 1], format_func=lambda value: "False" if value == 0 else "True")
        bop_grade = st.selectbox("Commercial BOP", [0, 1], format_func=lambda value: "False" if value == 0 else "True")
        rb_grade = st.selectbox("Non-safety-related reactor building", [0, 1], format_func=lambda value: "False" if value == 0 else "True")
    baseline_content, baseline_filename = _uploaded_csv(uploaded)
    return {
        "reactor_type": reactor_type,
        "baseline_csv": None,
        "baseline_csv_content": baseline_content,
        "baseline_csv_filename": baseline_filename,
        "f_22": f22 * 1_000_000,
        "f_2321": f2321 * 1_000_000,
        "land_cost_per_acre_0": land_cost * 1_000,
        "startup_0": startup,
        "construction_duration_0": duration,
        "total_20s_labor_hours": labor_hours * LABOR_HOURS_PER_MILLION,
        "staggering_ratio": staggering,
        "show_levers": show_levers,
        "_levers": {
            "num_orders": int(orders), "num_NOAK": int(min(noak, orders)), "itc_percent": itc_percent,
            "n_itc": int(min(n_itc, orders)), "interest_percent": interest,
            "design_completion_percent": design_completion, "design_maturity": design_maturity,
            "proc_exp": proc_exp, "N_proc": n_proc, "ce_exp": ce_exp, "N_cons": n_cons,
            "ae_exp": ae_exp, "N_AE": n_ae, "standardization_percent": standardization,
            "modularity_code": modularity, "bop_grade_code": bop_grade, "rb_grade_code": rb_grade,
        },
    }


def _payload(workflow: str, iat: dict[str, Any], crt: dict[str, Any], output_name: str) -> dict[str, Any]:
    levers = crt.pop("_levers", None) or {
        "num_orders": 10, "num_NOAK": 8, "itc_percent": 0, "n_itc": 0,
        "interest_percent": 6, "design_completion_percent": 70, "design_maturity": 1,
        "proc_exp": 0.5, "N_proc": 3, "ce_exp": 0.5, "N_cons": 5, "ae_exp": 0.5,
        "N_AE": 4, "standardization_percent": 80, "modularity_code": 0,
        "bop_grade_code": 0, "rb_grade_code": 0,
    }
    if workflow == "iat_only" and iat.get("input_mode") == "csv" and iat.get("baseline_case") == "custom":
        # The existing ACCERT-to-COA converter needs the reactor model even
        # though CRT is not part of this workflow.
        crt["reactor_type"] = "AP1000" if iat.get("reactor_family") == "Large Reactor" else "SFR"
    return {"workflow": workflow, "output_name": _unique_output_name(output_name), "iat": iat, "crt": crt, "levers": levers}


def _show_downloads(files: dict[str, Any]) -> None:
    if not files:
        return
    st.subheader("Downloads")
    columns = st.columns(min(3, len(files)))
    for index, (label, info) in enumerate(files.items()):
        path = Path(info["path"])
        if path.is_file():
            columns[index % len(columns)].download_button(
                f"Download {label}", path.read_bytes(), file_name=path.name, key=f"download_{_safe_name(label)}_{index}",
            )


def _render_iat_results(result: dict[str, Any]) -> None:
    iat = result.get("iat", {})
    rows = []
    for item in iat.get("country_results", []):
        data = item["data"]
        rows.append({"Country": item["country"], "Original OCC ($/kWe)": data.get("input_occ_per_kw"), "Adjusted OCC ($/kWe)": data.get("adjusted_occ_per_kw"), "Adjustment ratio": data.get("occ_adjustment_factor")})
    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        st.metric("Adjusted OCC ($/kWe)", f"{rows[0]['Adjusted OCC ($/kWe)']:,.2f}")
    chart_rows = iat.get("comparison_chart", [])
    if chart_rows:
        frame = pd.DataFrame(chart_rows)
        frame["Label"] = frame["country"] + " · " + frame["scenario"]
        chart = frame.melt(id_vars=["Label", "country", "scenario"], value_vars=["local_per_kw", "foreign_per_kw"], var_name="Cost origin", value_name="Adjusted OCC ($/kWe)")
        chart["Cost origin"] = chart["Cost origin"].map({"local_per_kw": "Local", "foreign_per_kw": "Foreign / Imported"})
        st.plotly_chart(px.bar(chart, x="Label", y="Adjusted OCC ($/kWe)", color="Cost origin", barmode="stack", title="Adjusted OCC by country and scenario"), use_container_width=True)


def _render_crt_results(result: dict[str, Any]) -> None:
    crt = result.get("crt", {})
    metrics = [
        ("FOAK OCC", crt.get("occ_1")), ("NOAK OCC", crt.get("occ_noak")),
        ("Average OCC", crt.get("avg_occ")), ("Average TCI", crt.get("avg_tci")),
    ]
    columns = st.columns(len(metrics))
    for column, (label, value) in zip(columns, metrics):
        column.metric(label, "—" if value is None else f"${float(value):,.2f}/kW")
    plants = pd.DataFrame(crt.get("plants", []))
    if not plants.empty:
        st.dataframe(plants, use_container_width=True, hide_index=True)
        chart = plants[[column for column in ["Plant number", "OCC", "TCI"] if column in plants]].melt("Plant number", var_name="Metric", value_name="Cost ($/kW)")
        st.plotly_chart(px.line(chart, x="Plant number", y="Cost ($/kW)", color="Metric", markers=True, title="CRT capital cost by plant"), use_container_width=True)


def main() -> None:
    st.set_page_config(page_title="ACCERT Cost Explorer", page_icon="⚛", layout="wide")
    st.title("ACCERT Cost Explorer")
    st.caption("A browser-based demonstration of the existing ACCERT International Adjustment Tool (IAT) and Cost Reduction Tool (CRT).")
    with st.sidebar:
        workflow = st.radio("Workflow", list(WORKFLOW_LABELS), format_func=WORKFLOW_LABELS.get, key="workflow")
        output_name = st.text_input("Run name", value="ACCERT demonstration")
        st.info("Calculations run only when you press Run analysis. Results and downloads are isolated to this browser session.")

    with st.form("accert_analysis"):
        st.header(WORKFLOW_LABELS[workflow])
        iat = _render_iat_inputs(workflow)
        crt = _render_crt_inputs(workflow)
        submitted = st.form_submit_button("Run analysis", type="primary", use_container_width=True)

    if submitted:
        if workflow != "crt_only" and not iat.get("countries"):
            st.error("Select at least one country before running the analysis.")
            return
        with st.spinner("Running the existing ACCERT calculation workflow…"):
            try:
                result = run_workflow(_payload(workflow, iat, crt, output_name))
            except (ValueError, FileNotFoundError, KeyError) as exc:
                st.error(str(exc))
                return
        st.success(f"{result['workflow_label']} completed.")
        if workflow != "crt_only":
            _render_iat_results(result)
        if workflow != "iat_only":
            _render_crt_results(result)
        _show_downloads(result.get("files", {}))
        for note in result.get("notes", []):
            st.caption(note)


if __name__ == "__main__":
    main()
