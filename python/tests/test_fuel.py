import pytest
import reactor


def test_list_reference_fuels_contains_documented_entries():
    fuels = reactor.list_reference_fuels()
    formulas = {f["formula"] for f in fuels}
    assert {"CH4O", "C2H6O", "C7H16", "C8H18", "CH4", "H2O"}.issubset(formulas)


def test_analyze_fuel_blend_ethanol_octane_and_water_dilution():
    e85 = reactor.analyze_fuel_blend(
        [
            {"formula": "C2H6O", "mass_kg": 0.85, "temperature_k": 298.15},
            {"formula": "C8H18", "mass_kg": 0.15, "temperature_k": 308.15},
        ]
    )
    assert e85["status"] == "supported"
    assert e85["total_mass_kg"] == pytest.approx(1.0)
    assert e85["blend_lhv_mj_kg"] == pytest.approx(0.85 * 26.8 + 0.15 * 44.3)
    assert e85["stoich_air_fuel_ratio"] > 8.0

    # Unknown formula withholds heating values instead of fabricating numbers.
    unknown = reactor.analyze_fuel_blend(
        [{"formula": "C12H22O11", "mass_kg": 1.0, "temperature_k": 298.15}]
    )
    assert unknown["status"] == "partial_unsupported_fuel_data"
    assert unknown["blend_lhv_mj_kg"] is None
    assert unknown["unsupported_formulas"] == ["C12H22O11"]


def test_analyze_fuel_blend_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        reactor.analyze_fuel_blend([])
    with pytest.raises(ValueError):
        reactor.analyze_fuel_blend([{"formula": "C2H6O", "mass_kg": -0.5, "temperature_k": 298.15}])
    with pytest.raises(ValueError):
        reactor.analyze_fuel_blend([{"formula": "C2H6O", "mass_kg": 1.0, "temperature_k": -5.0}])
