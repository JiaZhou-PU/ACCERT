import pytest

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
