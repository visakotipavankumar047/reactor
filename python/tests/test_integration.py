from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import reactor

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"


def test_convert_unit_analytical():
    assert reactor.convert_unit("temperature", 0.0, "C", "K") == pytest.approx(273.15)
    assert reactor.convert_unit("temperature", 100.0, "C", "F") == pytest.approx(212.0)
    assert reactor.convert_unit("mass_flow", 1.0, "kg/s", "kg/h") == pytest.approx(3600.0)
    assert reactor.convert_unit("pressure", 1.0, "atm", "Pa") == pytest.approx(101_325.0)


@pytest.mark.parametrize(
    "args",
    [
        ("temperature", -274.0, "C", "K"),
        ("temperature", float("nan"), "K", "C"),
        ("pressure", -1.0, "bar", "Pa"),
        ("mass_flow", 1.0, "kg/s", "tons/day"),
        ("unknown", 1.0, "m", "cm"),
    ],
)
def test_convert_unit_rejects_invalid_inputs(args):
    with pytest.raises(ValueError):
        reactor.convert_unit(*args)


def test_mass_fractions():
    w = reactor.mass_fractions([3.0, 2.0])
    assert w == pytest.approx([0.6, 0.4])
    assert reactor.mass_fractions([0.0, 0.0]) is None

    with pytest.raises(ValueError):
        reactor.mass_fractions([])
    with pytest.raises(ValueError):
        reactor.mass_fractions([-1.0, 2.0])


def test_mix_streams_analytical_and_zero_flow():
    res = reactor.mix_streams(
        ["A", "B"],
        [
            {"flows": [1.0, 1.0], "temperature_k": 298.15, "pressure_pa": 101_325.0},
            {"flows": [2.0, 1.0], "temperature_k": 310.0, "pressure_pa": 101_325.0},
        ],
    )
    assert res["status"] == "converged"
    assert res["component_names"] == ["A", "B"]
    assert res["outlet_flows_kg_s"] == pytest.approx([3.0, 2.0])
    assert res["mass_fractions"] == pytest.approx([0.6, 0.4])
    assert res["total_inlet_kg_s"] == pytest.approx(5.0)
    assert res["total_outlet_kg_s"] == pytest.approx(5.0)
    assert res["residual_kg_s"] == pytest.approx(0.0)

    zero = reactor.mix_streams(
        ["A", "B"],
        [{"flows": [0.0, 0.0], "temperature_k": 298.15, "pressure_pa": 101_325.0}],
    )
    assert zero["mass_fractions"] is None


def test_mix_streams_validation_errors():
    with pytest.raises(ValueError, match="missing key 'flows'"):
        reactor.mix_streams(["A"], [{"temperature_k": 300.0, "pressure_pa": 101_325.0}])

    with pytest.raises(ValueError, match="expected 2"):
        reactor.mix_streams(
            ["A", "B"],
            [{"flows": [1.0], "temperature_k": 300.0, "pressure_pa": 101_325.0}],
        )

    with pytest.raises(ValueError, match="must be a dict"):
        reactor.mix_streams(["A"], ["not-a-dict"])


def test_parse_compound_json_real_fixtures():
    ethanol_raw = (FIXTURES / "pubchem_ethanol.json").read_text(encoding="utf-8")
    ethanol = reactor.parse_compound_json(ethanol_raw)
    assert ethanol == {
        "cid": 702,
        "title": "Ethanol",
        "molecular_formula": "C2H6O",
        "molecular_weight": 46.07,
        "smiles": "CCO",
        "iupac_name": "ethanol",
        "source": "PubChem PUG REST",
    }

    not_found_raw = (FIXTURES / "pubchem_not_found.json").read_text(encoding="utf-8")
    assert reactor.parse_compound_json(not_found_raw) is None

    with pytest.raises(ValueError):
        reactor.parse_compound_json("{not json")

    with pytest.raises(ValueError):
        reactor.parse_compound_json(
            '{"PropertyTable":{"Properties":[{"CID":1,"MolecularWeight":"NaN"}]}}'
        )


def test_search_compound_input_validation():
    with pytest.raises(ValueError):
        reactor.search_compound("   ")

    for bad_timeout in (0.0, -1.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            reactor.search_compound("ethanol", timeout_secs=bad_timeout)


def test_mix_streams_thread_safe():
    def run_once(scale):
        res = reactor.mix_streams(
            ["A", "B"],
            [
                {"flows": [1.0 * scale, 1.0 * scale], "temperature_k": 300.0, "pressure_pa": 101_325.0},
                {"flows": [2.0 * scale, 1.0 * scale], "temperature_k": 300.0, "pressure_pa": 101_325.0},
            ],
        )
        return res["total_outlet_kg_s"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        totals = list(pool.map(run_once, [1.0, 2.0, 3.0, 4.0]))
    assert totals == pytest.approx([5.0, 10.0, 15.0, 20.0])


def test_new_pubchem_endpoints_input_validation_and_sqlite_cache(tmp_path: Path):
    from reactor.storage import history

    with pytest.raises(ValueError):
        reactor.search_by_formula("   ")
    with pytest.raises(ValueError):
        reactor.suggest_compound_names("   ")
    with pytest.raises(ValueError):
        reactor.fetch_compounds_by_cids([702], timeout_secs=-1.0)

    db = tmp_path / "cache.sqlite3"
    saved = history.upsert_compounds(
        [
            {
                "cid": 702,
                "title": "Ethanol",
                "molecular_formula": "C2H6O",
                "molecular_weight": 46.07,
                "smiles": "CCO",
                "iupac_name": "ethanol",
                "source": "PubChem PUG REST",
            }
        ],
        db_path=db,
    )
    assert saved == 1
    assert history.count_cached_compounds(db_path=db) == 1
    assert history.list_cached_compounds("C2H6O", db_path=db)[0]["cid"] == 702
