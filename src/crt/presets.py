"""Trusted CRT lever presets from the final FY26 EMANES-6 report."""

from __future__ import annotations

from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True)
class UnitLeverState:
    design_completion: float
    design_maturity: float
    proc_exp: float
    ae_exp: float
    ce_exp: float
    standardization: float | None
    transfer_efficiency: float | None
    modularity: bool


@dataclass(frozen=True)
class PresetDefinition:
    preset_id: str
    name: str
    description: str
    source_reference: str
    reactor_type: str | None
    scalar_levers: Mapping[str, float | int]
    unit_profile: tuple[UnitLeverState, ...] = ()


def _unit(
    design_completion: float,
    design_maturity: float,
    proficiency: tuple[float, float, float],
    standardization: float | None,
    transfer_efficiency: float | None,
    modularity: bool,
) -> UnitLeverState:
    return UnitLeverState(
        design_completion=design_completion,
        design_maturity=design_maturity,
        proc_exp=proficiency[0],
        ae_exp=proficiency[1],
        ce_exp=proficiency[2],
        standardization=standardization,
        transfer_efficiency=transfer_efficiency,
        modularity=modularity,
    )


def _scalars(
    *,
    design_completion: float,
    proficiency: float,
    units_to_best: int,
    standardization: float,
    modularity: bool,
) -> Mapping[str, float | int]:
    return MappingProxyType(
        {
            "num_orders": 7,
            "num_NOAK": 3,
            "itc_percent": 0,
            "n_itc": 0,
            "interest_percent": 0,
            "design_completion_percent": design_completion,
            "design_maturity": 1,
            "proc_exp": proficiency,
            "N_proc": units_to_best,
            "ce_exp": proficiency,
            "N_cons": units_to_best,
            "ae_exp": proficiency,
            "N_AE": units_to_best,
            "standardization_percent": standardization,
            "modularity_code": int(modularity),
            "bop_grade_code": 0,
            "rb_grade_code": 0,
        }
    )


_CHINA_PROFILE = (
    _unit(0.95, 1, (1.5, 1.5, 1.5), 0.8, 0.8, True),
    _unit(0.95, 1, (1.5, 1.5, 1.5), 0.8, 0.8, True),
    *(_unit(1, 2, (2, 2, 2), 1, 1, True) for _ in range(5)),
)

_US_FAST_PROFILE = (
    _unit(0.75, 1, (0.5, 0.5, 0.5), None, None, False),
    _unit(1, 2, (1.5, 1.5, 1.5), 0.8, 0.8, True),
    *(_unit(1, 2, (2, 2, 2), 1, 1, True) for _ in range(5)),
)


def _transferability_profile(standardization: float) -> tuple[UnitLeverState, ...]:
    return (
        _unit(0.75, 1, (0.5, 0.5, 0.5), None, None, False),
        _unit(1, 2, (1, 1, 1), standardization, 0.8, True),
        _unit(1, 2, (1.5, 1.5, 1.5), standardization, 1, True),
        _unit(1, 2, (1, 2, 2), standardization, 1, True),
        *(_unit(1, 2, (2, 2, 2), standardization, 1, True) for _ in range(3)),
    )


CRT_PRESETS: Mapping[str, PresetDefinition] = MappingProxyType(
    {
        "default": PresetDefinition(
            preset_id="default",
            name="Default Levers",
            description="Use the existing reactor-specific CRT defaults.",
            source_reference="ACCERT CRT defaults",
            reactor_type=None,
            scalar_levers=MappingProxyType({}),
        ),
        "china_benchmark": PresetDefinition(
            preset_id="china_benchmark",
            name="China Benchmark",
            description="Illustrative AP1000 deployment-learning assumptions for China.",
            source_reference="FY26 EMANES-6 final report, Figure B-7-2",
            reactor_type="AP1000",
            scalar_levers=_scalars(
                design_completion=95,
                proficiency=1.5,
                units_to_best=3,
                standardization=80,
                modularity=True,
            ),
            unit_profile=_CHINA_PROFILE,
        ),
        "us_fast_learning": PresetDefinition(
            preset_id="us_fast_learning",
            name="U.S. Fast Learning",
            description="Illustrative AP1000 fast-learning pathway beginning with Vogtle-like conditions.",
            source_reference="FY26 EMANES-6 final report, Figure B-7-3",
            reactor_type="AP1000",
            scalar_levers=_scalars(
                design_completion=75,
                proficiency=0.5,
                units_to_best=3,
                standardization=80,
                modularity=False,
            ),
            unit_profile=_US_FAST_PROFILE,
        ),
        "us_medium_transferability": PresetDefinition(
            preset_id="us_medium_transferability",
            name="U.S. Medium Transferability",
            description="Illustrative AP1000 case with 90% cross-site standardization.",
            source_reference="FY26 EMANES-6 final report, Figure B-7-4",
            reactor_type="AP1000",
            scalar_levers=_scalars(
                design_completion=75,
                proficiency=0.5,
                units_to_best=4,
                standardization=90,
                modularity=False,
            ),
            unit_profile=_transferability_profile(0.9),
        ),
        "us_low_transferability": PresetDefinition(
            preset_id="us_low_transferability",
            name="U.S. Low Transferability",
            description="Illustrative AP1000 case with 80% cross-site standardization.",
            source_reference="FY26 EMANES-6 final report, Figure B-7-5",
            reactor_type="AP1000",
            scalar_levers=_scalars(
                design_completion=75,
                proficiency=0.5,
                units_to_best=4,
                standardization=80,
                modularity=False,
            ),
            unit_profile=_transferability_profile(0.8),
        ),
        "custom": PresetDefinition(
            preset_id="custom",
            name="Custom",
            description="Use the values currently entered in the CRT lever controls.",
            source_reference="User-defined",
            reactor_type=None,
            scalar_levers=MappingProxyType({}),
        ),
    }
)


def get_preset(preset_id: str) -> PresetDefinition:
    try:
        return CRT_PRESETS[preset_id]
    except KeyError as exc:
        raise ValueError(f"Unknown CRT lever preset: {preset_id}") from exc


def public_preset_metadata() -> dict[str, dict]:
    return {
        preset_id: {
            "name": preset.name,
            "description": preset.description,
            "source_reference": preset.source_reference,
            "reactor_type": preset.reactor_type,
            "scalar_levers": dict(preset.scalar_levers),
        }
        for preset_id, preset in CRT_PRESETS.items()
    }


def _changed(
    submitted: Mapping[str, object],
    defaults: Mapping[str, float | int],
    *keys: str,
) -> bool:
    return any(key in submitted and submitted[key] != defaults.get(key) for key in keys)


def _proficiency_series(initial: float, units_to_best: float, num_orders: int) -> list[float]:
    if units_to_best <= 0:
        raise ValueError("Units to best proficiency must be greater than zero")
    return [min(initial + (2.0 / units_to_best) * index, 2.0) for index in range(num_orders)]


def materialize_unit_profile(
    preset_id: str,
    num_orders: int,
    scalar_levers: Mapping[str, object] | None = None,
) -> tuple[UnitLeverState, ...]:
    preset = get_preset(preset_id)
    if num_orders < 1:
        raise ValueError("num_orders must be at least 1")
    if not preset.unit_profile:
        return ()

    profile = list(preset.unit_profile[:num_orders])
    if num_orders > len(profile):
        profile.extend([preset.unit_profile[-1]] * (num_orders - len(profile)))
    submitted = scalar_levers or {}
    defaults = preset.scalar_levers

    if _changed(submitted, defaults, "design_completion_percent"):
        profile[0] = replace(
            profile[0],
            design_completion=float(submitted["design_completion_percent"]) / 100.0,
        )
    if _changed(submitted, defaults, "design_maturity"):
        profile[0] = replace(profile[0], design_maturity=float(submitted["design_maturity"]))

    proficiency_fields = (
        ("proc_exp", "N_proc"),
        ("ae_exp", "N_AE"),
        ("ce_exp", "N_cons"),
    )
    for value_key, units_key in proficiency_fields:
        if not _changed(submitted, defaults, value_key, units_key):
            continue
        values = _proficiency_series(
            float(submitted.get(value_key, defaults[value_key])),
            float(submitted.get(units_key, defaults[units_key])),
            num_orders,
        )
        profile = [replace(unit, **{value_key: values[index]}) for index, unit in enumerate(profile)]

    if _changed(submitted, defaults, "standardization_percent"):
        value = float(submitted["standardization_percent"]) / 100.0
        profile = [
            unit if index == 0 else replace(unit, standardization=value)
            for index, unit in enumerate(profile)
        ]
    if _changed(submitted, defaults, "modularity_code"):
        profile[0] = replace(profile[0], modularity=bool(int(submitted["modularity_code"])))
    return tuple(profile)


def effective_unit_levers(inp: Mapping[str, object], n_th: int) -> dict[str, object]:
    """Return the effective lever values used for one plant in the orderbook."""
    if n_th < 1 or n_th > int(inp["num_orders"]):
        raise ValueError("n_th must be between 1 and num_orders")
    profile = inp.get("_unit_profile") or ()
    if profile:
        unit = profile[n_th - 1]
        standardization = unit.standardization
        if standardization is None:
            standardization = (
                min(0.7, float(inp["standardization_0"]))
                if n_th == 1
                else float(inp["standardization_0"])
            )
        return {
            "design_completion": unit.design_completion,
            "design_maturity": unit.design_maturity,
            "proc_exp": unit.proc_exp,
            "ae_exp": unit.ae_exp,
            "ce_exp": unit.ce_exp,
            "standardization": standardization,
            "transfer_efficiency": unit.transfer_efficiency,
            "modularity": "modularized" if unit.modularity else "stick_built",
            "profile_applied": True,
        }

    proc_exp = float(inp["proc_exp_0"])
    ae_exp = float(inp["ae_exp_0"])
    ce_exp = float(inp["ce_exp_0"])
    if n_th > 1:
        proc_exp = min(proc_exp + (2 / float(inp["N_proc"])) * (n_th - 1), 2)
        ae_exp = min(ae_exp + (2 / float(inp["N_AE"])) * (n_th - 1), 2)
        ce_exp = min(ce_exp + (2 / float(inp["N_cons"])) * (n_th - 1), 2)
    return {
        "design_completion": float(inp["design_completion_0"]) if n_th == 1 else 1.0,
        "design_maturity": inp["Design_Maturity_0"] if n_th == 1 else 2,
        "proc_exp": proc_exp,
        "ae_exp": ae_exp,
        "ce_exp": ce_exp,
        "standardization": float(inp["standardization_0"]),
        "transfer_efficiency": None,
        "modularity": inp["mod_0"] if n_th == 1 else "modularized",
        "profile_applied": False,
    }
