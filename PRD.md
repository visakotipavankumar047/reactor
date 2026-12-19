# REACTOR
## Product Requirements Document & Technical Implementation Blueprint

**Version:** 1.0 | **Date:** December 19, 2026  
**Product:** Native AI-assisted chemical engineering workbench  
**Developer:** Pavan Kumar  
**Target:** macOS Apple Silicon first; Windows and Linux after validation  
**Stack:** Rust + Python, PySide6, PyVista/VTK  
**Status:** Proposed research/portfolio prototype; not validated industrial software.

---

## 1. Executive summary

REACTOR is a local-first workbench where chemical engineers and researchers can investigate compounds, evaluate supported mixtures, simulate nonreactive industrial processes, predict selected molecular properties with scientific ML, and visualize results in 3D. Rust provides the deterministic, high-performance calculation engine. Python handles scientific ML, molecular visualization and native desktop UI.

The goal is to reduce repetitive calculations and improve the transparency of engineering decisions before real experiments. The application is not a universal chemical reaction predictor, safety certification tool, or replacement for qualified engineering review. Calculation outputs must identify applicability and uncertainty; unsupported cases must not be presented as operational chemical instructions.

### Product objectives
- Centralize compound information, simulations, models, evidence and reports.
- Make scientific calculations reproducible and auditable.
- Build meaningful AI functionality, not a thin chatbot wrapper.
- Demonstrate Rust ownership, numerical computing, graph algorithms, concurrency and Python interoperability.
- Run core features locally without paid AI services, a laboratory or web frontend.
- Present a premium, responsive scientific desktop experience.

### Target users
| Persona | Job |
|---|---|
| Chemical/process engineer | Investigate material and energy balances; compare supported process designs. |
| Formulation researcher | Explore supported mixture properties and underlying evidence. |
| Research engineer | Evaluate molecular property predictions and model limitations. |
| Student | Visualize molecules and reproduce textbook/reference calculations. |
| Reviewer | Inspect sources, assumptions, numerical status and uncertainty. |

## 2. Release scope

| Capability | v0.1 vertical slice | v0.2 portfolio release | Later research |
|---|---|---|---|
| Compounds | Curated low-risk sample records | Cached public records and source provenance | Expanded licensed datasets |
| Molecular viewer | Orbit one molecule | Atom selection, representation modes, conformer comparison | Computed scientific surface views |
| Mixtures | Nonreactive mass balance | Selected documented property models | Specialized models after validation |
| Thermodynamics | Sensible heat example | Supported property correlations | Phase equilibrium after benchmark validation |
| Process design | Simple mixer | Mixer, splitter, heater/cooler, supported separation | Recycles, additional units |
| AI | Descriptor pipeline | One regression model, evaluation, applicability | GNN and additional supported targets |
| Safety evidence | Unknown/unsupported statuses | Documented source-backed screening | Expert-reviewed coverage |
| Reports | JSON | PDF, CSV, JSON, run history | Audit bundles |
| 3D | Molecular geometry | Computed-result visualizations | Validated dynamics or CFD data |

Out of scope: general reaction recipes, hazardous operating-parameter optimization, autonomous chemical experimentation or equipment control, unvalidated reaction kinetics, industrial certification, and training large foundation models. Additional chemistry features require appropriate data, independent validation and professional review.

## 3. Functional requirements

| ID | Requirement | Acceptance criteria |
|---|---|---|
| FR-01 | Project management | Save/open/duplicate projects; preserve inputs and metadata. |
| FR-02 | Compound search | Resolve name/identifier; display source and ambiguity; handle offline miss. |
| FR-03 | Property explorer | Values include unit, conditions, source and quality; missing not treated as zero. |
| FR-04 | Molecular viewer | Orbit, zoom, atom picking, reset; identify geometry source. |
| FR-05 | Stream editor | Reject nonfinite or invalid quantities and unsupported substances. |
| FR-06 | Mixture solver | Reproduce analytical/reference balance cases within declared tolerance. |
| FR-07 | Thermodynamics | Report model, validity range, assumptions, source, residuals and status. |
| FR-08 | Process designer | Create/delete nodes, connect typed ports, validate required connections. |
| FR-09 | Flowsheet execution | Dependency-aware solver; v0.2 rejects cycles explicitly. |
| FR-10 | Background jobs | Queued/running/succeeded/failed/cancelled/unsupported status; responsive UI. |
| FR-11 | Property prediction | Model version, prediction, units, benchmark metrics, applicability and uncertainty. |
| FR-12 | Safety evidence | Source-backed warnings; missing evidence never shown as safe. |
| FR-13 | Compare results | Compare compatible units/conditions; distinguish measured versus predicted. |
| FR-14 | History | Immutable run snapshot, input hash, data/model versions, timestamp. |
| FR-15 | Export | PDF report, CSV results and JSON; warnings and limitations always included. |
| FR-16 | Accessibility | Keyboard use, readable contrast, status labels beyond color, reduced motion. |

### User journeys
1. **Explore:** select compound → confirm identity → inspect measured properties → visualize computed or sourced 3D geometry → save snapshot.
2. **Simulate:** select supported nonreactive system → configure streams → validate model/units → run → review output, conservation and warnings → export.
3. **Predict:** select supported molecule → generate descriptors → predict property → inspect model card and applicability → compare against reference data.
4. **Review:** open previous run → inspect inputs, evidence and limitations → add reviewer note. No automatic operational approval.

## 4. Premium native UI design

**Theme:** Scientific Graphite. Background #090B10; panel #12151C; elevated #1B2029; text #E8EDF5; primary #5BC8FF; secondary #A78BFA; warning #FBBF24; danger #F87171. Geist typography, JetBrains Mono for numerical data, Lucide-style icons. Original visual identity; do not copy existing proprietary UI.

### Screen inventory
| Screen | Layout and interactions |
|---|---|
| Dashboard | Recent projects, saved experiments, sample projects, quick start. |
| Chemical Explorer | Search, compound results, physical properties, source and quality inspector. |
| Molecular Workspace | Full 3D canvas, atom/bond selection, reset camera, geometry inspector. |
| Mixture Laboratory | Stream editor, composition plot, results and evidence panel. |
| Process Designer | Equipment palette, node canvas, typed ports, stream inspector, run control. |
| Thermodynamics | Interactive plots, units, model picker, limitations and comparison. |
| AI Workspace | Property predictions, model evaluation, residual plot, applicability. |
| Evidence | Source records, missing evidence, incompatibility warnings, reviewer notes. |
| Run history | Filter runs, inspect immutable inputs, compare, export. |
| Settings | Units, theme, reduced motion, cache, model management. |

Use QMainWindow, navigation rail, QStackedWidget, QDockWidget inspectors, QAbstractTableModel, QGraphicsScene/QGraphicsView and native accessibility. QPropertyAnimation for short panel transitions; avoid decorative motion that distracts from scientific interpretation.

### 3D implementation
PyVistaQt QtInteractor embeds VTK in the Qt workspace. Use RDKit-generated conformer geometry or sourced structures; spheres for atoms and cylinders for bonds. Enable orbit/zoom/picking/reset, labels and multiple representation modes. Label estimated geometry as such. Cache meshes; update only when the scene or camera changes. Animate computed time series only when real simulation output exists; clearly label illustrative visualizations. No unsupported visual claims of molecular dynamics or CFD.

No React, Tailwind CSS, JavaScript, Electron or required web service.

## 5. Architecture

~~~text
PySide6 native desktop (Python UI thread)
  ├── views, controllers and presentation models
  ├── queued signals / background worker jobs
  ├── PyVistaQt / VTK renderer and PyQtGraph
  ├── Python AI: RDKit -> features -> evaluated ML model
  ├── SQLite repository + reference data cache
  └── PyO3 extension: reactor._native
        ├── Rust typed domain / units / validation
        ├── numerical methods and supported property models
        ├── process operations
        ├── graph scheduler and batch execution
        └── applicability and safety evidence policy
~~~

- Python owns Qt, rendering, data ingestion, persistence, training and inference.
- Rust owns deterministic domain calculations, numerical error handling, process graph and parallel scenario processing.
- Maturin builds the extension; no REST server needed for local cross-language calls.
- Keep Rust core independent of Python. Use simple JSON contracts initially, batched numeric arrays later when profiling justifies them.
- Detach from Python's GIL for long pure-Rust computations using the API supported by the pinned PyO3 version. Do not access Python or UI objects while detached.
- Only the main Qt thread updates widgets. Workers emit queued progress/result/error signals. Expensive optional training runs separately.
- SQLite transactions persist snapshots; one repository owns writes.
- Return explicit error statuses; no silent numerical fallback or fabricated values.

## 6. Technical stack

| Responsibility | Technology |
|---|---|
| Rust engine | Rust stable, Cargo workspace |
| Domain | serde, thiserror, explicit quantities or uom |
| Math | nalgebra or ndarray; choose one for first solver |
| Graph | petgraph |
| Parallelism | rayon |
| Binding | PyO3, Maturin |
| Python | Python 3.12 starting target; verify native dependency wheels |
| GUI | PySide6 (Qt Widgets) |
| 3D | PyVista, PyVistaQt, VTK |
| Charts | PyQtGraph |
| Chemistry | RDKit |
| First ML | scikit-learn, NumPy, SciPy |
| Optional later ML | PyTorch, PyTorch Geometric, ONNX Runtime |
| Storage | sqlite3 |
| PDF | Qt printing or ReportLab |
| Tests | cargo test, pytest, pytest-qt, Criterion |

Lock versions following a successful Apple Silicon installation, not before compatibility checks. Keep PyTorch and model training optional to reduce memory and distribution size.

## 7. Project structure

Begin with the two Rust crates and minimal Python package; add modules when their capability is ready.

~~~text
reactor/
├── Cargo.toml                   # workspace
├── Cargo.lock
├── pyproject.toml               # Python metadata + maturin
├── README.md
├── .gitignore
├── .github/workflows/ci.yml
├── crates/
│   ├── reactor-core/            # FIRST: pure Rust
│   │   ├── Cargo.toml
│   │   └── src/
│   │       ├── lib.rs
│   │       ├── units.rs
│   │       ├── compound.rs
│   │       ├── stream.rs
│   │       ├── balance.rs
│   │       ├── validation.rs
│   │       └── error.rs
│   ├── reactor-py/              # FIRST: PyO3 adapter
│   │   ├── Cargo.toml
│   │   └── src/lib.rs
│   ├── reactor-thermo/
│   │   └── src/{lib,properties,models,validity}.rs
│   ├── reactor-numerical/
│   │   └── src/{lib,root,linear,residual}.rs
│   ├── reactor-process/
│   │   └── src/{lib,graph,mixer,splitter,heat,solver}.rs
│   └── reactor-policy/
│       └── src/{lib,applicability,evidence}.rs
├── python/reactor/              # FIRST: native app package
│   ├── __init__.py
│   ├── __main__.py
│   ├── app.py
│   ├── contracts.py
│   ├── services/
│   │   ├── engine.py
│   │   ├── jobs.py
│   │   ├── projects.py
│   │   └── reports.py
│   ├── ui/
│   │   ├── main_window.py
│   │   ├── theme.py
│   │   ├── components/
│   │   └── pages/
│   │       ├── dashboard.py
│   │       ├── compounds.py
│   │       ├── molecule.py
│   │       ├── mixture.py
│   │       ├── process.py
│   │       ├── predictions.py
│   │       └── reports.py
│   ├── visualization/
│   │   ├── molecule_renderer.py
│   │   ├── process_canvas.py
│   │   └── plots.py
│   ├── scientific/
│   │   ├── identity.py
│   │   ├── conformers.py
│   │   └── properties.py
│   ├── ai/
│   │   ├── features.py
│   │   ├── train.py
│   │   ├── evaluate.py
│   │   ├── predict.py
│   │   └── applicability.py
│   └── storage/
│       ├── database.py
│       ├── migrations/
│       └── repositories.py
├── data/fixtures/
├── models/                      # manifests; weights optional
├── tests/{python,integration,golden}/
├── benchmarks/
├── assets/{icons,fonts}/
├── docs/{architecture,science,testing,model_cards}/
└── scripts/{bootstrap,package}/
~~~

Crates are independent, not separate services. Ignore target/, .venv/, caches, large datasets, generated weights and private experiments in Git. Publish small reproducible fixtures and documented model/data manifests.

## 8. Rust scientific algorithms

### 8.1 Domain contracts
Use SI quantities internally and convert at boundaries. Stream: component IDs, component mass flow rates (kg/s), temperature (K), pressure (Pa), phase/model scope, provenance. Store mass vs mole basis explicitly. Reject NaN, infinity, negative flows, unsupported components and invalid fraction totals. All property models declare supported conditions, sources, assumptions, phases and validity ranges; no default extrapolation.

### 8.2 Nonreactive mass balance — first algorithm
For each component i, sum its inlet mass flows to calculate the outlet component flow. Total outlet flow F is the sum of components. Mass fraction w_i = component flow / F when F > 0. Zero flow has undefined composition, not fabricated fractions. Residual R = total inlet flow minus total outlet flow. Return unit, residual, tolerance, status and values. Time complexity O(inlet streams × components); use stable component indexing and compensated summation if needed. Verify against analytical examples.

Example abstract fixture: inlet vectors [1, 1] and [2, 1] kg/s produce [3, 2], total 5 kg/s, fractions [0.6, 0.4]. This is an arithmetic test, not a physical chemical recipe.

### 8.3 Energy balance
For a supported steady single-phase case with negligible kinetic/potential terms and no shaft work, heat duty is outlet enthalpy flow minus inlet enthalpy flow. Constant Cp approximation uses sensible enthalpy change = Cp × delta temperature. Require sourced Cp, documented model scope, compatible reference states and validity range. This is a calculation model, not equipment approval.

### 8.4 Numerical solver
Start with bounded bisection for bracketed scalar residuals: maintain sign-changing bracket, evaluate midpoint, update bracket, stop on justified convergence criteria or iteration cap. Compare with SciPy and known analytical roots. Later add Newton–Raphson with derivative checks and bounded fallback, linear solver adapters using tested libraries. Emit nonconverged status and diagnostic, never display a plausible-looking invalid answer.

### 8.5 Process graph
Create typed unit-operation nodes and stream edges. Check connectivity, port type and arity. Topological sort (Kahn algorithm) processes zero-indegree nodes, decrementing downstream dependencies; O(V+E). If unprocessed nodes remain, report unsupported cycle. Failed node blocks dependent execution. Memoize pure runs with canonical input + model version hash. Use Rayon to run independent scenario batches, preserving solver dependencies and reproducible result ordering.

### 8.6 Advanced research backlog
Documented ideal/non-ideal thermodynamic property models, flash methods, equilibrium calculations, ODE integration and process recycle convergence can be added after approved scope, independent model validation and expert review. Do not implement universal reaction or hazardous recipe generation. Numerical and scientific validity must be established before adding a model to the UI.

## 9. Python scientific AI system

### First ML target
Train one narrowly defined molecular property regression model on an established benchmark (e.g. aqueous solubility as research data, not a formulation recommendation). Restrict the demonstration to supported benign compounds. Unknown or incompatible requests yield unsupported.

1. Download documented data; record license, units, dataset hash and version.
2. Parse molecular identifiers with RDKit; standardize consistently, preserve ambiguous records and deduplicate structural identities.
3. Generate Morgan fingerprints and descriptors such as molecular weight and TPSA. Version feature settings and dimensionality.
4. Split by molecular groups/scaffolds into train, validation and held-out test. Check leakage; fit any transformations using training data only.
5. Train simple mean baseline, then RandomForestRegressor; tune against validation data only.
6. Evaluate MAE, RMSE, R² on held-out data; inspect errors by chemical group and data availability.
7. Define applicability using descriptor support/nearest fingerprint similarity, choose threshold using validation, and abstain on out-of-domain inputs. Similarity is not chemical safety evidence.
8. Use separately calibrated uncertainty intervals if sufficient data exists; otherwise report uncertainty not calibrated. Do not mislabel ensemble spread as calibrated confidence.
9. Export trusted model artifact plus manifest and feature contract; never load arbitrary uploaded pickle artifacts.
10. Integrate inference in the background; compare measured and predicted values only when units and conditions match.

**AI acceptance:** outperform a defined mean baseline on held-out MAE; report actual results and failures. Professional accuracy thresholds require domain-specific agreement; do not claim invented predictive accuracy.

### Optional next model
Graph neural network with atoms as nodes and bonds as edges; message passing, graph pooling, regression head. Compare against baseline and Random Forest on identical split. Train on small samples/CPU first; keep PyTorch optional. No LLM needed. Optional explanation layer must only summarize verified results, not produce unverified chemical instructions.

## 10. Data and storage contracts

| Table | Fields |
|---|---|
| projects | id, name, schema_version, timestamps |
| compounds | id, external_id, name, structure_id, source_id |
| property_values | compound_id, type, value, units, conditions, source_id, quality |
| sources | id, publisher, URL, version, retrieved_at, license, checksum |
| graphs | project_id, version, nodes_json, edges_json |
| runs | id, inputs_json, input_hash, model_version, status, timestamp |
| results | run_id, values, residual, tolerance, warnings, source_ids |
| evidence | id, compound_id, status, source_id, applicability |
| model_registry | target, dataset_hash, feature_version, model_hash, metrics |
| reviews | run_id, reviewer_note, timestamp |

Use SQLite foreign keys, versioned migrations, transactional save, bounded data cache and run snapshots. Preserve source conditions and attribution. Never equate a cached value with an approved parameter.

### Rust-Python interface
Initially expose native.mix_streams(input_json) -> result_json, then solve_flowsheet and run_batch. Contract versioned independently from UI. Result fields: schema_version, run_id, status, values, units, assumptions, model_id, residuals, tolerances, iterations, sources, warnings, elapsed_ms.

Statuses: success, invalid_input, unsupported, nonconverged, cancelled, internal_error. Use structured error messages; do not encode missing data as zero. Batch larger arrays across the binding after measuring overhead.

### Reference ingestion
PubChem for chemical records; NIST for thermophysical data; manufacturer SDS and CAMEO for documented hazard evidence; DWSIM for reference simulations; public molecular benchmark datasets for ML. Respect each source's terms and rate limits. Store record provenance, version, and missing fields. Downloads optional; sample app works offline.

## 11. Safety, privacy and professional limitations

Scientific feasibility, predictive uncertainty, documented reactivity and operational safety are distinct. Missing hazard evidence never means safe. Safety module screens supported evidence and flags incompatibility/unknown scope, not safe mixing instructions. Preserve warnings in exported reports. Do not generate hazardous recipe or process optimization instructions. Initial scenarios are curated nonreactive low-risk fixtures.

Never connect to physical plant or lab equipment. Do not claim regulatory compliance, medical/environmental safety, or readiness for industrial deployment. Qualified chemical engineering review and applicable manufacturer safety data are required for real-world use.

Validate project file schemas and sizes; no arbitrary executable scripts or untrusted model loading. Store user data locally; no telemetry by default. Redact private file paths and secrets from diagnostic exports.

## 12. Nonfunctional requirements

| Category | Target (unmeasured) |
|---|---|
| Performance | Simple mixer p95 under 100 ms excluding startup, measured on target machine |
| Memory | Ordinary small interactive cases under 2 GB; lazy-load rendering and ML |
| Numerical accuracy | Analytical fixtures within 1e-9 absolute or scale-appropriate tolerance |
| Responsiveness | UI remains usable during worker jobs; no UI-thread heavy computation |
| Offline | Open example, calculate and export without network |
| Accessibility | Keyboard navigation, contrast and non-color status labels |
| Reliability | Failed/cancelled results never marked successful; recoverable inputs |
| Reproducibility | Same inputs/data/model versions reproduce results within tolerance |
| Package size | 500–800 MB aspirational installed standard edition; measure after packaging |

M1 8 GB strategy: native arm64 environment, small molecule geometries, on-demand repainting, small datasets, batch limits, optional training dependencies, dedicated release build with stripped binaries, optional model downloads. Do not assume installer size or speed without measurement.

## 13. Independent testing without a laboratory

| Test layer | Method |
|---|---|
| Domain | cargo test; invalid quantities, empty input, units, known balances |
| Numerical | Analytical golden results, conservation invariants, SciPy comparisons |
| Graph | DAG ordering, cycle rejection, missing ports, dependency failure |
| Binding | pytest calls actual compiled Rust extension; tests structured status |
| Scientific | Matching-condition reference data from NIST and DWSIM; document assumptions |
| AI | Held-out split, baseline, leakage audit, MAE/RMSE/R², OOD abstention |
| Evidence | Missing/ambiguous records and unsupported cases cannot get safe status |
| UI | pytest-qt + manual smoke tests: open, run, resize, select, export |
| Packaging | Clean-machine run, sample simulation and export offline |
| Performance | Criterion and Python timing; report machine, version, p95, memory, batch size |

Fixture examples: total 2 + 3 = 5 kg/s; vectors [1,1] + [2,1] = [3,2]; input order invariance; empty/negative/NaN errors; supported DAG; cycle rejection; unknown evidence returns review/unsupported. Reference comparisons only apply when models and conditions match. No lab experiment is required for these development tests, but independent professional validation is needed before actual use.

## 14. How to start the project — exact order

### Day 1: Verify your Mac development environment

~~~bash
uname -m                  # expect arm64 on native Apple Silicon
xcode-select -p           # if missing: xcode-select --install
rustc --version
cargo --version
python3 --version
git --version
~~~

If missing, install Rust from https://rustup.rs/ and a compatible Python from https://www.python.org/downloads/. Use Python 3.12 as an initial target. Homebrew is optional. If Python venv fails, verify which interpreter is being used before proceeding.

### Days 1–2: Bootstrap the cross-language project

~~~bash
mkdir reactor && cd reactor
git init
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install maturin pytest
maturin init --bindings pyo3 --mixed
maturin develop
~~~

Inspect the generated module name and call its sample extension function from Python using the generated names. Commit the passing smoke test. The generated layout is a bootstrap, not the final workspace. Refactor only after the import works.

### Days 2–3: First real Rust calculation

Create reactor-core with typed streams, mass balance and validation. Write unit tests before binding. Create reactor-py adapter and expose the calculation to Python. Use cargo test and integration tests. Do not add the whole thermodynamic engine yet.

Eventual mixed-project configuration (merge with generated package metadata):
~~~toml
[build-system]
requires = ["maturin>=1,<2"]
build-backend = "maturin"

[tool.maturin]
manifest-path = "crates/reactor-py/Cargo.toml"
python-source = "python"
module-name = "reactor._native"
~~~

The binding crate must be a cdylib with a matching _native module initializer and compatible locked PyO3 configuration. Root Cargo workspace lists reactor-core and reactor-py. Run maturin develop again and import reactor._native.

### Days 3–5: Native user interface

~~~bash
python -m pip install PySide6 pyqtgraph numpy
~~~

Build QMainWindow with navigation, mixture form, results table and graph. Connect Run to a background worker calling Rust. Display invalid input and calculated output. Create python/reactor/__main__.py for the eventual package entry point, then launch via python -m reactor.

### Days 5–7: Interactive 3D prototype

~~~bash
python -m pip install rdkit pyvista pyvistaqt
~~~

Verify native arm64 dependencies. Set QT_API=pyside6 before importing QtPy/PyVistaQt. Embed QtInteractor and render a sphere first; then generate and display one supported molecular structure from RDKit. Add camera reset, atom picking, labels and reduce-motion option. Do not begin with complex CFD or direct reaction animations.

### Week 2 onward
Add local project persistence and reference data. Then numerical/model validation, process graph and ML. Install SciPy and scikit-learn only for the ML/reference stage. Build one feature end-to-end rather than generating many empty crates.

### Seven-day milestone definition
- Native desktop window launches.
- A real Rust mass-balance function is invoked from Python.
- At least three meaningful Rust tests and one integration test pass.
- User can enter an abstract supported scenario and view numeric results and validation states.
- A rotatable 3D sample or molecular geometry appears.
- README contains setup, screenshot and limitations.
- No paid API or external laboratory needed.

## 15. Implementation milestones

| Week | Work | Exit gate |
|---|---|---|
| 1 | Core, bindings, native UI and 3D spike | Working vertical slice |
| 2 | Compound library, sources, SQLite | Cached sample and provenance |
| 3 | Energy balance, solvers and supported properties | Verified reference comparisons |
| 4 | Process canvas, DAG execution | Mixer/splitter cases; cycle rejected |
| 5 | Python ML training and evaluation | Baseline, held-out metrics, model card |
| 6 | AI integration, compare results, evidence | Clear applicability + warning states |
| 7 | Premium UI, motion, charts and export | Responsive UI + export tests |
| 8 | Packaging, benchmarks and documentation | Clean install and reproducible demo |

This is an aggressive solo portfolio target, not a promise of industrial-grade completeness. Scientific validation and packaging may extend the timeline.

## 16. Portfolio positioning and demonstration

Explain the system in five minutes: problem → select sample compound/structure → Rust numerical calculation → process graph and scheduling → Python feature generation and measured model accuracy → evidence/uncertainty → real 3D visualization and report. Show ownership and typed errors, Rust/Python boundary, experimental setup, held-out ML evaluation, and actual measured performance. Do not claim speedups or model accuracy before testing.

Deliverables: README, architecture diagram, source tree, model card, sample project, golden fixtures, test output, measured benchmark report, screenshots and installation instructions. Optional demo video for LinkedIn/GitHub.

## 17. Reference documentation

- Maturin mixed project: https://www.maturin.rs/project_layout.html
- PyO3: https://pyo3.rs/
- Qt for Python: https://doc.qt.io/qtforpython-6/gettingstarted.html
- PyVistaQt: https://qt.pyvista.org/usage.html
- RDKit: https://www.rdkit.org/docs/
- PyQtGraph: https://pyqtgraph.readthedocs.io/
- PubChem: https://pubchem.ncbi.nlm.nih.gov/docs/programmatic-access
- NIST Chemistry WebBook: https://webbook.nist.gov/chemistry/
- DWSIM simulation: https://dwsim.org/help/main/06-simulation.html
- NOAA CAMEO Chemicals: https://cameochemicals.noaa.gov/
- Safety Data Sheet reference (US context, not compliance determination): https://www.osha.gov/sites/default/files/publications/OSHA3514.pdf
- MoleculeNet: https://moleculenet.org/

Review data and software licenses before redistribution. This is an implementation blueprint, not built source code, experimentally verified science or measured application performance.
