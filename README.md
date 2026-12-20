<p align="center">
  <img src="assets/logo.png" alt="REACTOR Logo" width="420" />
</p>

<h3 align="center">Native AI-Assisted Chemical Engineering Research Workbench</h3>

<p align="center">
  <strong>Rust</strong> (PubChem API, SI Units, Material Balance) ·
  <strong>PyO3 + Maturin</strong> (Zero-Server Native Bridge) ·
  <strong>Python</strong> (RDKit, Scikit-Learn, SQLite) ·
  <strong>PySide6 + PyVistaQt + PyQtGraph</strong> (Native Desktop UI &amp; 3D)
</p>

<p align="center">
  <em>Local-first · Cross-platform (macOS &amp; Windows) · No Electron · No JavaScript · No Paid AI APIs</em>
</p>

> **Scientific Honesty & Safety Notice:** REACTOR is a research/portfolio desktop prototype — **not** validated industrial software, safety certification, or a replacement for qualified chemical engineering review. Every output is explicitly labeled as **Reference Data** (PubChem), **Calculated Result** (deterministic Rust math), or **ML Prediction** (Delaney ESOL model with uncalibrated uncertainty). Missing hazard evidence never means safe, and structural similarity never means chemical safety.

---

## Table of Contents

1. [What Is REACTOR? (Plain-English Overview)](#1-what-is-reactor-plain-english-overview)
2. [How the Whole System Works (Architecture)](#2-how-the-whole-system-works-architecture)
3. [The 7 Desktop Screens](#3-the-7-desktop-screens)
4. [Algorithms Explained (With Simple Worked Examples)](#4-algorithms-explained-with-simple-worked-examples)
5. [Real Measured ML Performance (Delaney ESOL)](#5-real-measured-ml-performance-delaney-esol)
6. [Dependencies & Why Each One Exists](#6-dependencies--why-each-one-exists)
7. [Core Concepts: Fundamentals → Advanced](#7-core-concepts-fundamentals--advanced)
8. [Repository Structure](#8-repository-structure)
9. [Setup & Running (macOS & Windows)](#9-setup--running-macos--windows)
10. [Packaging & Cross-Platform Release (macOS & Windows)](#10-packaging--cross-platform-release-macos--windows)
11. [Testing & Verification](#11-testing--verification)
12. [Interview Q&A Guide (Beginner → Senior)](#12-interview-qa-guide-beginner--senior)
13. [Known Limitations & Roadmap](#13-known-limitations--roadmap)

---

## 1. What Is REACTOR? (Plain-English Overview)

Imagine a chemical engineer, student, or researcher sitting at a laptop who wants to:

1. **Look up a real chemical** (like Ethanol, Aspirin, or `C6H6`) and verify its formula, molecular weight, structure (SMILES), and source.
2. **See the molecule in 3D** and inspect individual atoms and bond types.
3. **Run trustworthy engineering math** (convert units like `°C → °F` or `atm → Pa`, mix process streams, check mass conservation).
4. **Predict aqueous solubility using Machine Learning** — *and* know honestly whether the molecule is similar to what the model was trained on or outside its comfort zone.
5. **Inspect real model accuracy** instead of trusting a black box.
6. **Keep a permanent local log** of every lookup, calculation, and prediction on their own machine.

Most modern apps wrap a heavy web browser (Electron + JavaScript) around a backend server. **REACTOR does not.** It is a **true native desktop application**:

- **Rust** acts as the strict, fast, bug-resistant engine (internet requests to PubChem, rate limiting, input validation, floating-point checks, SI unit conversion, and mass balances).
- **Python** handles what Python does best (the native Qt desktop interface, 3D molecular visualization, charts, SQLite storage, and scientific machine learning).
- **PyO3 + Maturin** compile the Rust code straight into a native Python extension file (`.so` on macOS/Linux, `.pyd` on Windows) so Python calls Rust directly inside the same process — no REST server, no Docker, no cloud needed.

---

## 2. How the Whole System Works (Architecture)

```mermaid
flowchart TD
    UI["PySide6 Native Desktop UI (Qt Main Thread)<br/>7 Screens · Graphite Dark Theme · Animated Rail"]
    Workers["QThreadPool Background Workers<br/>(Keeps UI Responsive — Never Freezes)"]
    PyO3["PyO3 / Maturin Native Bridge<br/>reactor*.so / reactor*.pyd<br/>(py.detach releases Python GIL)"]

    subgraph Rust["Rust Engine (src/)"]
        PubChem["pubchem.rs<br/>Async HTTP (reqwest + rustls + tokio)<br/>Timeout · 5 req/s Rate Limiter<br/>Name · Formula · Batch CID · Autocomplete"]
        Science["science.rs<br/>SI Unit Conversion (Trait/Generics)<br/>Neumaier Compensated Sum<br/>Nonreactive Mass Balance · Validation"]
    end

    subgraph Python["Python Scientific & Data Layer (python/reactor/)"]
        ML["ai/esol.py<br/>RDKit Descriptors + Morgan FP<br/>Bemis-Murcko Scaffold Split<br/>RandomForest + Tanimoto OOD"]
        V3D["ui/viewer3d.py<br/>RDKit ETKDGv3 + MMFF94<br/>PyVistaQt / VTK 3D Viewport"]
        DB["storage/history.py<br/>SQLite Local DB (WAL mode)<br/>Run History + 50-Compound Cache"]
    end

    ExtAPI[("PubChem PUG REST API<br/>(Live Internet, Optional)")]

    UI --> Workers
    Workers --> PyO3
    Workers --> ML
    Workers --> V3D
    Workers --> DB
    PyO3 --> PubChem
    PyO3 --> Science
    PubChem --> ExtAPI
    UI --> DB
```

### Three Data Labels (Never Mixed Up)

| Label | Badge Color | Source | Example |
|---|---|---|---|
| **Reference Data** | Cyan | PubChem PUG REST / verbatim saved fixture | Ethanol `CID 702`, `C2H6O`, `46.07 g/mol` |
| **Calculated Result** | Green | Deterministic Rust math (`science.rs`) | `[1,1] + [2,1] = [3,2] kg/s`, residual `0.0` |
| **ML Prediction** | Violet | Trained ESOL Random Forest (`esol.py`) | Ethanol `logS = 0.943 log10(mol/L)` (*uncalibrated*) |

---

## 3. The 7 Desktop Screens

| # | Screen | What It Does | Engine Behind It |
|---|---|---|---|
| 1 | **Dashboard** | Shows brand logo, live KPI cards (recorded runs, real ESOL test MAE & R², Rust core status), Quick Launch buttons, and recent runs. | SQLite + `models/esol_manifest.json` |
| 2 | **Chemical Explorer** | Search PubChem **By Name**, **By Formula** (e.g. `C2H6O`), or **Autocomplete** (live prefix suggestions); **Sync 50 Common** fetches 50 verified real compounds in 1 batch request and caches them offline in SQLite; jump straight to 3D Viewer or ESOL Prediction. | Rust `pubchem.rs` + SQLite cache |
| 3 | **3D Molecular Viewer** | Enter any SMILES (or click presets: Water, Ethanol, Acetone, Aspirin, Caffeine); switch **Ball & Stick**, **Spacefill**, or **Stick**; double/triple bonds rendered; reset camera; click any row in the Atom Inspector to highlight that atom in 3D. Clearly labeled *computed geometry, not experimental crystal coordinates*. | RDKit (`ETKDGv3 + MMFF94`) + PyVistaQt / VTK (lazy-loaded on first visit to save RAM) |
| 4 | **Scientific Calculator** | **Tab 1 — Nonreactive Mass Balance:** edit inlet streams, component names, and tolerance; solve in Rust; view `CONVERGED` / `RESIDUAL_EXCEEDED` badge, residual, and PyQtGraph bar chart of mass fractions.<br/>**Tab 2 — SI Unit Converter:** convert temperature (`K/C/F`), mass flow (`kg/s, g/s, kg/h, lb/h`), and pressure (`Pa, kPa, bar, atm`). | Rust `science.rs` + PyQtGraph |
| 5 | **AI Property Predictions** | Enter a SMILES string and predict aqueous solubility (`logS` in `log10(mol/L)`). Displays **IN DOMAIN / OUT OF DOMAIN** badge, max Tanimoto similarity vs. threshold gauge plot, out-of-range descriptors, and `"uncertainty: not calibrated"` warning. | Python `ai/esol.py` + `models/esol_rf.joblib` |
| 6 | **Model Evaluation** | Shows real Mean Baseline vs. Random Forest comparison table (`MAE`, `RMSE`, `R²`), real held-out **Predicted vs. Measured `logS`** scatter plot, **Residual** plot, dataset SHA-256, cleaning counts, scaffold split counts, and honest OOD flag rate. | Real `esol_manifest.json` + live test-split inference in PyQtGraph |
| 7 | **Simulation History** | Immutable local SQLite log of every lookup, balance, unit conversion, and ML prediction with type filter and formatted JSON snapshot inspector. | SQLite (`history` table) |

---

## 4. Algorithms Explained (With Simple Worked Examples)

### 4.1 PubChem Rate Limiter (Slot Reservation)
- **Why:** PubChem allows at most **5 requests per second** (1 request every `200 ms`). Sending bursts causes HTTP `429` / `503` blocks.
- **How (`src/pubchem.rs::wait_for_slot`):** Under an `Arc<Mutex<Option<Instant>>>`, each task:
  1. Computes `scheduled = max(now, next_request_at)`.
  2. Advances `next_request_at = scheduled + min_interval`.
  3. **Releases the lock immediately.**
  4. Calls `tokio::time::sleep_until(scheduled).await`.
- **Simple example:** 3 tasks call the API simultaneously at `t = 0 ms` with `60 ms` spacing:
  - Task 1 reserves `0 ms` (runs right away).
  - Task 2 reserves `60 ms` (waits 60 ms).
  - Task 3 reserves `120 ms` (waits 120 ms).
  - Total elapsed ≥ `120 ms`, and **no mutex is ever held across `.await`**.
- **Real-world API bugs caught by testing live PubChem JSON:**
  1. PubChem returns **`ConnectivitySMILES`**, not `CanonicalSMILES` (our struct uses `#[serde(alias = "CanonicalSMILES")]` for compatibility).
  2. PubChem returns **`"MolecularWeight": "46.07"` as a JSON string**, not a number — we parse explicitly with `parse_optional_f64` and reject `NaN`/`inf`.
  3. A missing compound returns HTTP `404` with `PUGREST.NotFound` — mapped to **`Ok(None)`** (absence), *not* an error crash.

### 4.2 URL Path Percent-Encoding
- **Why:** Compound names like `"sulfuric acid"` or `"a/b?c"` would break URL paths or allow query injection if interpolated raw.
- **How:** RFC 3986 unreserved bytes (`A-Z`, `a-z`, `0-9`, `-`, `_`, `.`, `~`) pass through; all other UTF-8 bytes become `%XX`.
- **Example:** `"sulfuric acid"` → `"sulfuric%20acid"`.

### 4.3 SI Unit Conversion (Through a Shared Base Unit)
- **Why:** Converting directly between every pair of $n$ units requires $n^2$ formulas. Converting through one SI base unit (`K`, `kg/s`, `Pa`) requires only $2n$ formulas and lets us enforce physical laws in one place.
- **Formula:** `out = to.from_si(from.to_si(value))`, checking `is_finite()` before and after, and checking SI bounds (`T >= 0 K`, `m_dot >= 0 kg/s`, `P >= 0 Pa`).
- **Example:** `100 °C → °F`:
  - `to_si`: `100 + 273.15 = 373.15 K` (valid, `>= 0 K`).
  - `from_si`: `(373.15 − 273.15) × 9/5 + 32 = 212.0 °F`.
  - `-274 °C` converts to `-0.85 K < 0 K` → rejected with `ScienceError::OutOfRange`.

### 4.4 Neumaier Compensated Summation
- **Why:** Computers store `f64` numbers with ~15–17 decimal digits of precision. When adding very small numbers to very large ones, tiny values vanish!
- **Real bug our own test caught:** Classic **Kahan summation** returned **`0.0`** on `[1e16, 1.0, -1e16]` because `1e16` exceeds `2^53` and `-1e16` dominated the running compensation.
- **Neumaier fix (`src/science.rs::neumaier_sum`):**
  - Track running `sum` and `compensation`.
  - For each `value`: let `t = sum + value`.
    - If `|sum| >= |value|`: `compensation += (sum - t) + value`
    - Else: `compensation += (value - t) + sum`
    - `sum = t`
  - Return `sum + compensation`.
- **Worked trace on `[1e16, 1.0, -1e16]`:**
  1. `value = 1e16`: `sum = 1e16`, `c = 0.0`.
  2. `value = 1.0`: `|sum| >= |1.0|`, `t = 1e16`, `c += (1e16 - 1e16) + 1.0 = 1.0`, `sum = 1e16`.
  3. `value = -1e16`: `t = 0.0`, `c += (1e16 - 0.0) + (-1e16) = 1.0`, `sum = 0.0`.
  4. Result: `0.0 + 1.0 = 1.0` (exact). Also passes `[1.0, 1e100, 1.0, -1e100] == 2.0`.

### 4.5 Nonreactive Steady-State Mass Balance & Mass Fractions
- **Conservation law:** What goes in must come out:
  \[\dot{m}_{\text{out}, i} = \sum_{s=1}^{S} \dot{m}_{s, i}, \qquad F = \sum_{i=1}^{C} \dot{m}_{\text{out}, i}, \qquad R = F_{\text{in}} - F_{\text{out}}\]
- **Complexity:** $O(S \times C)$ (inlet streams × components).
- **Mass fraction:**
  \[w_i = \begin{cases} \dot{m}_{\text{out}, i} / F & \text{if } F > 0 \\ \text{None (undefined)} & \text{if } F = 0 \end{cases}\]
  Zero flow never fabricates fake `0.0` fractions or `NaN`.
- **Example (from PRD §8.2):**
  - Stream 1: `[1.0, 1.0] kg/s`, Stream 2: `[2.0, 1.0] kg/s`
  - Outlet: `[3.0, 2.0] kg/s`, Total `F = 5.0 kg/s`, Residual `R = 0.0 kg/s` → **`CONVERGED`**
  - Mass fractions: `[3/5, 2/5] = [0.6, 0.4]` (sum = `1.0`).

### 4.6 Delaney ESOL Machine Learning Pipeline (`python/reactor/ai/esol.py`)
1. **SMILES Cleaning & Deduplication:** Parses every SMILES string with RDKit, drops invalid rows or non-finite targets, converts to canonical SMILES (`Chem.MolToSmiles(..., canonical=True)`), and collapses duplicates by averaging their measured `logS`. (On real ESOL: **11 duplicate rows collapsed** so identical molecules cannot leak across train/val/test!)
2. **Feature Leakage Prevention:** Deliberately **ignores** the CSV's precomputed `ESOL predicted log solubility in mols per litre` column — only `smiles` and `measured log solubility in mols per litre` are read.
3. **8 Physicochemical Descriptors + Morgan Fingerprints (ECFP4-like):**
   - Descriptors: `MolWt`, `MolLogP`, `TPSA`, `NumHDonors`, `NumHAcceptors`, `NumRotatableBonds`, `RingCount`, `FractionCSP3`.
   - Morgan Fingerprint: iteratively hashes atom neighborhoods up to bond radius `2`, folded into a `1,024`-bit binary vector $f \in \{0, 1\}^{1024}$ via `rdFingerprintGenerator.GetMorganGenerator`.
   - Total features: `8 + 1,024 = 1,032` (`float32`, ~4.6 MB total matrix — super light for 8 GB RAM).
4. **Bemis–Murcko Scaffold Split:**
   - Strips side chains from each molecule, leaving its core ring/linker framework (the "scaffold").
   - Groups molecules sharing a scaffold together, sorts groups largest-first, and assigns whole groups to train (`70%`), validation (`15%`), and test (`15%`).
   - Enforces `assert disjoint` so **zero scaffolds overlap** between train, val, and test. Unlike a random split, this tests whether the model generalizes to *unseen chemical cores*.
5. **Random Forest Regression vs. Mean Baseline:**
   - Baseline: `DummyRegressor(strategy="mean")` (always guesses the training average).
   - Model: `RandomForestRegressor` averages $B = 200$ decorrelated regression trees trained on bootstrap samples with `max_features=0.3` and `min_samples_leaf=2` (selected on validation MAE only; test stayed untouched until final scoring):
     \[\hat{y}(x) = \frac{1}{B}\sum_{b=1}^{B} T_b(x)\]
6. **Evaluation Metrics:**
   \[\text{MAE} = \frac{1}{n}\sum |y_i - \hat{y}_i|, \qquad \text{RMSE} = \sqrt{\frac{1}{n}\sum (y_i - \hat{y}_i)^2}, \qquad R^2 = 1 - \frac{\sum (y_i - \hat{y}_i)^2}{\sum (y_i - \bar{y})^2}\]
7. **Out-of-Domain (OOD) Detection (Tanimoto Similarity):**
   - Compares a query molecule's binary fingerprint $a$ against every **training** fingerprint $b$:
     \[T(a, b) = \frac{a \cdot b}{\|a\|_1 + \|b\|_1 - a \cdot b}\]
   - Flags **`OUT OF DOMAIN`** if $\max T < 0.30$ **or** any of the 8 descriptors falls outside the training `[min, max]` range.

### 4.7 RDKit 3D Conformer Embedding (`viewer3d.py`)
- Adds explicit hydrogens (`Chem.AddHs`), generates 3D coordinates using **ETKDGv3** (Experimental-Torsion Knowledge Distance Geometry, seeded for reproducibility), optimizes geometry with **MMFF94** force field (falls back to **UFF** if parameters are missing), centers coordinates at `(0, 0, 0)`, and renders spheres (atoms) + cylinders (single/double/triple bonds) via PyVistaQt/VTK.
- Meshes are cached in memory per SMILES and the 3D widget is **lazy-loaded** on first visit to save ~150+ MB RAM on startup.

---

## 5. Real Measured ML Performance (Delaney ESOL)

- **Dataset:** `delaney-processed.csv` (DeepChem ESOL), SHA-256: `8c06a76f0c6487d29ab0f903e6a7a7139f189ab3c1178f159c8be8964602f189`
- **Cleaning:** `1,128` raw rows → `0` invalid SMILES, `0` invalid targets, **`11` duplicate canonical molecules collapsed** → **`1,117` unique molecules**
- **Scaffold split (`zero overlap`):**
  - Train: `782` molecules (`20` unique scaffolds)
  - Validation: `168` molecules (`82` unique scaffolds)
  - Held-out test: **`167` molecules (`167` unique unseen singleton scaffolds)**

| Model | Val MAE | Val RMSE | Val R² | Test MAE | Test RMSE | Test R² |
|---|---:|---:|---:|---:|---:|---:|
| Mean Baseline (`DummyRegressor`) | `1.768` | `2.158` | `-0.082` | `1.656` | `2.261` | `-0.229` |
| **Random Forest** (`200` trees, `max_features=0.3`, `min_samples_leaf=2`) | **`0.687`** | **`0.936`** | **`0.796`** | **`0.789`** | **`1.021`** | **`0.750`** |

- **Improvement on held-out test:** **`-52.4%` MAE** and **`-54.9%` RMSE** vs. mean baseline (units: `log10(mol/L)`).
- **Why baseline $R^2$ is negative:** Under scaffold shift, the test mean differs from the training mean, so predicting the training mean performs worse than knowing the test mean.
- **Honest OOD result (`threshold = 0.30`):** validation max-Tanimoto p10 = `0.187`, median = `0.330`; **`86 / 167` (`51.5%`)** unseen singleton-scaffold test molecules were flagged out-of-domain.
- **Training cost:** `4.57 s` user CPU (`0.78 s` sys) on Apple Silicon M1 (`models/esol_rf.joblib` = `1.9 MB`).
- **Uncertainty:** Explicitly marked `"not calibrated"` (point estimates only — tree spread is *not* a calibrated confidence interval).

---

## 6. Dependencies & Why Each One Exists

### Rust Crates ([Cargo.toml](Cargo.toml))

| Crate | Version | Why It Exists |
|---|---|---|
| `pyo3` | `0.29.x` | Safe Rust ↔ CPython FFI bindings (`#[pymodule]`, `#[pyfunction]`, `py.detach`) |
| `reqwest` | `0.13.x` | Async HTTP client with **`rustls`** TLS by default (no OpenSSL needed on macOS or Windows!) |
| `tokio` | `1.x` | Async runtime (`rt`, `sync`, `time` in prod; `macros`, `net`, `io-util` in tests) |
| `serde` / `serde_json` | `1.x` | Type-safe JSON deserialization/serialization for PubChem API responses |

*Deliberately skipped Rust deps (kept lean):* `thiserror`, `urlencoding`, `governor`, `wiremock`, `uom`, `nalgebra`, `petgraph`, `rayon` — small, clear hand-written code covers every need with fast compile times.

### Python Packages ([pyproject.toml](pyproject.toml))

| Package | Measured Version | Why It Exists |
|---|---|---|
| `PySide6-Essentials` | `6.12.1` | Native Qt 6 desktop UI (without ~400 MB of unused WebEngine bloat) |
| `pyqtgraph` | `0.14.0` | Fast interactive scientific plots (mass fractions, scatter, residuals, OOD gauge) |
| `pyvista` / `pyvistaqt` / `vtk` | `0.49.3` / `0.14.2` / `9.7.2` | Hardware-accelerated 3D molecular viewport embedded natively inside Qt |
| `QtPy` | `2.4.3` | Abstraction layer connecting `pyvistaqt` to `PySide6` (`QT_API=pyside6`) |
| `rdkit` | `2026.09.3` | SMILES parsing, canonicalization, descriptors, Morgan FP, Bemis–Murcko scaffolds, 3D conformers |
| `numpy` | `2.5.5` | Contiguous numerical arrays and vectorized Tanimoto similarity |
| `scikit-learn` (incl. `scipy`, `joblib`) | `1.10.0` | `DummyRegressor`, `RandomForestRegressor`, metrics, model persistence |
| `maturin` *(build)* | `1.16.0` | Compiles Rust + Python mixed project into installable macOS/Windows/Linux wheels |
| `pytest` *(dev)* | `9.2.0` | Automated Python + Rust FFI + ML integration test suite |
| `sqlite3` / `csv` / `json` *(stdlib)* | built-in | Zero-dependency local persistence and CSV loading |

*Deliberately skipped Python deps:* `Electron`, `React`, `Tailwind`, `pandas`, `PyTorch`, `ReportLab`.

---

## 7. Core Concepts: Fundamentals → Advanced

### Rust Fundamentals Used
- **Ownership & Borrowing:** `mix_streams(names: &[&str], inlets: &[Stream], ...)` and `search_by_name(&self, name: &str)` borrow caller data without copying; returned `Compound` / `MassBalanceResult` own their heap data (`String`, `Vec`) so they safely outlive the call.
- **Structs & Enums:** `Compound`, `Stream`, `PubChemClient` model state; enums (`PubChemError`, `ScienceError`, `TemperatureUnit`, `BalanceStatus`) make invalid states unrepresentable.
- **Traits & Generics:** `UnitConvert: Copy` powers one generic `convert<U: UnitConvert>(...)` across temperature, mass flow, and pressure. `Display`, `Error`, and `From` power idiomatic `?` error propagation.
- **Slices, Iterators & Closures:** Zero-cost `.iter()`, `.zip()`, `.enumerate()`, `.flat_map()`, `.map()`, `.try_for_each()`, `.collect()`, and closure predicates (`|t| t >= 0.0`).
- **Error Handling (`Result` vs `Option`):** `Result<Option<Compound>, PubChemError>` separates *failure* (`Err`: timeout, bad JSON, HTTP 429, `NaN`) from *absence* (`Ok(None)`: HTTP 404 compound not found, zero-flow mass fractions).
- **Numerical Rigor:** `f64` IEEE-754 quantities with explicit `.is_finite()` checks (rejecting `NaN`, `+inf`, `-inf`) and Neumaier compensated summation.
- **Async/Await (Tokio):** Cooperative concurrency without spawning OS threads per HTTP call. `Arc<Mutex<Option<Instant>>>` shares rate-limit state safely across clones while dropping the lock before `sleep_until(...).await`.

### Cross-Language Engineering (PyO3 + FFI)
- **Foreign Function Interface (FFI):** C ABI boundary allowing Python to call compiled machine code in-process — no HTTP server or subprocess.
- **CPython GIL & `py.detach` (PyO3 0.29):** CPython's Global Interpreter Lock allows only one thread to execute Python bytecode at a time. We extract owned Rust types while holding the GIL, then call **`py.detach(move || ...)`** during Rust calculations and network I/O so other Python threads stay responsive.
- **Memory Ownership Across FFI:** Rust never borrows Python-managed buffers after releasing the GIL. Rust owns its `Vec`/`String` values, frees them deterministically when the closure finishes, and builds fresh Python dicts/lists only after re-acquiring the GIL.
- **Error Propagation:** Rust never unwinds panics across C frames (undefined behavior). Errors map explicitly to Python exceptions:
  - Validation / JSON / `NaN` → `ValueError`
  - Timeout → `TimeoutError`
  - HTTP / rate limit / runtime → `RuntimeError`
- **Benefits vs. Overhead:** FFI calls pay conversion overhead (Python `list`/`dict` → Rust `Vec`/`String` and back). For a 2-component mix, Python-to-Rust copy takes longer than the arithmetic itself; the payoff comes from large batches, compiled loops, global rate limiting, and GIL-free I/O.

### Desktop & Persistence Engineering
- **Single-threaded Qt GUI rule:** Only the main thread touches widgets. All HTTP requests, RDKit 3D embedding, mass-balance solves, and ML inference run on `QThreadPool` workers (`workers.py`) and emit queued Qt signals back to the UI.
- **Cross-platform writable SQLite DB (`storage/history.py`):** In a source/editable checkout, stores at `data/reactor_history.sqlite3`. When installed or frozen on macOS/Windows, automatically uses `~/Library/Application Support/REACTOR/` (macOS) or `%LOCALAPPDATA%\REACTOR\` (Windows) with WAL mode enabled.
- **Memory strategy (M1 8 GB RAM):** `PySide6-Essentials`, lazy-initialized PyVistaQt canvas, cached 3D conformers, compact `float32` ML matrices (`1.9 MB` model), and bounded PubChem batch sizes (`<= 100` CIDs).

---

## 8. Repository Structure

```text
reactor/
├── Cargo.toml                  # Rust crate config (pyo3, reqwest+rustls, tokio, serde)
├── pyproject.toml              # Python metadata, runtime deps, gui-script, maturin config
├── .github/workflows/CI.yml    # Automated macOS (arm64/x86_64), Windows (x64/x86/arm64), Linux wheel builds
├── assets/
│   ├── logo.png                # Main transparent REACTOR logo (1328×365)
│   └── icon.png                # Square transparent app/Dock icon (512×512)
├── src/
│   ├── lib.rs                  # Thin PyO3 bridge exposing Rust modules to Python
│   ├── pubchem.rs              # Async PubChem client (name, formula, batch CID, autocomplete, rate limit)
│   └── science.rs              # SI units, Neumaier sum, mass balance, mass fractions, validation
├── python/
│   ├── reactor/
│   │   ├── __main__.py         # `python -m reactor` entry point
│   │   ├── app.py              # QApplication bootstrap, icon, theme
│   │   ├── workers.py          # QThreadPool background worker + keepalive signals
│   │   ├── storage/history.py  # SQLite run history + compound cache (OS-aware path)
│   │   ├── ai/esol.py          # Full Delaney ESOL cleaning, featurization, RF, OOD, CLI trainer
│   │   └── ui/
│   │       ├── theme.py        # Scientific Graphite palette, font resolution, QSS stylesheet
│   │       ├── viewer3d.py     # RDKit 3D conformers + PyVistaQt / VTK renderer
│   │       ├── pages_core.py   # Dashboard, Chemical Explorer, 3D Molecular Viewer
│   │       ├── pages_science.py# Scientific Calculator, AI Predictions, Model Eval, History
│   │       └── main_window.py  # Collapsible animated rail, stacked pages, fade transitions
│   └── tests/
│       ├── test_all.py         # Smoke test
│       ├── test_integration.py # PyO3 FFI, validation, real fixtures, SQLite cache, threading
│       └── test_esol.py        # Cleaning, dedup, scaffold split disjointness, RF vs baseline, OOD
├── data/esol/                  # Real Delaney ESOL CSV (delaney-processed.csv)
├── models/                     # Trained esol_rf.joblib (1.9 MB) + esol_manifest.json
└── tests/fixtures/             # Verbatim PubChem JSON fixtures (ethanol + 404 fault)
```

---

## 9. Setup & Running (macOS & Windows)

### Prerequisites (Both OSes)
- **Rust stable** (`rustup`): https://rustup.rs/
- **Python 3.11 – 3.13** (tested on **3.13.17 arm64**)
- **macOS:** Xcode Command Line Tools (`xcode-select --install`)
- **Windows:** Visual Studio Build Tools with **"Desktop development with C++"** workload

### macOS (Apple Silicon / Intel)
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install maturin pytest
maturin develop
python -m pip install -e ".[tests]"
python -m reactor.ai.esol   # optional: retrains ESOL model from data/esol/delaney-processed.csv
python -m reactor           # launches the native desktop app
```
*(Offline build note on Apple Silicon: `maturin develop --offline --target aarch64-apple-darwin` avoids `cargo metadata` trying to fetch unused cross-platform crates.)*

### Windows (PowerShell, x64 / arm64)
```powershell
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install maturin pytest
maturin develop
python -m pip install -e ".[tests]"
python -m reactor.ai.esol   # optional: retrains ESOL model
python -m reactor           # launches the native desktop app
```
Because `reqwest` uses **`rustls`** (pure Rust/AWS-LC TLS instead of system OpenSSL), no OpenSSL SDK install is required on Windows.

---

## 10. Packaging & Cross-Platform Release (macOS & Windows)

### Native desktop release

[CI](.github/workflows/CI.yml) builds the macOS Apple silicon DMG and Windows x64 portable ZIP. The standalone packages include the Rust Rune launcher and the existing Qt/VTK scientific instrument workspace.

To launch from the source checkout using the existing virtual environment:

```bash
source .venv/bin/activate
python -m reactor
```

The first launch builds the pinned Rune dependency. Subsequent launches use incremental Cargo builds. Selecting an instrument opens the scientific workspace, including the interactive molecular 3D viewer and the animated fuel laboratory. For direct access to the fuel laboratory during development, use `python -m reactor --workspace 4`.

Create a stable semantic version tag (for example, `v0.1.1`) on the desired commit to publish the next release. CI copies the tag into the Rust and Rune package versions before building. The installer filenames, macOS/Windows metadata and installed version display use that version automatically. The application checks the public GitHub Releases API on startup and every 30 minutes while open. A newer stable version appears in the launcher or the instrument workspace's update button; clicking it opens the official release downloads.

Build a local standalone package with the project virtual environment active and PyInstaller installed:

```bash
python scripts/build_release.py
```

The Fuel Testing Lab contains an illustrative pouring and mixing view, ideal calculated properties from the Rust reference model, and a separate laboratory measurement record. Enter actual readings, the sample identifier, and instrument conditions in **Lab measurements** to save them to History. The [ASTM method reference](https://www.astm.org/v3/assets/blt5eb0a2cb04534832/blt3988a2bb693630da/68641313cc0ae5e83b4c72b3/ISO-IEC_17043_ASTM_July_2025.pdf) identifies test families. Reported and calculated results have distinct provenance in the application.

---

## 11. Testing & Verification

Latest verified test results on Apple Silicon M1 (`Python 3.13.17`, `rustc 1.100.1`):

```bash
cargo test --offline
# → 19 passed; 0 failed (0.26 s)
# Covers: PubChem real ethanol & 404 fixtures, batch CIDs, autocomplete,
#         missing optional fields, invalid/NaN MW, URL encoding, 404, 429,
#         timeout, concurrent rate-limit spacing, SI units, PRD mixer,
#         order invariance, zero-flow composition, Neumaier summation, validation.

.venv/bin/maturin develop --offline --target aarch64-apple-darwin
# → Built reactor-0.1.0-cp313-cp313-macosx_11_0_arm64.whl cleanly (0 warnings)

.venv/bin/pytest -v
# → 19 passed; 0 failed (3.86 s)
# Covers: PyO3 unit conversion, mass fractions, mix_streams, real fixtures,
#         input validation, thread safety, SQLite compound cache, ESOL cleaning,
#         deduplication, scaffold zero-overlap, RF vs baseline, and OOD flagging.
```

---

## 12. Interview Q&A Guide (Beginner → Senior)

1. **Why combine Rust and Python instead of using just one?**
   Python dominates scientific ML (`scikit-learn`, `RDKit`), 3D rendering (`PyVista`/`VTK`), and native GUI speed (`PySide6`). Rust guarantees memory safety, strict typed validation, predictable numerical performance, and safe async networking without garbage-collection pauses or Node/Electron bloat.
2. **How do Python and Rust talk without a REST server?**
   Maturin compiles Rust as a C-ABI shared library (`cdylib`) implementing CPython's module init symbol. PyO3 generates safe wrappers so Python executes `import reactor` and calls Rust functions directly in-process.
3. **What is the Python GIL, and how did you handle it?**
   The GIL ensures only one thread runs Python bytecode at a time. In `src/lib.rs`, we convert Python arguments into **owned Rust types** first, then call **`py.detach(move || ...)`** (PyO3 0.29) to release the GIL during mass-balance math and PubChem HTTP I/O so other Python threads stay responsive.
4. **Why is calling Rust from Python sometimes *slower* than pure Python?**
   Every FFI call crosses the boundary and copies Python `list`/`dict` objects into Rust `Vec`/`String` and back. For tiny inputs (e.g., 2 components), that copy dwarfs the arithmetic. Rust pays off on large arrays, heavy loops, or GIL-free I/O.
5. **Why return `Result<Option<Compound>, PubChemError>` instead of `Result<Compound, PubChemError>`?**
   *Absence* (HTTP 404 — valid query, molecule not in database) is not the same as *failure* (timeout, bad JSON, HTTP 429, `NaN`). `Ok(None)` models "not found" cleanly while `Err(...)` models real errors.
6. **Why did you replace classic Kahan summation with Neumaier summation?**
   Our unit test `[1e16, 1.0, -1e16]` exposed Kahan returning `0.0` because `|value| > |sum|` at the `-1e16` step wiped the running compensation. Neumaier adds a branch for whichever operand is larger in magnitude and returns the exact `1.0`.
7. **How does your async PubChem rate limiter stay safe across concurrent tasks?**
   Each caller locks `Arc<Mutex<Option<Instant>>>` *only* to reserve its scheduled slot (`max(now, next)`) and advance `next += 200ms`, then drops the lock *before* calling `sleep_until(scheduled).await`. No mutex is ever held across an `.await`.
8. **What real-world PubChem API surprises did you catch?**
   (a) `ConnectivitySMILES` replaced `CanonicalSMILES`, (b) `"MolecularWeight"` arrives as a JSON **string** (`"46.07"`), not a number, and (c) `404` bodies return a `Fault` object (`PUGREST.NotFound`). Testing against verbatim live captures caught all three immediately.
9. **Why can't you just download "all chemicals" from PubChem over HTTP?**
   PubChem holds 119M+ compounds (tens of GBs) and enforces 5 req/s (~275 days straight). Instead we support live on-demand lookup by name/formula/autocomplete plus a 1-request batch sync of 50 verified common compounds cached locally in SQLite.
10. **What data leakage risks exist in Delaney ESOL, and how did you prevent them?**
    (a) The CSV includes an `ESOL predicted log solubility` column — we ignored it completely. (b) ESOL has **11 duplicate canonical molecules** — we canonicalized and collapsed duplicates *before* splitting. (c) Random splits leak structural analogs — we used a zero-overlap **Bemis–Murcko scaffold split**. (d) Hyperparameters, baseline, and OOD stats were fit strictly without touching the test set.
11. **Why is Random Forest's `test MAE = 0.789` higher than `val MAE = 0.687`?**
    Under our largest-first Bemis–Murcko scaffold split, every single one of the 167 test molecules has a **unique singleton scaffold unseen during training**. That is a harder, more honest generalization test than random splitting.
12. **What does Tanimoto similarity measure — and what does it *not* measure?**
    It measures structural fingerprint overlap $T(a,b) = |a \cap b| / |a \cup b|$ between a query molecule and training molecules to flag extrapolation (`OUT OF DOMAIN`). It does **not** measure chemical safety, toxicity, or reactivity.
13. **Why did you mark ML uncertainty `"not calibrated"`?**
    Tree-to-tree variance in a Random Forest is *not* a calibrated confidence interval (e.g., 95% coverage). Claiming calibrated uncertainty without conformal prediction or calibration testing would mislead researchers.
14. **Why do you use `QThreadPool` workers instead of running tasks on button click?**
   Qt runs all painting and input events on one main thread. Blocking it with HTTP calls, RDKit 3D embedding, or ML inference freezes the entire window. Background workers emit queued signals safely back to the GUI thread.
15. **How did you optimize for a MacBook M1 with 8 GB RAM?**
    Native `arm64` wheels (`PySide6-Essentials`, no WebEngine), lazy-loading PyVistaQt only when the 3D screen is opened, caching 3D conformers by SMILES, compact `float32` ML matrices (`1.9 MB` artifact), and bounded PubChem batches.
16. **How do Rust errors become Python exceptions safely?**
    Unwinding a Rust panic across a C ABI frame is undefined behavior. Every `#[pyfunction]` returns `PyResult<T>`; domain errors map explicitly to `ValueError`, `TimeoutError`, or `RuntimeError` so PyO3 raises clean Python exceptions.
17. **What happens if a user opens the packaged app on Windows or macOS where the install directory is read-only?**
    `storage/history.py` detects whether it's running from a source checkout (`pyproject.toml` present and not frozen); otherwise it writes SQLite to `%LOCALAPPDATA%\REACTOR\` (Windows) or `~/Library/Application Support/REACTOR/` (macOS).
18. **What is the difference between `search_compound`'s current `OnceLock` runtime and a production multi-worker HTTP client?**
    `OnceLock` initializes one shared `PubChemClient` (preserving connection pooling and the 5 req/s rate limiter) on a `current_thread` Tokio runtime. That works cleanly for serial UI requests; for heavily parallel Python threads calling `search_compound` simultaneously, upgrading to `rt-multi-thread` or a dedicated background actor thread would prevent blocking contention.

---

## 13. Known Limitations & Roadmap

- **Not yet tested on real Windows hardware** (CI workflow and cross-platform code are ready; run GitHub Actions or test locally on Windows to verify PyVistaQt/VTK OpenGL drivers).
- **Standalone PyInstaller bundle** (`.app` / `.exe`) requires converting `assets/icon.png` → `.icns`/`.ico` and switching `REPO_ROOT` asset/model lookups to `importlib.resources` / `sys._MEIPASS`.
- **Fonts:** Theme prefers **Geist** and **JetBrains Mono** if installed locally; falls back cleanly to system UI/monospace fonts (`Helvetica Neue` / `Menlo` on macOS).
- **Scientific scope:** Currently covers nonreactive steady-state mass balance, SI unit conversions, RDKit 3D conformers (computed, not experimental), PubChem reference lookup, and ESOL aqueous solubility. Energy balances, thermodynamics, flowsheet DAG execution, and calibrated uncertainty are future milestones.
