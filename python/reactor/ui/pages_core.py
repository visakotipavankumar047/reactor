"""Screens 1–3: Dashboard, Chemical Explorer, and Interactive 3D Molecular Viewer."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGridLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import reactor
from reactor.ai.esol import DEFAULT_MANIFEST_PATH
from reactor.paths import resource_path
from reactor.resolve import resolve_candidates
from reactor.storage import history
from reactor.ui import theme
from reactor.ui.viewer3d import ConformerData, build_conformer, create_pyvista_interactor, render_conformer
from reactor.workers import WorkerSignals, run_in_background

FIXTURES_DIR = resource_path("tests", "fixtures")
LOGO_PATH = resource_path("assets", "logo.png")

# Verified PubChem CIDs for 50 common research/chemical-engineering compounds.
STARTER_CATALOG_CIDS: list[int] = [
    962, 702, 887, 3776, 180, 176, 753, 5793, 5988, 1176,
    311, 612, 2519, 2244, 3672, 1983, 750, 5950, 5234, 516892,
    10112, 24083, 280, 977, 947, 297, 6324, 6334, 7843, 6325,
    241, 1140, 996, 6115, 8857, 3283, 8028, 679, 222, 784,
    1118, 313, 1004, 284, 971, 243, 338, 174, 1030, 263,
]


def make_card(object_name: str = "Card") -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName(object_name)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 15, 16, 15)
    layout.setSpacing(9)
    return frame, layout


def make_badge(text: str, style_name: str = "BadgeCyan") -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName(style_name)
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lbl.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
    return lbl


def set_badge(lbl: QLabel, text: str, style_name: str) -> None:
    lbl.setText(text)
    lbl.setObjectName(style_name)
    lbl.style().unpolish(lbl)
    lbl.style().polish(lbl)
    lbl.setMinimumWidth(lbl.sizeHint().width() + 20)
    lbl.updateGeometry()
    if lbl.parentWidget() and lbl.parentWidget().layout():
        lbl.parentWidget().layout().activate()


def make_header(title: str, subtitle: str, badge_text: str | None = None, badge_style: str = "BadgeCyan") -> QHBoxLayout:
    row = QHBoxLayout()
    text_col = QVBoxLayout()
    text_col.setSpacing(5)
    t = QLabel(title)
    t.setObjectName("PageTitle")
    s = QLabel(subtitle)
    s.setObjectName("PageSubtitle")
    s.setWordWrap(True)
    text_col.addWidget(t)
    text_col.addWidget(s)
    row.addLayout(text_col, stretch=1)
    if badge_text:
        row.addWidget(make_badge(badge_text, badge_style), alignment=Qt.AlignmentFlag.AlignVCenter)
    return row


class DashboardPage(QWidget):
    def __init__(self, on_navigate: Callable[[int], None]) -> None:
        super().__init__()
        self._on_navigate = on_navigate
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(16)

        hero, hero_layout = make_card()
        hero_row = QHBoxLayout()
        hero_row.setSpacing(18)
        logo = QLabel()
        logo.setStyleSheet("background: transparent;")
        if LOGO_PATH.exists():
            pm = QPixmap(str(LOGO_PATH)).scaledToHeight(42, Qt.TransformationMode.SmoothTransformation)
            logo.setPixmap(pm)
        else:
            logo.setText("REACTOR")
            logo.setObjectName("PageTitle")
        hero_row.addWidget(logo)
        hero_row.addStretch(1)
        hero_row.addWidget(make_badge("Reference Data", "BadgeCyan"))
        hero_row.addWidget(make_badge("Rust Calculated", "BadgeSuccess"))
        hero_row.addWidget(make_badge("ML Prediction", "BadgeViolet"))
        hero_layout.addLayout(hero_row)
        desc = QLabel(
            "Local-first chemical engineering research workbench backed by Rust (PubChem + mass balance + SI units), "
            "RDKit/PyVistaQt 3D geometry, and Delaney ESOL solubility ML. Research prototype — not safety certification."
        )
        desc.setObjectName("Muted")
        desc.setWordWrap(True)
        hero_layout.addWidget(desc)
        root.addWidget(hero)

        # Live KPI cards populated from real SQLite + real ESOL manifest.
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self._kpi_runs = self._add_kpi(kpi_row, "Recorded Runs", "—", "Local SQLite history")
        self._kpi_mae = self._add_kpi(kpi_row, "ESOL Test MAE", "—", "log10(mol/L), scaffold split")
        self._kpi_r2 = self._add_kpi(kpi_row, "ESOL Test R²", "—", "200-tree Random Forest")
        self._kpi_rust = self._add_kpi(kpi_row, "Rust Core", "Active", "PyO3 native arm64")
        root.addLayout(kpi_row)

        actions_card, actions_layout = make_card()
        a_title = QLabel("Quick Launch")
        a_title.setObjectName("SectionTitle")
        actions_layout.addWidget(a_title)
        actions = QGridLayout()
        actions.setHorizontalSpacing(10)
        actions.setVerticalSpacing(10)
        for position, (label, idx, primary) in enumerate([
            ("Fuel testing lab", 4, True),
            ("Explore compounds", 1, False),
            ("Molecular 3D", 2, False),
            ("Scientific calculator", 3, False),
            ("AI predictions", 5, False),
            ("Model evaluation", 6, False),
            ("Run history", 7, False),
        ]):
            button = QPushButton(label)
            if primary:
                button.setObjectName("PrimaryButton")
            button.setMinimumHeight(37)
            button.clicked.connect(lambda _=False, i=idx: self._on_navigate(i))
            actions.addWidget(button, position // 4, position % 4)
        for column in range(4):
            actions.setColumnStretch(column, 1)
        actions_layout.addLayout(actions)
        root.addWidget(actions_card)

        recent_card, recent_layout = make_card()
        r_title = QLabel("Recent Runs")
        r_title.setObjectName("SectionTitle")
        recent_layout.addWidget(r_title)
        self._recent_table = QTableWidget(0, 4)
        self._recent_table.setHorizontalHeaderLabels(["Time (UTC)", "Type", "Summary", "Status"])
        self._recent_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._recent_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._recent_table.setAlternatingRowColors(True)
        self._recent_table.verticalHeader().setVisible(False)
        recent_layout.addWidget(self._recent_table)
        root.addWidget(recent_card, stretch=1)

        self.refresh()

    def _add_kpi(self, row: QHBoxLayout, label: str, value: str, sub: str) -> QLabel:
        card, lay = make_card("ElevatedCard")
        lbl = QLabel(label)
        lbl.setObjectName("Muted")
        val = QLabel(value)
        val.setObjectName("MetricValue")
        sub_lbl = QLabel(sub)
        sub_lbl.setObjectName("PageSubtitle")
        sub_lbl.setWordWrap(True)
        lay.addWidget(lbl)
        lay.addWidget(val)
        lay.addWidget(sub_lbl)
        row.addWidget(card, stretch=1)
        return val

    def refresh(self) -> None:
        self._kpi_runs.setText(str(history.count_runs()))
        if DEFAULT_MANIFEST_PATH.exists():
            manifest = json.loads(DEFAULT_MANIFEST_PATH.read_text(encoding="utf-8"))
            rf_test = manifest["metrics"]["random_forest"]["test"]
            self._kpi_mae.setText(f"{rf_test['mae']:.3f}")
            self._kpi_r2.setText(f"{rf_test['r2']:.3f}")
        else:
            self._kpi_mae.setText("N/A")
            self._kpi_r2.setText("N/A")

        rows = history.list_runs(limit=8)
        self._recent_table.setRowCount(len(rows))
        for i, rec in enumerate(rows):
            self._recent_table.setItem(i, 0, QTableWidgetItem(rec["created_at_utc"][:19].replace("T", " ")))
            self._recent_table.setItem(i, 1, QTableWidgetItem(rec["kind"]))
            self._recent_table.setItem(i, 2, QTableWidgetItem(rec["title"]))
            self._recent_table.setItem(i, 3, QTableWidgetItem(rec["status"]))
        self._recent_table.resizeColumnsToContents()
        self._recent_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)


class ChemicalExplorerPage(QWidget):
    def __init__(
        self,
        keepalive: set[WorkerSignals],
        on_open_3d: Callable[[str], None],
        on_predict: Callable[[str], None],
        on_recorded: Callable[[], None],
        on_status: Callable[[str], None],
    ) -> None:
        super().__init__()
        self._keepalive = keepalive
        self._on_open_3d = on_open_3d
        self._on_predict = on_predict
        self._on_recorded = on_recorded
        self._on_status = on_status
        self._current_smiles = ""
        self._table_rows: list[dict[str, Any]] = []
        self._suggestion_mode = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)
        root.addLayout(
            make_header(
                "Chemical Explorer",
                "Live PubChem lookup by name, molecular formula (e.g. C2H6O), autocomplete, or cached 50-compound starter catalog.",
                "Reference Data",
                "BadgeCyan",
            )
        )

        search_card, search_layout = make_card()
        bar = QHBoxLayout()
        self._search_mode = QComboBox()
        self._search_mode.addItems(["By Name", "By Formula", "Autocomplete"])
        self._query = QLineEdit()
        self._query.setPlaceholderText("e.g. ethanol, C6H6, C8H10N4O2, or partial prefix like 'benz'...")
        self._query.returnPressed.connect(self._run_live_search)
        self._search_btn = QPushButton("Search Internet")
        self._search_btn.setObjectName("PrimaryButton")
        self._search_btn.clicked.connect(self._run_live_search)
        self._sync_btn = QPushButton("Sync 50 Common")
        self._sync_btn.clicked.connect(self._sync_catalog)
        fx_eth = QPushButton("Offline: Ethanol")
        fx_eth.clicked.connect(lambda: self._load_fixture("pubchem_ethanol.json", "Offline fixture: Ethanol"))
        bar.addWidget(self._search_mode)
        bar.addWidget(self._query, stretch=1)
        bar.addWidget(self._search_btn)
        bar.addWidget(self._sync_btn)
        bar.addWidget(fx_eth)
        search_layout.addLayout(bar)
        self._msg = QLabel("Ready — searches hit PubChem live via Rust and cache results locally in SQLite.")
        self._msg.setObjectName("Muted")
        search_layout.addWidget(self._msg)
        root.addWidget(search_card)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        list_card, list_layout = make_card()
        list_hdr = QHBoxLayout()
        l_title = QLabel("Results / Local Cache")
        l_title.setObjectName("SectionTitle")
        self._cache_filter = QLineEdit()
        self._cache_filter.setPlaceholderText("Filter cached name/formula/CID...")
        self._cache_filter.textChanged.connect(lambda txt: self._refresh_cache(txt))
        self._cache_count = QLabel("0 cached")
        self._cache_count.setObjectName("Muted")
        list_hdr.addWidget(l_title)
        list_hdr.addWidget(self._cache_count)
        list_layout.addLayout(list_hdr)
        list_layout.addWidget(self._cache_filter)

        self._results_table = QTableWidget(0, 4)
        self._results_table.setHorizontalHeaderLabels(["CID", "Name", "Formula", "MW"])
        self._results_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._results_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._results_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._results_table.setAlternatingRowColors(True)
        self._results_table.verticalHeader().setVisible(False)
        self._results_table.itemSelectionChanged.connect(self._on_row_selected)
        list_layout.addWidget(self._results_table, stretch=1)

        detail_card, detail_layout = make_card("Inspector")
        d_title = QLabel("Compound Inspector")
        d_title.setObjectName("SectionTitle")
        detail_layout.addWidget(d_title)

        form = QFormLayout()
        form.setSpacing(8)
        self._fields: dict[str, QLabel] = {}
        for key, label in [
            ("cid", "PubChem CID"),
            ("title", "Title"),
            ("molecular_formula", "Formula"),
            ("molecular_weight", "MW (g/mol)"),
            ("smiles", "SMILES"),
            ("iupac_name", "IUPAC Name"),
            ("source", "Provenance"),
        ]:
            val = QLabel("—")
            val.setObjectName("Mono")
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            val.setWordWrap(True)
            form.addRow(QLabel(label), val)
            self._fields[key] = val
        detail_layout.addLayout(form)

        jump_row = QHBoxLayout()
        self._btn_3d = QPushButton("Open in 3D Viewer")
        self._btn_3d.setEnabled(False)
        self._btn_3d.clicked.connect(lambda: self._on_open_3d(self._current_smiles))
        self._btn_ml = QPushButton("Predict Solubility (ESOL)")
        self._btn_ml.setObjectName("VioletButton")
        self._btn_ml.setEnabled(False)
        self._btn_ml.clicked.connect(lambda: self._on_predict(self._current_smiles))
        jump_row.addWidget(self._btn_3d)
        jump_row.addWidget(self._btn_ml)
        detail_layout.addLayout(jump_row)

        self._raw = QPlainTextEdit()
        self._raw.setReadOnly(True)
        self._raw.setMaximumHeight(175)
        detail_layout.addWidget(self._raw)

        splitter.addWidget(list_card)
        splitter.addWidget(detail_card)
        splitter.setSizes([470, 520])
        root.addWidget(splitter, stretch=1)
        self._refresh_cache("")

    def _set_busy(self, busy: bool, status: str) -> None:
        self._search_btn.setEnabled(not busy)
        self._sync_btn.setEnabled(not busy)
        self._on_status(status)

    def _populate_compound_table(self, rows: list[dict[str, Any]]) -> None:
        self._suggestion_mode = False
        self._table_rows = rows
        self._results_table.setHorizontalHeaderLabels(["CID", "Name", "Formula", "MW"])
        self._results_table.setRowCount(len(rows))
        for i, c in enumerate(rows):
            self._results_table.setItem(i, 0, QTableWidgetItem(str(c.get("cid") or "")))
            self._results_table.setItem(i, 1, QTableWidgetItem(c.get("title") or c.get("iupac_name") or "—"))
            self._results_table.setItem(i, 2, QTableWidgetItem(c.get("molecular_formula") or "—"))
            mw = c.get("molecular_weight")
            self._results_table.setItem(i, 3, QTableWidgetItem("—" if mw is None else f"{mw:.2f}"))
        self._results_table.resizeColumnsToContents()
        self._results_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)

    def _populate_suggestions(self, names: list[str]) -> None:
        self._suggestion_mode = True
        self._table_rows = [{"title": n} for n in names]
        self._results_table.setHorizontalHeaderLabels(["#", "Suggested Name (click to fetch)", "", ""])
        self._results_table.setRowCount(len(names))
        for i, n in enumerate(names):
            self._results_table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            self._results_table.setItem(i, 1, QTableWidgetItem(n))
            self._results_table.setItem(i, 2, QTableWidgetItem(""))
            self._results_table.setItem(i, 3, QTableWidgetItem(""))
        self._results_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)

    def _refresh_cache(self, filter_text: str) -> None:
        rows = history.list_cached_compounds(filter_text)
        total = history.count_cached_compounds()
        self._cache_count.setText(f"{total} cached")
        self._populate_compound_table(rows)

    def _on_row_selected(self) -> None:
        sel = self._results_table.selectionModel().selectedRows()
        if not sel:
            return
        row = self._table_rows[sel[0].row()]
        if self._suggestion_mode:
            name = row["title"]
            self._query.setText(name)
            self._search_mode.setCurrentText("By Name")
            self._run_live_search()
            return
        self._show_compound(row)

    def _show_compound(self, res: dict[str, Any]) -> None:
        for key, lbl in self._fields.items():
            val = res.get(key)
            lbl.setText("—" if val is None else str(val))
        self._current_smiles = res.get("smiles") or ""
        has_smiles = bool(self._current_smiles)
        self._btn_3d.setEnabled(has_smiles)
        self._btn_ml.setEnabled(has_smiles)
        self._raw.setPlainText(json.dumps(res, indent=2))

    def _sync_catalog(self) -> None:
        self._set_busy(True, "Syncing 50 common compounds from PubChem...")
        self._msg.setText("Fetching 50 common chemicals and formulas in 1 batch request from PubChem...")

        def ok(compounds: list[dict[str, Any]]) -> None:
            saved = history.upsert_compounds(compounds)
            self._refresh_cache(self._cache_filter.text())
            self._msg.setText(f"Synced and cached {saved} real PubChem compounds locally (available offline).")
            history.record_run(
                "compound_lookup",
                f"Catalog sync: {saved} compounds",
                "PubChem PUG REST (batch)",
                "success",
                {"cid_count": len(STARTER_CATALOG_CIDS)},
                {"cached_count": saved},
            )
            self._on_recorded()

        def err(msg: str) -> None:
            self._msg.setText(f"Catalog sync failed: {msg}")

        run_in_background(
            lambda: reactor.fetch_compounds_by_cids(STARTER_CATALOG_CIDS, timeout_secs=20.0),
            ok,
            err,
            lambda: self._set_busy(False, "Ready"),
            self._keepalive,
        )

    def _run_live_search(self) -> None:
        query = self._query.text().strip()
        if not query:
            self._msg.setText("Error: enter a compound name, formula, or prefix.")
            return
        mode = self._search_mode.currentText()
        self._set_busy(True, f"PubChem {mode}: {query}")
        self._msg.setText(f"Querying PubChem ({mode}) for '{query}' via Rust...")

        if mode == "By Formula":
            def ok_formula(items: list[dict[str, Any]]) -> None:
                if not items:
                    self._populate_compound_table([])
                    self._msg.setText(f"No compounds found for formula '{query}'.")
                    return
                history.upsert_compounds(items)
                self._cache_count.setText(f"{history.count_cached_compounds()} cached")
                self._populate_compound_table(items)
                self._show_compound(items[0])
                self._msg.setText(f"Found {len(items)} compounds matching formula '{query}' (cached in SQLite).")
                history.record_run(
                    "compound_lookup",
                    f"Formula {query}: {len(items)} matches",
                    "PubChem PUG REST (fastformula)",
                    "success",
                    {"formula": query},
                    {"cids": [c["cid"] for c in items]},
                )
                self._on_recorded()

            run_in_background(
                lambda: reactor.search_by_formula(query, max_records=20, timeout_secs=15.0),
                ok_formula,
                lambda msg: self._msg.setText(f"Formula search failed: {msg}"),
                lambda: self._set_busy(False, "Ready"),
                self._keepalive,
            )
            return

        if mode == "Autocomplete":
            def ok_ac(names: list[str]) -> None:
                self._populate_suggestions(names)
                self._msg.setText(f"{len(names)} live suggestions for '{query}' — click any row to load.")

            run_in_background(
                lambda: reactor.suggest_compound_names(query, limit=15, timeout_secs=10.0),
                ok_ac,
                lambda msg: self._msg.setText(f"Autocomplete failed: {msg}"),
                lambda: self._set_busy(False, "Ready"),
                self._keepalive,
            )
            return

        def ok_name(res: Any) -> None:
            self._display_result(query, res, "PubChem PUG REST (live)")

        def err_name(msg: str) -> None:
            self._msg.setText(f"Lookup failed: {msg}")
            self._raw.setPlainText(msg)
            history.record_run("compound_lookup", f"PubChem: {query}", "PubChem PUG REST", "failed", {"query": query}, {"error": msg})
            self._on_recorded()

        run_in_background(
            lambda: reactor.search_compound(query, timeout_secs=10.0),
            ok_name,
            err_name,
            lambda: self._set_busy(False, "Ready"),
            self._keepalive,
        )

    def _load_fixture(self, filename: str, label: str) -> None:
        path = FIXTURES_DIR / filename
        if not path.exists():
            self._msg.setText(f"Missing fixture: {path}")
            return
        raw_json = path.read_text(encoding="utf-8")
        try:
            res = reactor.parse_compound_json(raw_json)
        except Exception as exc:  # noqa: BLE001
            self._msg.setText(f"Parse error: {exc}")
            return
        self._display_result(label, res, f"Saved PubChem fixture ({filename})")

    def _display_result(self, query: str, res: dict[str, Any] | None, provenance: str) -> None:
        if res is None:
            self._current_smiles = ""
            self._btn_3d.setEnabled(False)
            self._btn_ml.setEnabled(False)
            for lbl in self._fields.values():
                lbl.setText("—")
            self._msg.setText(f"No matching compound found for '{query}' (Ok(None) from Rust).")
            self._raw.setPlainText("null")
            history.record_run("compound_lookup", query, provenance, "not_found", {"query": query}, None)
            self._on_recorded()
            return

        history.upsert_compounds([res])
        self._cache_count.setText(f"{history.count_cached_compounds()} cached")
        self._show_compound(res)
        self._msg.setText(f"Loaded {res.get('title') or query} (CID {res.get('cid')}) and cached locally.")
        history.record_run(
            "compound_lookup",
            f"{res.get('title') or query} (CID {res.get('cid')})",
            provenance,
            "success",
            {"query": query},
            res,
        )
        self._on_recorded()


class MoleculeViewerPage(QWidget):
    def __init__(self, keepalive: set[WorkerSignals], on_status: Callable[[str], None]) -> None:
        super().__init__()
        self._keepalive = keepalive
        self._on_status = on_status
        self._plotter: Any = None
        self._plotter_failed = False
        self._cache: dict[str, ConformerData] = {}
        self._current: ConformerData | None = None
        self._selected_atom: int | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)
        root.addLayout(
            make_header(
                "3D Molecular Viewer",
                "Computed RDKit ETKDGv3 conformers rendered natively in PyVistaQt / VTK (not experimental crystal coordinates).",
                "Computed Geometry",
                "BadgeWarning",
            )
        )

        ctrl_card, ctrl_layout = make_card()
        bar = QHBoxLayout()
        self._input_mode = QComboBox()
        self._input_mode.addItems(["Formula", "SMILES", "Name"])
        self._input_mode.currentTextChanged.connect(self._update_placeholder)
        self._smiles = QLineEdit("C2H6O")
        self._smiles.setPlaceholderText("Enter formula (e.g. H2O, C2H6O, C8H10N4O2)...")
        self._smiles.returnPressed.connect(self._resolve_and_load)
        self._isomer_box = QComboBox()
        self._isomer_box.setVisible(False)
        self._isomer_box.currentIndexChanged.connect(self._on_isomer_selected)
        self._isomers: list[dict[str, Any]] = []
        self._render_btn = QPushButton("Build & Render")
        self._render_btn.setObjectName("PrimaryButton")
        self._render_btn.clicked.connect(self._resolve_and_load)
        self._mode = QComboBox()
        self._mode.addItems(["Ball & Stick", "Spacefill", "Stick"])
        self._mode.currentTextChanged.connect(lambda _: self._redraw())
        reset_btn = QPushButton("Reset Camera")
        reset_btn.clicked.connect(self._reset_camera)
        bar.addWidget(self._input_mode)
        bar.addWidget(self._smiles, stretch=1)
        bar.addWidget(self._isomer_box)
        bar.addWidget(self._mode)
        bar.addWidget(self._render_btn)
        bar.addWidget(reset_btn)
        ctrl_layout.addLayout(bar)

        preset_row = QHBoxLayout()
        for label, formula, smi in [
            ("Water (H2O)", "H2O", "O"),
            ("Ethanol (C2H6O)", "C2H6O", "CCO"),
            ("Acetone (C3H6O)", "C3H6O", "CC(=O)C"),
            ("Aspirin (C9H8O4)", "C9H8O4", "CC(=O)Oc1ccccc1C(=O)O"),
            ("Caffeine (C8H10N4O2)", "C8H10N4O2", "CN1C=NC2=C1C(=O)N(C(=O)N2C)C"),
        ]:
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, f=formula, s=smi: self._load_preset(f, s))
            preset_row.addWidget(b)
        preset_row.addStretch(1)
        self._geom_label = QLabel("Geometry: lazy-loaded on first view")
        self._geom_label.setObjectName("Muted")
        preset_row.addWidget(self._geom_label)
        ctrl_layout.addLayout(preset_row)
        root.addWidget(ctrl_card)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self._canvas_card, self._canvas_layout = make_card()
        self._placeholder = QLabel("Initializing 3D viewport when opened...")
        self._placeholder.setObjectName("Muted")
        self._placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._canvas_layout.addWidget(self._placeholder, stretch=1)

        insp_card, insp_layout = make_card("Inspector")
        i_title = QLabel("Atom Inspector")
        i_title.setObjectName("SectionTitle")
        insp_layout.addWidget(i_title)
        i_sub = QLabel("Select a row to highlight that atom in the 3D viewport.")
        i_sub.setObjectName("PageSubtitle")
        insp_layout.addWidget(i_sub)
        self._atom_table = QTableWidget(0, 5)
        self._atom_table.setHorizontalHeaderLabels(["#", "El", "Hyb", "X (Å)", "Y / Z (Å)"])
        self._atom_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._atom_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._atom_table.verticalHeader().setVisible(False)
        self._atom_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._atom_table.itemSelectionChanged.connect(self._on_atom_selected)
        insp_layout.addWidget(self._atom_table, stretch=1)

        splitter.addWidget(self._canvas_card)
        splitter.addWidget(insp_card)
        splitter.setSizes([720, 320])
        root.addWidget(splitter, stretch=1)

    def _update_placeholder(self, mode: str) -> None:
        hints = {
            "Formula": "Enter formula (e.g. H2O, C2H6O, C8H10N4O2)...",
            "SMILES": "Enter SMILES (e.g. CCO, CC(=O)C)...",
            "Name": "Enter compound name (e.g. ethanol, caffeine)...",
        }
        self._smiles.setPlaceholderText(hints.get(mode, ""))
        self._isomer_box.setVisible(False)

    def _load_preset(self, formula: str, smiles: str) -> None:
        self._input_mode.setCurrentText("Formula")
        self._smiles.setText(formula)
        self._isomer_box.setVisible(False)
        self._embed_smiles(smiles)

    def _on_isomer_selected(self, idx: int) -> None:
        if 0 <= idx < len(self._isomers):
            self._embed_smiles(self._isomers[idx]["smiles"])

    def _resolve_and_load(self) -> None:
        mode = self._input_mode.currentText()
        query = self._smiles.text().strip()
        if not query:
            self._geom_label.setText(f"Error: enter a {mode}.")
            return
        if mode == "SMILES":
            self._isomer_box.setVisible(False)
            self._embed_smiles(query)
            return

        self._render_btn.setEnabled(False)
        self._geom_label.setText(f"Resolving {mode} '{query}' (cache → PubChem)...")
        self._on_status(f"Resolving {mode}: {query}")

        def ok(candidates: list[dict[str, Any]]) -> None:
            self._isomers = candidates
            self._isomer_box.blockSignals(True)
            self._isomer_box.clear()
            for c in candidates:
                label = c.get("title") or c.get("iupac_name") or c["smiles"]
                self._isomer_box.addItem(f"{label} ({c['smiles']})")
            self._isomer_box.blockSignals(False)
            self._isomer_box.setVisible(len(candidates) > 1)
            self._embed_smiles(candidates[0]["smiles"])

        def err(msg: str) -> None:
            self._geom_label.setText(f"Lookup error: {msg}")
            self._render_btn.setEnabled(True)
            self._on_status("Ready")

        run_in_background(
            lambda: resolve_candidates(mode, query),
            ok,
            err,
            None,
            self._keepalive,
        )

    def ensure_initialized(self) -> None:
        if self._plotter is not None or self._plotter_failed:
            return
        try:
            self._plotter = create_pyvista_interactor(self._canvas_card)
            self._placeholder.hide()
            self._canvas_layout.addWidget(self._plotter.interactor, stretch=1)
        except Exception as exc:  # noqa: BLE001 — degrade gracefully without OpenGL
            self._plotter_failed = True
            self._placeholder.setText(f"PyVistaQt 3D viewport unavailable: {exc}")
            return
        self._resolve_and_load()

    def load_smiles(self, smiles: str | bool = False) -> None:
        if isinstance(smiles, str) and smiles.strip():
            self._input_mode.setCurrentText("SMILES")
            self._smiles.setText(smiles.strip())
            self._isomer_box.setVisible(False)
            self._embed_smiles(smiles.strip())
        else:
            self._resolve_and_load()

    def _embed_smiles(self, query: str) -> None:
        if not query:
            self._geom_label.setText("Error: empty SMILES.")
            self._render_btn.setEnabled(True)
            return
        if query in self._cache:
            self._apply_conformer(self._cache[query])
            self._render_btn.setEnabled(True)
            self._on_status("Ready")
            return

        self._render_btn.setEnabled(False)
        self._geom_label.setText(f"Embedding 3D conformer for {query}...")
        self._on_status(f"RDKit 3D embed: {query}")

        def ok(conf: ConformerData) -> None:
            self._cache[query] = conf
            self._cache[conf.canonical_smiles] = conf
            self._apply_conformer(conf)

        def err(msg: str) -> None:
            self._geom_label.setText(f"3D error: {msg}")

        def done() -> None:
            self._render_btn.setEnabled(True)
            self._on_status("Ready")

        run_in_background(lambda: build_conformer(query), ok, err, done, self._keepalive)

    def _apply_conformer(self, conf: ConformerData) -> None:
        self._current = conf
        self._selected_atom = None
        self._geom_label.setText(
            f"{conf.geometry_source} · {len(conf.atoms)} atoms · {len(conf.bonds)} bonds (computed, not experimental)"
        )
        self._atom_table.setRowCount(len(conf.atoms))
        for i, a in enumerate(conf.atoms):
            self._atom_table.setItem(i, 0, QTableWidgetItem(str(a["index"])))
            self._atom_table.setItem(i, 1, QTableWidgetItem(a["symbol"]))
            self._atom_table.setItem(i, 2, QTableWidgetItem(a["hybridization"]))
            self._atom_table.setItem(i, 3, QTableWidgetItem(f"{a['x']:+.2f}"))
            self._atom_table.setItem(i, 4, QTableWidgetItem(f"{a['y']:+.2f}, {a['z']:+.2f}"))
        self._redraw()

    def _on_atom_selected(self) -> None:
        rows = self._atom_table.selectionModel().selectedRows()
        self._selected_atom = rows[0].row() if rows else None
        self._redraw()

    def _redraw(self) -> None:
        if self._plotter is None or self._current is None:
            return
        render_conformer(self._plotter, self._current, self._mode.currentText(), self._selected_atom)

    def _reset_camera(self) -> None:
        if self._plotter is not None:
            self._plotter.reset_camera()
            self._plotter.render()

    def closeEvent(self, event: Any) -> None:  # noqa: N802
        if self._plotter is not None:
            try:
                self._plotter.close()
            except Exception:  # noqa: BLE001
                pass
        super().closeEvent(event)
