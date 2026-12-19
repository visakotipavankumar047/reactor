from pathlib import Path

import pytest

from reactor.resolve import resolve_candidates
from reactor.storage import history


def test_resolve_formula_name_and_smiles_offline(tmp_path: Path):
    db = tmp_path / "cache.sqlite3"
    history.upsert_compounds(
        [
            {
                "cid": 962,
                "title": "Water",
                "molecular_formula": "H2O",
                "molecular_weight": 18.015,
                "smiles": "O",
                "iupac_name": "oxidane",
                "source": "PubChem PUG REST",
            },
            {
                "cid": 784,
                "title": "Hydrogen Peroxide",
                "molecular_formula": "H2O2",
                "molecular_weight": 34.014,
                "smiles": "OO",
                "iupac_name": "hydrogen peroxide",
                "source": "PubChem PUG REST",
            },
            {
                "cid": 702,
                "title": "Ethanol",
                "molecular_formula": "C2H6O",
                "molecular_weight": 46.07,
                "smiles": "CCO",
                "iupac_name": "ethanol",
                "source": "PubChem PUG REST",
            },
        ],
        db_path=db,
    )

    # Exact formula match must NOT confuse H2O with H2O2.
    h2o = resolve_candidates("Formula", "h2o", allow_network=False, db_path=db)
    assert [c["cid"] for c in h2o] == [962]
    assert h2o[0]["smiles"] == "O"

    eth = resolve_candidates("Name", "ethanol", allow_network=False, db_path=db)
    assert eth[0]["smiles"] == "CCO"

    direct = resolve_candidates("SMILES", "CC(=O)C", allow_network=False, db_path=db)
    assert direct[0]["smiles"] == "CC(=O)C"

    with pytest.raises(ValueError, match="not found"):
        resolve_candidates("Formula", "C99H200", allow_network=False, db_path=db)

    with pytest.raises(ValueError, match="must not be empty"):
        resolve_candidates("Formula", "   ", allow_network=False, db_path=db)
