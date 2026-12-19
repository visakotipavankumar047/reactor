"""RDKit 3D conformer builder and PyVistaQt molecular renderer."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import numpy as np

# CPK-inspired colors for dark Scientific Graphite background.
ATOM_COLORS: dict[str, str] = {
    "H": "#E2E8F0",
    "C": "#64748B",
    "N": "#5BC8FF",
    "O": "#F87171",
    "F": "#34D399",
    "Cl": "#4ADE80",
    "Br": "#FB923C",
    "I": "#A78BFA",
    "S": "#FBBF24",
    "P": "#F97316",
}
DEFAULT_ATOM_COLOR = "#C4B5FD"

# Covalent/display radii (Angstroms, scaled by representation mode).
VDW_RADII: dict[str, float] = {
    "H": 1.10,
    "C": 1.70,
    "N": 1.55,
    "O": 1.52,
    "F": 1.47,
    "Cl": 1.75,
    "Br": 1.85,
    "I": 1.98,
    "S": 1.80,
    "P": 1.80,
}


@dataclass(frozen=True)
class ConformerData:
    canonical_smiles: str
    geometry_source: str
    atoms: list[dict[str, Any]]
    bonds: list[tuple[int, int, float]]
    coords: np.ndarray


def build_conformer(smiles: str) -> ConformerData:
    """Compute a 3D conformer using RDKit ETKDGv3 + MMFF94 (fallback UFF)."""
    from rdkit import Chem
    from rdkit.Chem import AllChem

    cleaned = smiles.strip()
    if not cleaned:
        raise ValueError("SMILES must not be empty")
    mol = Chem.MolFromSmiles(cleaned)
    if mol is None:
        raise ValueError(f"Invalid SMILES: {cleaned!r}")

    canonical = Chem.MolToSmiles(mol, canonical=True)
    mol_h = Chem.AddHs(mol)

    params = AllChem.ETKDGv3()
    params.randomSeed = 42
    status = AllChem.EmbedMolecule(mol_h, params)
    if status != 0:
        status = AllChem.EmbedMolecule(mol_h, useRandomCoords=True, randomSeed=42)
    if status != 0:
        raise ValueError(f"RDKit could not embed 3D coordinates for {cleaned!r}")

    opt_label = "RDKit ETKDGv3 (unoptimized)"
    try:
        if AllChem.MMFFHasAllMoleculeParams(mol_h):
            AllChem.MMFFOptimizeMolecule(mol_h, maxIters=200)
            opt_label = "RDKit ETKDGv3 + MMFF94"
        else:
            AllChem.UFFOptimizeMolecule(mol_h, maxIters=200)
            opt_label = "RDKit ETKDGv3 + UFF"
    except Exception:  # noqa: BLE001 — keep embedded geometry if force field fails
        pass

    conf = mol_h.GetConformer()
    coords = np.array(
        [[conf.GetAtomPosition(i).x, conf.GetAtomPosition(i).y, conf.GetAtomPosition(i).z] for i in range(mol_h.GetNumAtoms())],
        dtype=np.float64,
    )
    # Center molecule at origin for clean camera framing.
    coords -= coords.mean(axis=0, keepdims=True)

    atoms = []
    for i, atom in enumerate(mol_h.GetAtoms()):
        atoms.append(
            {
                "index": i,
                "symbol": atom.GetSymbol(),
                "atomic_num": atom.GetAtomicNum(),
                "formal_charge": atom.GetFormalCharge(),
                "hybridization": str(atom.GetHybridization()),
                "x": float(coords[i, 0]),
                "y": float(coords[i, 1]),
                "z": float(coords[i, 2]),
            }
        )

    bonds = [
        (b.GetBeginAtomIdx(), b.GetEndAtomIdx(), float(b.GetBondTypeAsDouble()))
        for b in mol_h.GetBonds()
    ]
    return ConformerData(
        canonical_smiles=canonical,
        geometry_source=opt_label,
        atoms=atoms,
        bonds=bonds,
        coords=coords,
    )


def create_pyvista_interactor(parent: Any) -> Any:
    """Lazy-import PyVistaQt configured for PySide6."""
    os.environ.setdefault("QT_API", "pyside6")
    from pyvistaqt import QtInteractor

    plotter = QtInteractor(parent)
    plotter.set_background("#090B10", top="#111622")
    plotter.add_axes(color="#8B97AB")
    return plotter


def render_conformer(
    plotter: Any,
    conf: ConformerData,
    mode: str = "Ball & Stick",
    highlight_index: int | None = None,
) -> None:
    """Render atoms and bonds in PyVistaQt using the chosen representation mode."""
    import pyvista as pv

    plotter.clear()

    atom_scale = {"Ball & Stick": 0.28, "Spacefill": 0.90, "Stick": 0.14}.get(mode, 0.28)
    bond_radius = {"Ball & Stick": 0.08, "Spacefill": 0.0, "Stick": 0.11}.get(mode, 0.08)

    if bond_radius > 0.0:
        for i, j, order in conf.bonds:
            p1 = conf.coords[i]
            p2 = conf.coords[j]
            vec = p2 - p1
            length = float(np.linalg.norm(vec))
            if length < 1e-6:
                continue
            mid = 0.5 * (p1 + p2)
            # Draw slight offset twin/triple cylinders for double/triple bonds.
            direction = vec / length
            ref = np.array([0.0, 0.0, 1.0]) if abs(direction[2]) < 0.9 else np.array([0.0, 1.0, 0.0])
            perp = np.cross(direction, ref)
            perp /= np.linalg.norm(perp)
            offsets = [0.0]
            r = bond_radius
            if order == 2.0:
                offsets = [-0.085, 0.085]
                r = bond_radius * 0.62
            elif order >= 3.0:
                offsets = [-0.11, 0.0, 0.11]
                r = bond_radius * 0.50
            for off in offsets:
                cyl = pv.Cylinder(
                    center=mid + perp * off,
                    direction=direction,
                    radius=r,
                    height=length,
                    resolution=18,
                )
                plotter.add_mesh(cyl, color="#94A3B8", smooth_shading=True, specular=0.25)

    for atom in conf.atoms:
        idx = atom["index"]
        sym = atom["symbol"]
        radius = VDW_RADII.get(sym, 1.6) * atom_scale
        color = "#5BC8FF" if highlight_index == idx else ATOM_COLORS.get(sym, DEFAULT_ATOM_COLOR)
        sphere = pv.Sphere(
            radius=radius,
            center=conf.coords[idx],
            theta_resolution=24,
            phi_resolution=24,
        )
        plotter.add_mesh(
            sphere,
            color=color,
            smooth_shading=True,
            specular=0.45,
            specular_power=24,
        )

    plotter.reset_camera()
    plotter.render()
