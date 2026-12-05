import math

import pytest

from crt import run_one_scenario
from crt.api import effective_unit_levers, normalize_levers
from crt.presets import CRT_PRESETS, get_preset, materialize_unit_profile, public_preset_metadata


pytestmark = pytest.mark.core


EXPECTED_NAMES = {
    "default": "Default Levers",
    "china_benchmark": "China Benchmark",
    "us_fast_learning": "U.S. Fast Learning",
    "us_medium_transferability": "U.S. Medium Transferability",
    "us_low_transferability": "U.S. Low Transferability",
    "custom": "Custom",
}


def _profile_values(preset_id, field):
    return [getattr(unit, field) for unit in materialize_unit_profile(preset_id, 7)]


def test_registry_contains_the_supported_report_presets_and_safe_public_metadata():
    assert {preset_id: preset.name for preset_id, preset in CRT_PRESETS.items()} == EXPECTED_NAMES

    for preset_id in (
        "china_benchmark",
        "us_fast_learning",
        "us_medium_transferability",
        "us_low_transferability",
    ):
        preset = get_preset(preset_id)
        assert preset.reactor_type == "AP1000"
        assert preset.source_reference.startswith("FY26 EMANES-6 final report")
        assert preset.scalar_levers["num_orders"] == 7
        assert preset.scalar_levers["num_NOAK"] == 3
        assert preset.scalar_levers["interest_percent"] == 0
        assert preset.scalar_levers["itc_percent"] == 0
        assert preset.scalar_levers["n_itc"] == 0

    metadata = public_preset_metadata()
    assert set(metadata) == set(EXPECTED_NAMES)
    assert metadata["china_benchmark"]["name"] == "China Benchmark"
    assert metadata["china_benchmark"]["reactor_type"] == "AP1000"
    assert metadata["china_benchmark"]["source_reference"].endswith("Figure B-7-2")
    assert "unit_profile" not in metadata["china_benchmark"]
    assert "profile" not in metadata["china_benchmark"]
    assert "SAI-EMANES6-final.pdf" not in repr(metadata)


def test_china_benchmark_matches_figure_b_7_2():
    assert _profile_values("china_benchmark", "design_completion") == pytest.approx(
        [0.95, 0.95, 1, 1, 1, 1, 1]
    )
    assert _profile_values("china_benchmark", "design_maturity") == [1, 1, 2, 2, 2, 2, 2]
    for field in ("proc_exp", "ae_exp", "ce_exp"):
        assert _profile_values("china_benchmark", field) == pytest.approx(
            [1.5, 1.5, 2, 2, 2, 2, 2]
        )
    assert _profile_values("china_benchmark", "standardization") == pytest.approx(
        [0.8, 0.8, 1, 1, 1, 1, 1]
    )
    assert _profile_values("china_benchmark", "transfer_efficiency") == pytest.approx(
        [0.8, 0.8, 1, 1, 1, 1, 1]
    )
    assert _profile_values("china_benchmark", "modularity") == [True] * 7


def test_us_fast_learning_matches_figure_b_7_3():
    assert _profile_values("us_fast_learning", "design_completion") == pytest.approx(
        [0.75, 1, 1, 1, 1, 1, 1]
    )
    assert _profile_values("us_fast_learning", "design_maturity") == [1, 2, 2, 2, 2, 2, 2]
    for field in ("proc_exp", "ae_exp", "ce_exp"):
        assert _profile_values("us_fast_learning", field) == pytest.approx(
            [0.5, 1.5, 2, 2, 2, 2, 2]
        )
    assert _profile_values("us_fast_learning", "standardization") == [None, 0.8, 1, 1, 1, 1, 1]
    assert _profile_values("us_fast_learning", "transfer_efficiency") == [None, 0.8, 1, 1, 1, 1, 1]
    assert _profile_values("us_fast_learning", "modularity") == [False, True, True, True, True, True, True]


@pytest.mark.parametrize(
    ("preset_id", "standardization"),
    [
        ("us_medium_transferability", 0.9),
        ("us_low_transferability", 0.8),
    ],
)
def test_us_transferability_profiles_match_figures_b_7_4_and_b_7_5(preset_id, standardization):
    assert _profile_values(preset_id, "design_completion") == pytest.approx([0.75, 1, 1, 1, 1, 1, 1])
    assert _profile_values(preset_id, "design_maturity") == [1, 2, 2, 2, 2, 2, 2]
    assert _profile_values(preset_id, "proc_exp") == pytest.approx([0.5, 1, 1.5, 1, 2, 2, 2])
    assert _profile_values(preset_id, "ae_exp") == pytest.approx([0.5, 1, 1.5, 2, 2, 2, 2])
    assert _profile_values(preset_id, "ce_exp") == pytest.approx([0.5, 1, 1.5, 2, 2, 2, 2])
    assert _profile_values(preset_id, "standardization") == [
        None,
        standardization,
        standardization,
        standardization,
        standardization,
        standardization,
        standardization,
    ]
    assert _profile_values(preset_id, "transfer_efficiency") == [None, 0.8, 1, 1, 1, 1, 1]
    assert _profile_values(preset_id, "modularity") == [False, True, True, True, True, True, True]


def test_profiles_resize_without_inventing_new_later_unit_values():
    three = materialize_unit_profile("china_benchmark", 3)
    nine = materialize_unit_profile("china_benchmark", 9)

    assert len(three) == 3
    assert len(nine) == 9
    assert three == materialize_unit_profile("china_benchmark", 7)[:3]
    assert nine[7] == nine[6]
    assert nine[8] == nine[6]


def test_default_custom_and_unknown_presets_do_not_create_report_profiles():
    assert materialize_unit_profile("default", 7) == ()
    assert materialize_unit_profile("custom", 7) == ()
    with pytest.raises(ValueError, match="Unknown CRT lever preset"):
        get_preset("forged")
    with pytest.raises(ValueError, match="Unknown CRT lever preset"):
        materialize_unit_profile("forged", 7)


def test_scalar_edits_overlay_only_the_related_profile_values():
    original = materialize_unit_profile("us_medium_transferability", 7)
    changed = materialize_unit_profile(
        "us_medium_transferability",
        7,
        {
            **get_preset("us_medium_transferability").scalar_levers,
            "design_completion_percent": 82,
            "proc_exp": 0.75,
            "N_proc": 4,
            "standardization_percent": 85,
            "modularity_code": 1,
        },
    )

    assert changed[0].design_completion == pytest.approx(0.82)
    assert [unit.design_completion for unit in changed[1:]] == [unit.design_completion for unit in original[1:]]
    assert [unit.proc_exp for unit in changed] == pytest.approx([0.75, 1.25, 1.75, 2, 2, 2, 2])
    assert [unit.ae_exp for unit in changed] == [unit.ae_exp for unit in original]
    assert [unit.standardization for unit in changed] == [None, 0.85, 0.85, 0.85, 0.85, 0.85, 0.85]
    assert changed[0].modularity is True
    assert [unit.modularity for unit in changed[1:]] == [unit.modularity for unit in original[1:]]


def _levers(**overrides):
    values = {
        "num_orders": 7,
        "num_NOAK": 3,
        "itc_percent": 0,
        "n_itc": 0,
        "interest_percent": 0,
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
    }
    values.update(overrides)
    return values


def _config(**overrides):
    values = {
        "reactor_type": "AP1000",
        "f_22": 250_000_000,
        "f_2321": 150_000_000,
        "land_cost_per_acre_0": 22_000,
        "construction_duration_0": 76,
        "startup_0": 28,
        "staggering_ratio": 0.75,
    }
    values.update(overrides)
    return values


def test_normalization_resolves_report_profiles_but_preserves_scalar_progression():
    preset = normalize_levers(
        _levers(**get_preset("china_benchmark").scalar_levers, preset_id="china_benchmark")
    )
    china_unit_2 = effective_unit_levers(preset, 2)
    assert china_unit_2["design_completion"] == pytest.approx(0.95)
    assert china_unit_2["design_maturity"] == 1
    assert china_unit_2["proc_exp"] == pytest.approx(1.5)
    assert china_unit_2["standardization"] == pytest.approx(0.8)
    assert china_unit_2["transfer_efficiency"] == pytest.approx(0.8)
    assert china_unit_2["modularity"] == "modularized"

    scalar = normalize_levers(_levers(num_orders=3, num_NOAK=3))
    scalar_unit_1 = effective_unit_levers(scalar, 1)
    scalar_unit_3 = effective_unit_levers(scalar, 3)
    assert scalar_unit_1["design_completion"] == pytest.approx(0.7)
    assert scalar_unit_1["design_maturity"] == 1
    assert scalar_unit_3["design_completion"] == pytest.approx(1)
    assert scalar_unit_3["design_maturity"] == 2
    assert scalar_unit_3["proc_exp"] == pytest.approx(min(0.5 + (2 / 3) * 2, 2))
    assert scalar_unit_3["standardization"] == pytest.approx(0.8)
    assert scalar_unit_3["transfer_efficiency"] is None
    assert scalar_unit_3["modularity"] == "modularized"


@pytest.mark.parametrize("preset_id", ["china_benchmark", "us_fast_learning"])
def test_report_presets_run_through_the_existing_crt_model(preset_id):
    preset_levers = _levers(**get_preset(preset_id).scalar_levers, preset_id=preset_id)
    result = run_one_scenario(_config(), preset_levers)
    scalar_result = run_one_scenario(
        _config(),
        _levers(**get_preset(preset_id).scalar_levers),
    )
    changed_basis = run_one_scenario(
        _config(land_cost_per_acre_0=44_000),
        preset_levers,
    )

    assert all(result[f"OCC_{unit}"] > 0 for unit in range(1, 8))
    assert result["OCC_2"] != pytest.approx(scalar_result["OCC_2"])
    assert result["OCC_1"] != pytest.approx(changed_basis["OCC_1"])
    assert result["occNOAKUnit"] == pytest.approx(result["OCC_3"])


def test_us_report_preset_endpoints_are_reproducible_and_ordered():
    preset_ids = (
        "us_fast_learning",
        "us_medium_transferability",
        "us_low_transferability",
    )
    endpoints = {}
    for preset_id in preset_ids:
        preset = get_preset(preset_id)
        result = run_one_scenario(
            _config(),
            _levers(**preset.scalar_levers, preset_id=preset_id),
        )
        endpoints[preset_id] = result["occNOAKUnit"]

    assert all(math.isfinite(value) and value > 0 for value in endpoints.values())
    assert endpoints["us_fast_learning"] < endpoints["us_medium_transferability"]
    assert endpoints["us_medium_transferability"] < endpoints["us_low_transferability"]
    assert endpoints["us_fast_learning"] == pytest.approx(4_448, rel=0.05)
    assert endpoints["us_medium_transferability"] == pytest.approx(5_300, rel=0.05)

    repeated = run_one_scenario(
        _config(),
        _levers(
            **get_preset("us_medium_transferability").scalar_levers,
            preset_id="us_medium_transferability",
        ),
    )
    assert repeated["occNOAKUnit"] == pytest.approx(endpoints["us_medium_transferability"])
