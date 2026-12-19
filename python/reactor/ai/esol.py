"""Delaney ESOL aqueous solubility ML pipeline using RDKit and scikit-learn."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import rdkit
import sklearn
from rdkit import Chem
from rdkit.Chem import Descriptors, rdFingerprintGenerator
from rdkit.Chem.Scaffolds import MurckoScaffold
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error

FEATURE_VERSION = "rdkit-desc8-morgan-r2-1024-v1"
MODEL_VERSION = "esol-rf-v1"
FP_RADIUS = 2
FP_BITS = 1024
DEFAULT_TANIMOTO_THRESHOLD = 0.30

SMILES_COL = "smiles"
TARGET_COL = "measured log solubility in mols per litre"

DESCRIPTOR_FUNCS = (
    ("MolWt", Descriptors.MolWt),
    ("MolLogP", Descriptors.MolLogP),
    ("TPSA", Descriptors.TPSA),
    ("NumHDonors", Descriptors.NumHDonors),
    ("NumHAcceptors", Descriptors.NumHAcceptors),
    ("NumRotatableBonds", Descriptors.NumRotatableBonds),
    ("RingCount", Descriptors.RingCount),
    ("FractionCSP3", Descriptors.FractionCSP3),
)
DESCRIPTOR_NAMES = tuple(name for name, _ in DESCRIPTOR_FUNCS)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_PATH = REPO_ROOT / "data" / "esol" / "delaney-processed.csv"
DEFAULT_MODEL_PATH = REPO_ROOT / "models" / "esol_rf.joblib"
DEFAULT_MANIFEST_PATH = REPO_ROOT / "models" / "esol_manifest.json"

_MORGAN_GEN = rdFingerprintGenerator.GetMorganGenerator(radius=FP_RADIUS, fpSize=FP_BITS)


@dataclass(frozen=True)
class MolRecord:
    canonical_smiles: str
    log_s: float
    scaffold: str


@dataclass(frozen=True)
class CleaningStats:
    raw_rows: int
    invalid_smiles: int
    invalid_target: int
    duplicate_rows_collapsed: int
    unique_molecules: int


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_smiles(smiles: str) -> Chem.Mol:
    if not isinstance(smiles, str) or not smiles.strip():
        raise ValueError("SMILES must be a non-empty string")
    mol = Chem.MolFromSmiles(smiles.strip())
    if mol is None:
        raise ValueError(f"invalid SMILES: {smiles!r}")
    return mol


def load_and_clean_esol(csv_path: Path | str) -> tuple[list[MolRecord], CleaningStats]:
    """Load only SMILES and measured logS, drop invalid rows, and deduplicate by canonical SMILES."""
    path = Path(csv_path)
    raw_rows = 0
    invalid_smiles = 0
    invalid_target = 0
    grouped_targets: dict[str, list[float]] = defaultdict(list)
    scaffolds: dict[str, str] = {}

    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            raw_rows += 1
            raw_smiles = (row.get(SMILES_COL) or "").strip()
            raw_target = (row.get(TARGET_COL) or "").strip()

            try:
                target = float(raw_target)
            except ValueError:
                invalid_target += 1
                continue
            if not math.isfinite(target):
                invalid_target += 1
                continue

            mol = Chem.MolFromSmiles(raw_smiles)
            if mol is None:
                invalid_smiles += 1
                continue

            canon = Chem.MolToSmiles(mol, canonical=True)
            grouped_targets[canon].append(target)
            if canon not in scaffolds:
                scaffolds[canon] = MurckoScaffold.MurckoScaffoldSmiles(
                    mol=mol, includeChirality=False
                )

    records = [
        MolRecord(
            canonical_smiles=canon,
            log_s=float(np.mean(values)),
            scaffold=scaffolds[canon],
        )
        for canon, values in sorted(grouped_targets.items())
    ]
    valid_rows = raw_rows - invalid_smiles - invalid_target
    stats = CleaningStats(
        raw_rows=raw_rows,
        invalid_smiles=invalid_smiles,
        invalid_target=invalid_target,
        duplicate_rows_collapsed=valid_rows - len(records),
        unique_molecules=len(records),
    )
    return records, stats


def featurize_mol(mol: Chem.Mol) -> tuple[np.ndarray, np.ndarray]:
    """Return (8 RDKit descriptors float32, 1024-bit Morgan fingerprint uint8)."""
    desc = np.array([float(fn(mol)) for _, fn in DESCRIPTOR_FUNCS], dtype=np.float32)
    if not np.all(np.isfinite(desc)):
        raise ValueError("non-finite molecular descriptor computed")
    fp = _MORGAN_GEN.GetFingerprintAsNumPy(mol).astype(np.uint8)
    return desc, fp


def featurize_records(records: list[MolRecord]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build combined feature matrix X, separate descriptor matrix, and fingerprint matrix."""
    descs = np.empty((len(records), len(DESCRIPTOR_FUNCS)), dtype=np.float32)
    fps = np.empty((len(records), FP_BITS), dtype=np.uint8)
    for i, rec in enumerate(records):
        mol = parse_smiles(rec.canonical_smiles)
        descs[i], fps[i] = featurize_mol(mol)
    X = np.hstack([descs, fps.astype(np.float32)])
    return X, descs, fps


def scaffold_split(
    records: list[MolRecord],
    train_frac: float = 0.70,
    val_frac: float = 0.15,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Deterministic Bemis-Murcko scaffold split (largest scaffolds first, zero overlap)."""
    if not (0.0 < train_frac < 1.0 and 0.0 < val_frac < 1.0 and train_frac + val_frac < 1.0):
        raise ValueError("train_frac and val_frac must be in (0, 1) and sum to < 1")

    groups: dict[str, list[int]] = defaultdict(list)
    for idx, rec in enumerate(records):
        groups[rec.scaffold].append(idx)

    # Larger scaffolds go to train; tie-break by scaffold SMILES for reproducibility.
    ordered_groups = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))

    n_total = len(records)
    train_cap = int(round(train_frac * n_total))
    val_cap = int(round(val_frac * n_total))

    train_idx: list[int] = []
    val_idx: list[int] = []
    test_idx: list[int] = []

    for _, indices in ordered_groups:
        if len(train_idx) + len(indices) <= train_cap:
            train_idx.extend(indices)
        elif len(val_idx) + len(indices) <= val_cap:
            val_idx.extend(indices)
        else:
            test_idx.extend(indices)

    train_scaffolds = {records[i].scaffold for i in train_idx}
    val_scaffolds = {records[i].scaffold for i in val_idx}
    test_scaffolds = {records[i].scaffold for i in test_idx}
    assert train_scaffolds.isdisjoint(val_scaffolds)
    assert train_scaffolds.isdisjoint(test_scaffolds)
    assert val_scaffolds.isdisjoint(test_scaffolds)

    return (
        np.array(train_idx, dtype=np.int64),
        np.array(val_idx, dtype=np.int64),
        np.array(test_idx, dtype=np.int64),
    )


def evaluate_predictions(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(root_mean_squared_error(y_true, y_pred)),
        "r2": float(r2_score(y_true, y_pred)),
    }


def max_tanimoto_similarity(fp: np.ndarray, ref_fps: np.ndarray) -> float:
    """Vectorized Tanimoto similarity between one binary fingerprint and training fingerprints."""
    q = fp.astype(np.float32)
    ref = ref_fps.astype(np.float32)
    intersection = ref @ q
    union = ref.sum(axis=1) + q.sum() - intersection
    sim = np.where(union > 0.0, intersection / union, 0.0)
    return float(sim.max()) if sim.size else 0.0


def check_out_of_domain(
    desc: np.ndarray,
    fp: np.ndarray,
    train_fps: np.ndarray,
    desc_min: np.ndarray,
    desc_max: np.ndarray,
    tanimoto_threshold: float = DEFAULT_TANIMOTO_THRESHOLD,
) -> dict[str, Any]:
    max_sim = max_tanimoto_similarity(fp, train_fps)
    out_of_range = [
        name
        for name, val, lo, hi in zip(DESCRIPTOR_NAMES, desc, desc_min, desc_max)
        if val < lo or val > hi
    ]
    in_domain = (max_sim >= tanimoto_threshold) and (len(out_of_range) == 0)
    return {
        "in_domain": bool(in_domain),
        "max_tanimoto": round(max_sim, 4),
        "tanimoto_threshold": tanimoto_threshold,
        "out_of_range_descriptors": out_of_range,
    }


def train_esol(
    csv_path: Path | str = DEFAULT_DATA_PATH,
    model_path: Path | str = DEFAULT_MODEL_PATH,
    manifest_path: Path | str = DEFAULT_MANIFEST_PATH,
    tanimoto_threshold: float = DEFAULT_TANIMOTO_THRESHOLD,
) -> dict[str, Any]:
    """Train mean baseline + RandomForestRegressor on ESOL using a leak-free scaffold split."""
    csv_p = Path(csv_path)
    model_p = Path(model_path)
    manifest_p = Path(manifest_path)

    records, stats = load_and_clean_esol(csv_p)
    X, descs, fps = featurize_records(records)
    y = np.array([r.log_s for r in records], dtype=np.float64)

    train_idx, val_idx, test_idx = scaffold_split(records)
    X_train, y_train = X[train_idx], y[train_idx]
    X_val, y_val = X[val_idx], y[val_idx]
    X_test, y_test = X[test_idx], y[test_idx]

    # Baseline fit strictly on training data.
    baseline = DummyRegressor(strategy="mean").fit(X_train, y_train)
    baseline_val = evaluate_predictions(y_val, baseline.predict(X_val))
    baseline_test = evaluate_predictions(y_test, baseline.predict(X_test))

    # Small CPU-friendly tuning grid evaluated on validation only (test stays untouched).
    candidates = [
        {"n_estimators": 200, "max_features": "sqrt", "min_samples_leaf": 1},
        {"n_estimators": 200, "max_features": "sqrt", "min_samples_leaf": 2},
        {"n_estimators": 200, "max_features": 0.3, "min_samples_leaf": 2},
    ]
    best_model = None
    best_params: dict[str, Any] = {}
    best_val_metrics: dict[str, float] = {}
    for params in candidates:
        rf = RandomForestRegressor(**params, random_state=42, n_jobs=-1)
        rf.fit(X_train, y_train)
        metrics = evaluate_predictions(y_val, rf.predict(X_val))
        if not best_val_metrics or metrics["mae"] < best_val_metrics["mae"]:
            best_model = rf
            best_params = params
            best_val_metrics = metrics

    assert best_model is not None
    rf_test = evaluate_predictions(y_test, best_model.predict(X_test))

    # OOD reference statistics come exclusively from training split.
    train_fps = fps[train_idx]
    train_desc_min = descs[train_idx].min(axis=0)
    train_desc_max = descs[train_idx].max(axis=0)
    val_max_sims = [max_tanimoto_similarity(fps[i], train_fps) for i in val_idx]
    test_ood_flags = [
        not check_out_of_domain(
            descs[i], fps[i], train_fps, train_desc_min, train_desc_max, tanimoto_threshold
        )["in_domain"]
        for i in test_idx
    ]

    artifact = {
        "model_version": MODEL_VERSION,
        "feature_version": FEATURE_VERSION,
        "descriptor_names": DESCRIPTOR_NAMES,
        "fp_radius": FP_RADIUS,
        "fp_bits": FP_BITS,
        "tanimoto_threshold": tanimoto_threshold,
        "model": best_model,
        "train_fps": train_fps,
        "train_desc_min": train_desc_min,
        "train_desc_max": train_desc_max,
    }
    model_p.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, model_p, compress=3)

    manifest = {
        "model_version": MODEL_VERSION,
        "feature_version": FEATURE_VERSION,
        "dataset": {
            "path": str(csv_p.name),
            "sha256": sha256_file(csv_p),
            "target": TARGET_COL,
            "units": "log10(mol/L)",
            "cleaning": asdict(stats),
        },
        "versions": {
            "rdkit": rdkit.__version__,
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
        },
        "split": {
            "method": "bemis_murcko_scaffold_largest_first",
            "train_count": int(len(train_idx)),
            "val_count": int(len(val_idx)),
            "test_count": int(len(test_idx)),
            "train_unique_scaffolds": len({records[i].scaffold for i in train_idx}),
            "val_unique_scaffolds": len({records[i].scaffold for i in val_idx}),
            "test_unique_scaffolds": len({records[i].scaffold for i in test_idx}),
        },
        "selected_hyperparameters": best_params,
        "metrics": {
            "mean_baseline": {"validation": baseline_val, "test": baseline_test},
            "random_forest": {"validation": best_val_metrics, "test": rf_test},
        },
        "ood": {
            "tanimoto_threshold": tanimoto_threshold,
            "val_max_tanimoto_p10": float(np.percentile(val_max_sims, 10)),
            "val_max_tanimoto_median": float(np.median(val_max_sims)),
            "test_flagged_out_of_domain_count": int(sum(test_ood_flags)),
            "test_flagged_out_of_domain_fraction": float(np.mean(test_ood_flags)),
        },
        "limitations": [
            "Uncertainty is not calibrated; point estimates only.",
            "Tanimoto similarity measures structural proximity, not chemical safety.",
            "Trained on aqueous solubility (ESOL) only; do not extrapolate to other solvents or safety decisions.",
        ],
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    manifest_p.parent.mkdir(parents=True, exist_ok=True)
    manifest_p.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def predict_solubility(
    smiles: str,
    model_path: Path | str = DEFAULT_MODEL_PATH,
) -> dict[str, Any]:
    """Load our saved ESOL artifact and predict logS with explicit out-of-domain status."""
    mol = parse_smiles(smiles)
    artifact = joblib.load(Path(model_path))
    if artifact.get("feature_version") != FEATURE_VERSION:
        raise ValueError(
            f"feature version mismatch: artifact={artifact.get('feature_version')!r}, code={FEATURE_VERSION!r}"
        )

    desc, fp = featurize_mol(mol)
    X = np.hstack([desc, fp.astype(np.float32)]).reshape(1, -1)
    pred = float(artifact["model"].predict(X)[0])

    ood = check_out_of_domain(
        desc,
        fp,
        artifact["train_fps"],
        artifact["train_desc_min"],
        artifact["train_desc_max"],
        artifact["tanimoto_threshold"],
    )
    warnings: list[str] = []
    if not ood["in_domain"]:
        warnings.append(
            "Input is out of training domain (low structural similarity and/or descriptor extrapolation); treat prediction as unreliable."
        )
    warnings.append("ML prediction is research output only; not calibrated uncertainty or safety evidence.")

    return {
        "kind": "ml_prediction",
        "model_version": artifact["model_version"],
        "feature_version": artifact["feature_version"],
        "canonical_smiles": Chem.MolToSmiles(mol, canonical=True),
        "predicted_log_s": pred,
        "units": "log10(mol/L)",
        "uncertainty": "not calibrated",
        "ood": ood,
        "warnings": warnings,
    }


if __name__ == "__main__":
    print(json.dumps(train_esol(), indent=2))
