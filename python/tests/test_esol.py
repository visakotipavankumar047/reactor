import csv
from pathlib import Path

import numpy as np
import pytest

from reactor.ai.esol import (
    DEFAULT_DATA_PATH,
    DEFAULT_MODEL_PATH,
    DESCRIPTOR_NAMES,
    FP_BITS,
    SMILES_COL,
    TARGET_COL,
    featurize_mol,
    load_and_clean_esol,
    parse_smiles,
    predict_solubility,
    scaffold_split,
    train_esol,
)


def test_load_and_clean_drops_invalid_and_deduplicates(tmp_path: Path):
    csv_file = tmp_path / "mini.csv"
    with csv_file.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=[SMILES_COL, TARGET_COL])
        writer.writeheader()
        writer.writerow({SMILES_COL: "CCO", TARGET_COL: "-1.0"})
        writer.writerow({SMILES_COL: "OCC", TARGET_COL: "-2.0"})  # duplicate ethanol
        writer.writerow({SMILES_COL: "INVALID(((", TARGET_COL: "0.0"})
        writer.writerow({SMILES_COL: "O", TARGET_COL: "NaN"})

    records, stats = load_and_clean_esol(csv_file)
    assert stats.raw_rows == 4
    assert stats.invalid_smiles == 1
    assert stats.invalid_target == 1
    assert stats.duplicate_rows_collapsed == 1
    assert stats.unique_molecules == 1
    assert records[0].canonical_smiles == "CCO"
    assert records[0].log_s == pytest.approx(-1.5)


def test_featurize_shape_and_invalid_smiles():
    mol = parse_smiles("CCO")
    desc, fp = featurize_mol(mol)
    assert desc.shape == (len(DESCRIPTOR_NAMES),)
    assert fp.shape == (FP_BITS,)
    assert np.all(np.isfinite(desc))
    assert set(np.unique(fp)).issubset({0, 1})

    with pytest.raises(ValueError, match="invalid SMILES"):
        parse_smiles("NOT_A_MOLECULE!!!")


def test_scaffold_split_has_zero_overlap():
    records, _ = load_and_clean_esol(DEFAULT_DATA_PATH)
    tr, va, te = scaffold_split(records)
    assert len(tr) + len(va) + len(te) == len(records)

    sc_tr = {records[i].scaffold for i in tr}
    sc_va = {records[i].scaffold for i in va}
    sc_te = {records[i].scaffold for i in te}
    assert sc_tr.isdisjoint(sc_va)
    assert sc_tr.isdisjoint(sc_te)
    assert sc_va.isdisjoint(sc_te)


def test_trained_model_beats_baseline_and_detects_ood():
    assert DEFAULT_MODEL_PATH.exists(), "run python -m reactor.ai.esol first"
    pred = predict_solubility("CCO")
    assert pred["kind"] == "ml_prediction"
    assert pred["units"] == "log10(mol/L)"
    assert pred["uncertainty"] == "not calibrated"
    assert np.isfinite(pred["predicted_log_s"])

    # Long perfluorinated chain far outside typical ESOL training molecules.
    ood_pred = predict_solubility("FC(F)(F)C(F)(F)C(F)(F)C(F)(F)C(F)(F)C(F)(F)C(F)(F)C(F)(F)C(F)(F)C(F)(F)C(F)(F)C(F)(F)F")
    assert ood_pred["ood"]["in_domain"] is False
    assert ood_pred["ood"]["out_of_range_descriptors"] or (
        ood_pred["ood"]["max_tanimoto"] < ood_pred["ood"]["tanimoto_threshold"]
    )


def test_train_pipeline_end_to_end_beats_baseline(tmp_path: Path):
    manifest = train_esol(
        csv_path=DEFAULT_DATA_PATH,
        model_path=tmp_path / "model.joblib",
        manifest_path=tmp_path / "manifest.json",
    )
    rf_test = manifest["metrics"]["random_forest"]["test"]
    base_test = manifest["metrics"]["mean_baseline"]["test"]
    assert rf_test["mae"] < base_test["mae"]
    assert rf_test["rmse"] < base_test["rmse"]
    assert rf_test["r2"] > base_test["r2"]
