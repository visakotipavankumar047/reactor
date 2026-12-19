"""Resolve chemical Formula, Name, or SMILES to candidate compound records."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import reactor
from reactor.storage import history


def _exact_formula_matches(rows: list[dict[str, Any]], formula: str) -> list[dict[str, Any]]:
    target = formula.strip().lower()
    return [
        r
        for r in rows
        if (r.get("molecular_formula") or "").strip().lower() == target and r.get("smiles")
    ]


def _exact_name_matches(rows: list[dict[str, Any]], name: str) -> list[dict[str, Any]]:
    target = name.strip().lower()
    exact = [
        r
        for r in rows
        if r.get("smiles")
        and (
            (r.get("title") or "").strip().lower() == target
            or (r.get("iupac_name") or "").strip().lower() == target
        )
    ]
    return exact or [r for r in rows if r.get("smiles")]


def resolve_candidates(
    mode: str,
    query: str,
    *,
    allow_network: bool = True,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Return matching compounds with `smiles` for `mode` in {'Formula', 'Name', 'SMILES'}."""
    cleaned = query.strip()
    if not cleaned:
        raise ValueError(f"{mode} must not be empty")

    if mode == "SMILES":
        return [
            {
                "cid": None,
                "title": cleaned,
                "molecular_formula": None,
                "molecular_weight": None,
                "smiles": cleaned,
                "iupac_name": None,
                "source": "Direct SMILES input",
            }
        ]

    kwargs: dict[str, Any] = {} if db_path is None else {"db_path": db_path}

    if mode == "Formula":
        cached = _exact_formula_matches(history.list_cached_compounds(cleaned, **kwargs), cleaned)
        if cached:
            return cached
        if not allow_network:
            raise ValueError(f"Formula {cleaned!r} not found in local cache")
        fetched = reactor.search_by_formula(cleaned, max_records=10, timeout_secs=15.0)
        with_smiles = _exact_formula_matches(fetched, cleaned) or [c for c in fetched if c.get("smiles")]
        if not with_smiles:
            raise ValueError(f"No PubChem compound with SMILES found for formula {cleaned!r}")
        history.upsert_compounds(with_smiles, **kwargs)
        return with_smiles

    if mode == "Name":
        cached = _exact_name_matches(history.list_cached_compounds(cleaned, **kwargs), cleaned)
        if cached:
            return cached
        if not allow_network:
            raise ValueError(f"Compound {cleaned!r} not found in local cache")
        found = reactor.search_compound(cleaned, timeout_secs=10.0)
        if not found or not found.get("smiles"):
            raise ValueError(f"No PubChem compound with SMILES found for name {cleaned!r}")
        history.upsert_compounds([found], **kwargs)
        return [found]

    raise ValueError(f"Unsupported input mode: {mode!r} (expected Formula, Name, or SMILES)")
