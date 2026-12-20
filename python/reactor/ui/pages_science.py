"""Screens 4–7: Scientific Calculator, AI Predictions, Model Evaluation, and History."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import reactor
from reactor.ai.esol import (
    DEFAULT_DATA_PATH,
    DEFAULT_MANIFEST_PATH,
    DEFAULT_MODEL_PATH,
    featurize_records,
    load_and_clean_esol,
    predict_solubility,
    scaffold_split,
)
from reactor.resolve import resolve_candidates
from reactor.storage import history
from reactor.ui import theme
from reactor.ui.mixer_sim import MixingSimulationWidget
from reactor.ui.pages_core import make_badge, make_card, make_header, set_badge
from reactor.workers import WorkerSignals, run_in_background

pg.setConfigOptions(antialias=True, background=theme.BG_ELEVATED, foreground=theme.TEXT_MUTED)

UNIT_OPTIONS: dict[str, list[str]] = {
    "temperature": ["K", "C", "F"],
    "mass_flow": ["kg/s", "g/s", "kg/h", "lb/h"],
    "pressure": ["Pa", "kPa", "bar", "atm"],
}


def _style_plot(plot: pg.PlotWidget, title: str, x_label: str, y_label: str) -> None:
    plot.setTitle(title, color=theme.TEXT_PRIMARY, size="11pt")
    plot.setLabel("bottom", x_label, color=theme.TEXT_MUTED)
    plot.setLabel("left", y_label, color=theme.TEXT_MUTED)
    plot.showGrid(x=True, y=True, alpha=0.18)


class ScientificCalculatorPage(QWidget):
    def __init__(
        self,
        keepalive: set[WorkerSignals],
        on_recorded: Callable[[], None],
        on_status: Callable[[str], None],
    ) -> None:
        super().__init__()
        self._keepalive = keepalive
        self._on_recorded = on_recorded
        self._on_status = on_status

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)
        root.addLayout(
            make_header(
                "Scientific Calculator",
                "Deterministic Rust engine via PyO3: nonreactive steady-state mass balance and SI unit conversion.",
                "Rust Calculated",
                "BadgeSuccess",
            )
        )

        tabs = QTabWidget()
        tabs.addTab(self._build_balance_tab(), "Nonreactive Mass Balance")
        tabs.addTab(self._build_unit_tab(), "SI Unit Converter")
        root.addWidget(tabs, stretch=1)

    def _build_balance_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        top = QHBoxLayout()
        top.addWidget(QLabel("Components (comma-separated):"))
        self._comp_input = QLineEdit("A, B")
        self._comp_input.setMaximumWidth(240)
        top.addWidget(self._comp_input)
        top.addWidget(QLabel("Tolerance (kg/s):"))
        self._tol_input = QLineEdit("1e-9")
        self._tol_input.setMaximumWidth(110)
        top.addWidget(self._tol_input)
        add_btn = QPushButton("Add Stream")
        add_btn.clicked.connect(self._add_stream_row)
        rm_btn = QPushButton("Remove Selected")
        rm_btn.clicked.connect(self._remove_stream_row)
        self._solve_btn = QPushButton("Solve in Rust")
        self._solve_btn.setObjectName("PrimaryButton")
        self._solve_btn.clicked.connect(self._solve_balance)
        top.addStretch(1)
        top.addWidget(add_btn)
        top.addWidget(rm_btn)
        top.addWidget(self._solve_btn)
        layout.addLayout(top)

        self._stream_table = QTableWidget(2, 3)
        self._stream_table.setHorizontalHeaderLabels(["Flows (kg/s, comma-sep)", "Temperature (K)", "Pressure (Pa)"])
        self._stream_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._stream_table.verticalHeader().setVisible(True)
        self._set_stream_row(0, "1.0, 1.0", "298.15", "101325")
        self._set_stream_row(1, "2.0, 1.0", "310.0", "101325")
        self._stream_table.setMaximumHeight(112)
        layout.addWidget(self._stream_table)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        res_card, res_lay = make_card("Inspector")
        header = QHBoxLayout()
        t = QLabel("Balance Results")
        t.setObjectName("SectionTitle")
        self._bal_badge = make_badge("Idle", "BadgeCyan")
        header.addWidget(t)
        header.addStretch(1)
        header.addWidget(self._bal_badge)
        res_lay.addLayout(header)
        self._bal_out = QPlainTextEdit()
        self._bal_out.setReadOnly(True)
        res_lay.addWidget(self._bal_out, stretch=1)

        plot_card, plot_lay = make_card()
        self._frac_plot = pg.PlotWidget()
        _style_plot(self._frac_plot, "Outlet Mass Fractions", "Component Index", "Mass Fraction")
        plot_lay.addWidget(self._frac_plot)

        splitter.addWidget(res_card)
        splitter.addWidget(plot_card)
        splitter.setSizes([470, 470])
        splitter.setMinimumHeight(210)
        layout.addWidget(splitter, stretch=1)

        sim_card, sim_lay = make_card()
        self._mixer_sim = MixingSimulationWidget()
        sim_lay.addWidget(self._mixer_sim)
        layout.addWidget(sim_card)
        return page

    def _set_stream_row(self, row: int, flows: str, temp: str, press: str) -> None:
        self._stream_table.setItem(row, 0, QTableWidgetItem(flows))
        self._stream_table.setItem(row, 1, QTableWidgetItem(temp))
        self._stream_table.setItem(row, 2, QTableWidgetItem(press))

    def _add_stream_row(self) -> None:
        r = self._stream_table.rowCount()
        self._stream_table.insertRow(r)
        self._set_stream_row(r, "0.5, 0.5", "298.15", "101325")

    def _remove_stream_row(self) -> None:
        row = self._stream_table.currentRow()
        if row >= 0 and self._stream_table.rowCount() > 1:
            self._stream_table.removeRow(row)

    def _solve_balance(self) -> None:
        try:
            components = [c.strip() for c in self._comp_input.text().split(",") if c.strip()]
            tol = float(self._tol_input.text().strip())
            inlets = []
            for r in range(self._stream_table.rowCount()):
                flows_txt = self._stream_table.item(r, 0).text() if self._stream_table.item(r, 0) else ""
                temp_txt = self._stream_table.item(r, 1).text() if self._stream_table.item(r, 1) else ""
                press_txt = self._stream_table.item(r, 2).text() if self._stream_table.item(r, 2) else ""
                inlets.append(
                    {
                        "flows": [float(x.strip()) for x in flows_txt.split(",") if x.strip()],
                        "temperature_k": float(temp_txt),
                        "pressure_pa": float(press_txt),
                    }
                )
        except Exception as exc:  # noqa: BLE001
            set_badge(self._bal_badge, "INVALID", "BadgeDanger")
            self._bal_out.setPlainText(f"Input parse error: {exc}")
            return

        self._solve_btn.setEnabled(False)
        self._on_status("Running Rust mass balance...")

        def ok(res: dict[str, Any]) -> None:
            status = res["status"]
            set_badge(self._bal_badge, status.upper(), "BadgeSuccess" if status == "converged" else "BadgeWarning")
            self._bal_out.setPlainText(json.dumps(res, indent=2))
            self._frac_plot.clear()
            fracs = res["mass_fractions"]
            names = res["component_names"]
            if fracs is not None:
                xs = np.arange(len(names))
                bar = pg.BarGraphItem(x=xs, height=fracs, width=0.55, brush=theme.ACCENT_CYAN)
                self._frac_plot.addItem(bar)
                self._frac_plot.getAxis("bottom").setTicks([[(i, n) for i, n in enumerate(names)]])
                self._frac_plot.setYRange(0.0, 1.05)
            else:
                self._frac_plot.setTitle("Undefined Composition (Total Flow = 0)", color=theme.STATUS_WARNING)
            self._mixer_sim.update_simulation(inlets, res)
            history.record_run(
                "mass_balance",
                f"Mix {len(inlets)} streams ({', '.join(names)})",
                "Rust reactor.mix_streams",
                status,
                {"components": components, "inlets": inlets, "tolerance_kg_s": tol},
                res,
            )
            self._on_recorded()

        def err(msg: str) -> None:
            set_badge(self._bal_badge, "ERROR", "BadgeDanger")
            self._bal_out.setPlainText(msg)

        def done() -> None:
            self._solve_btn.setEnabled(True)
            self._on_status("Ready")

        run_in_background(
            lambda: reactor.mix_streams(components, inlets, tolerance_kg_s=tol),
            ok,
            err,
            done,
            self._keepalive,
        )

    def _build_unit_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        card, card_lay = make_card("ElevatedCard")
        form = QFormLayout()
        form.setSpacing(12)
        self._u_kind = QComboBox()
        self._u_kind.addItems(list(UNIT_OPTIONS.keys()))
        self._u_kind.currentTextChanged.connect(self._sync_unit_combos)
        self._u_val = QDoubleSpinBox()
        self._u_val.setRange(-1e9, 1e12)
        self._u_val.setDecimals(6)
        self._u_val.setValue(25.0)
        self._u_from = QComboBox()
        self._u_to = QComboBox()
        form.addRow("Quantity Kind", self._u_kind)
        form.addRow("Input Value", self._u_val)
        form.addRow("From Unit", self._u_from)
        form.addRow("To Unit", self._u_to)
        card_lay.addLayout(form)

        conv_btn = QPushButton("Convert via Rust")
        conv_btn.setObjectName("PrimaryButton")
        conv_btn.clicked.connect(self._run_convert)
        card_lay.addWidget(conv_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(card)

        out_card, out_lay = make_card("Inspector")
        self._u_result = QLabel("—")
        self._u_result.setObjectName("MetricValue")
        self._u_note = QLabel("Converts through SI base units (K, kg/s, Pa) with physical domain validation.")
        self._u_note.setObjectName("Muted")
        out_lay.addWidget(QLabel("Converted Value"))
        out_lay.addWidget(self._u_result)
        out_lay.addWidget(self._u_note)
        layout.addWidget(out_card)
        layout.addStretch(1)
        self._sync_unit_combos("temperature")
        return page

    def _sync_unit_combos(self, kind: str) -> None:
        units = UNIT_OPTIONS[kind]
        self._u_from.clear()
        self._u_to.clear()
        self._u_from.addItems(units)
        self._u_to.addItems(units)
        if len(units) > 1:
            self._u_from.setCurrentIndex(1 if kind == "temperature" else 0)
            self._u_to.setCurrentIndex(0 if kind == "temperature" else 1)

    def _run_convert(self) -> None:
        kind = self._u_kind.currentText()
        val = self._u_val.value()
        fu = self._u_from.currentText()
        tu = self._u_to.currentText()
        try:
            out = reactor.convert_unit(kind, val, fu, tu)
        except Exception as exc:  # noqa: BLE001
            self._u_result.setText("Error")
            self._u_note.setText(str(exc))
            return
        self._u_result.setText(f"{out:.6g} {tu}")
        self._u_note.setText(f"{val:g} {fu} = {out:.6g} {tu} (computed via SI base unit in Rust)")
        history.record_run(
            "unit_conversion",
            f"{val:g} {fu} → {out:.6g} {tu}",
            "Rust reactor.convert_unit",
            "success",
            {"kind": kind, "value": val, "from": fu, "to": tu},
            {"value": out, "unit": tu},
        )
        self._on_recorded()


class PredictionsPage(QWidget):
    def __init__(
        self,
        keepalive: set[WorkerSignals],
        on_recorded: Callable[[], None],
        on_status: Callable[[str], None],
    ) -> None:
        super().__init__()
        self._keepalive = keepalive
        self._on_recorded = on_recorded
        self._on_status = on_status

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)
        root.addLayout(
            make_header(
                "AI Property Predictions",
                "Delaney ESOL aqueous solubility (Random Forest) with Tanimoto out-of-domain screening.",
                "ML Prediction",
                "BadgeViolet",
            )
        )

        card, lay = make_card()
        bar = QHBoxLayout()
        self._input_mode = QComboBox()
        self._input_mode.addItems(["Formula", "SMILES", "Name"])
        self._input_mode.currentTextChanged.connect(self._update_placeholder)
        self._smiles = QLineEdit("C2H6O")
        self._smiles.setPlaceholderText("Enter formula (e.g. H2O, C2H6O, C6H6, C8H10N4O2)...")
        self._smiles.returnPressed.connect(self.run_prediction)
        self._isomer_box = QComboBox()
        self._isomer_box.setVisible(False)
        self._isomer_box.currentIndexChanged.connect(self._on_isomer_selected)
        self._isomers: list[dict[str, Any]] = []
        self._btn = QPushButton("Predict logS")
        self._btn.setObjectName("VioletButton")
        self._btn.clicked.connect(self.run_prediction)
        bar.addWidget(self._input_mode)
        bar.addWidget(self._smiles, stretch=1)
        bar.addWidget(self._isomer_box)
        bar.addWidget(self._btn)
        lay.addLayout(bar)
        self._msg = QLabel("Enter a molecular formula, name, or SMILES · Point estimate only (uncertainty not calibrated).")
        self._msg.setObjectName("Muted")
        lay.addWidget(self._msg)
        root.addWidget(card)

        kpi = QHBoxLayout()
        kpi.setSpacing(12)
        c1, l1 = make_card("ElevatedCard")
        self._pred_val = QLabel("—")
        self._pred_val.setObjectName("MetricValue")
        l1.addWidget(QLabel("Predicted logS (log10 mol/L)"))
        l1.addWidget(self._pred_val)
        l1.addWidget(QLabel("Uncertainty: not calibrated"))
        kpi.addWidget(c1, stretch=1)

        c2, l2 = make_card("ElevatedCard")
        self._ood_badge = make_badge("Waiting", "BadgeCyan")
        self._sim_val = QLabel("—")
        self._sim_val.setObjectName("MetricValue")
        l2.addWidget(QLabel("Max Tanimoto Similarity"))
        l2.addWidget(self._sim_val)
        l2.addWidget(self._ood_badge, alignment=Qt.AlignmentFlag.AlignLeft)
        kpi.addWidget(c2, stretch=1)
        root.addLayout(kpi)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        plot_card, plot_lay = make_card()
        self._sim_plot = pg.PlotWidget()
        _style_plot(self._sim_plot, "Applicability Domain (Tanimoto vs Threshold)", "", "Similarity")
        self._sim_plot.setYRange(0.0, 1.05)
        plot_lay.addWidget(self._sim_plot)

        detail_card, detail_lay = make_card("Inspector")
        d_title = QLabel("Prediction Inspector & Warnings")
        d_title.setObjectName("SectionTitle")
        detail_lay.addWidget(d_title)
        self._out = QPlainTextEdit()
        self._out.setReadOnly(True)
        detail_lay.addWidget(self._out, stretch=1)

        splitter.addWidget(plot_card)
        splitter.addWidget(detail_card)
        splitter.setSizes([460, 480])
        root.addWidget(splitter, stretch=1)

    def _update_placeholder(self, mode: str) -> None:
        hints = {
            "Formula": "Enter formula (e.g. H2O, C2H6O, C6H6, C8H10N4O2)...",
            "SMILES": "Enter SMILES (e.g. CCO, c1ccccc1, CC(=O)Oc1ccccc1C(=O)O)...",
            "Name": "Enter compound name (e.g. ethanol, benzene, caffeine)...",
        }
        self._smiles.setPlaceholderText(hints.get(mode, ""))
        self._isomer_box.setVisible(False)

    def _on_isomer_selected(self, idx: int) -> None:
        if 0 <= idx < len(self._isomers):
            c = self._isomers[idx]
            label = f"{c.get('title') or c['smiles']} ({c.get('molecular_formula') or ''})"
            self._predict_resolved_smiles(c["smiles"], label)

    def predict_smiles(self, smiles: str) -> None:
        self._input_mode.setCurrentText("SMILES")
        self._smiles.setText(smiles.strip())
        self._isomer_box.setVisible(False)
        self._predict_resolved_smiles(smiles.strip(), smiles.strip())

    def run_prediction(self) -> None:
        mode = self._input_mode.currentText()
        query = self._smiles.text().strip()
        if not query:
            self._msg.setText(f"Error: enter a {mode}.")
            return
        if mode == "SMILES":
            self._isomer_box.setVisible(False)
            self._predict_resolved_smiles(query, query)
            return

        self._btn.setEnabled(False)
        self._msg.setText(f"Resolving {mode} '{query}' (cache → PubChem)...")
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
            first = candidates[0]
            display = f"{first.get('title') or first['smiles']} ({query})"
            self._predict_resolved_smiles(first["smiles"], display)

        def err(msg: str) -> None:
            self._msg.setText(f"Lookup failed: {msg}")
            self._out.setPlainText(msg)
            self._btn.setEnabled(True)
            self._on_status("Ready")

        run_in_background(
            lambda: resolve_candidates(mode, query),
            ok,
            err,
            None,
            self._keepalive,
        )

    def _predict_resolved_smiles(self, smi: str, label: str) -> None:
        self._btn.setEnabled(False)
        self._msg.setText(f"Running ESOL inference for {label} ({smi})...")
        self._on_status(f"ESOL prediction: {label}")

        def ok(res: dict[str, Any]) -> None:
            ood = res["ood"]
            self._pred_val.setText(f"{res['predicted_log_s']:.3f}")
            self._sim_val.setText(f"{ood['max_tanimoto']:.4f}")
            in_dom = ood["in_domain"]
            set_badge(self._ood_badge, "IN DOMAIN" if in_dom else "OUT OF DOMAIN", "BadgeSuccess" if in_dom else "BadgeDanger")
            self._msg.setText(
                f"Predicted {label} [{res['canonical_smiles']}] · {'within' if in_dom else 'outside'} training domain (not safety evidence)."
            )
            self._out.setPlainText(json.dumps(res, indent=2))

            self._sim_plot.clear()
            bar = pg.BarGraphItem(
                x=[0],
                height=[ood["max_tanimoto"]],
                width=0.45,
                brush=theme.STATUS_SUCCESS if in_dom else theme.STATUS_DANGER,
            )
            self._sim_plot.addItem(bar)
            thresh_line = pg.InfiniteLine(
                pos=ood["tanimoto_threshold"],
                angle=0,
                pen=pg.mkPen(theme.STATUS_WARNING, width=2, style=Qt.PenStyle.DashLine),
            )
            self._sim_plot.addItem(thresh_line)
            self._sim_plot.getAxis("bottom").setTicks([[(0, "Query vs Train")]])

            history.record_run(
                "ml_prediction",
                f"ESOL {label} → {res['predicted_log_s']:.2f}",
                f"ML {res['model_version']}",
                "in_domain" if in_dom else "out_of_domain",
                {"label": label, "smiles": smi},
                res,
            )
            self._on_recorded()

        def err(msg: str) -> None:
            self._msg.setText(f"Prediction failed: {msg}")
            self._out.setPlainText(msg)

        def done() -> None:
            self._btn.setEnabled(True)
            self._on_status("Ready")

        run_in_background(lambda: predict_solubility(smi), ok, err, done, self._keepalive)


class ModelEvaluationPage(QWidget):
    def __init__(self, keepalive: set[WorkerSignals], on_status: Callable[[str], None]) -> None:
        super().__init__()
        self._keepalive = keepalive
        self._on_status = on_status
        self._loaded_plots = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)
        root.addLayout(
            make_header(
                "Model Evaluation",
                "Measured held-out Bemis–Murcko scaffold test metrics from the real ESOL dataset (zero fabricated points).",
                "Evaluation",
                "BadgeViolet",
            )
        )

        self._metrics_table = QTableWidget(2, 7)
        self._metrics_table.setHorizontalHeaderLabels(
            ["Model", "Val MAE", "Val RMSE", "Val R²", "Test MAE", "Test RMSE", "Test R²"]
        )
        self._metrics_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._metrics_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._metrics_table.verticalHeader().setVisible(False)
        self._metrics_table.setMaximumHeight(110)
        root.addWidget(self._metrics_table)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        p1_card, p1_lay = make_card()
        self._scatter_plot = pg.PlotWidget()
        _style_plot(self._scatter_plot, "Test: Predicted vs Measured logS", "Measured logS", "Predicted logS")
        p1_lay.addWidget(self._scatter_plot)

        p2_card, p2_lay = make_card()
        self._resid_plot = pg.PlotWidget()
        _style_plot(self._resid_plot, "Test Residuals (Predicted − Measured)", "Predicted logS", "Residual")
        p2_lay.addWidget(self._resid_plot)

        splitter.addWidget(p1_card)
        splitter.addWidget(p2_card)
        root.addWidget(splitter, stretch=1)

        meta_card, meta_lay = make_card("Inspector")
        self._meta_text = QPlainTextEdit()
        self._meta_text.setReadOnly(True)
        self._meta_text.setMaximumHeight(130)
        meta_lay.addWidget(self._meta_text)
        root.addWidget(meta_card)

        self._populate_manifest()

    def _populate_manifest(self) -> None:
        if not DEFAULT_MANIFEST_PATH.exists():
            self._meta_text.setPlainText("No ESOL manifest found. Run: python -m reactor.ai.esol")
            return
        manifest = json.loads(DEFAULT_MANIFEST_PATH.read_text(encoding="utf-8"))
        rows = [
            ("Mean Baseline", manifest["metrics"]["mean_baseline"]),
            ("Random Forest", manifest["metrics"]["random_forest"]),
        ]
        for i, (name, m) in enumerate(rows):
            vals = [
                name,
                f"{m['validation']['mae']:.4f}",
                f"{m['validation']['rmse']:.4f}",
                f"{m['validation']['r2']:.4f}",
                f"{m['test']['mae']:.4f}",
                f"{m['test']['rmse']:.4f}",
                f"{m['test']['r2']:.4f}",
            ]
            for c, text in enumerate(vals):
                self._metrics_table.setItem(i, c, QTableWidgetItem(text))

        ds = manifest["dataset"]
        sp = manifest["split"]
        ood = manifest["ood"]
        summary = (
            f"Dataset: {ds['path']} (SHA-256: {ds['sha256'][:16]}…)\n"
            f"Cleaning: {ds['cleaning']['raw_rows']} raw → {ds['cleaning']['unique_molecules']} unique "
            f"({ds['cleaning']['duplicate_rows_collapsed']} duplicates collapsed)\n"
            f"Split ({sp['method']}): train={sp['train_count']} ({sp['train_unique_scaffolds']} scaffolds), "
            f"val={sp['val_count']} ({sp['val_unique_scaffolds']}), test={sp['test_count']} ({sp['test_unique_scaffolds']})\n"
            f"OOD flagged on unseen test scaffolds: {ood['test_flagged_out_of_domain_count']}/{sp['test_count']} "
            f"({ood['test_flagged_out_of_domain_fraction']*100:.1f}%) at threshold {ood['tanimoto_threshold']}"
        )
        self._meta_text.setPlainText(summary)

    def ensure_plots_loaded(self) -> None:
        if self._loaded_plots or not DEFAULT_MODEL_PATH.exists() or not DEFAULT_DATA_PATH.exists():
            return
        self._loaded_plots = True
        self._on_status("Computing held-out ESOL evaluation plots...")

        def work() -> tuple[np.ndarray, np.ndarray]:
            import joblib

            records, _ = load_and_clean_esol(DEFAULT_DATA_PATH)
            X, _, _ = featurize_records(records)
            y = np.array([r.log_s for r in records], dtype=np.float64)
            _, _, test_idx = scaffold_split(records)
            artifact = joblib.load(DEFAULT_MODEL_PATH)
            preds = artifact["model"].predict(X[test_idx])
            return y[test_idx], preds

        def ok(data: tuple[np.ndarray, np.ndarray]) -> None:
            y_true, y_pred = data
            self._scatter_plot.clear()
            lo = float(min(y_true.min(), y_pred.min())) - 0.5
            hi = float(max(y_true.max(), y_pred.max())) + 0.5
            self._scatter_plot.plot([lo, hi], [lo, hi], pen=pg.mkPen(theme.ACCENT_VIOLET, width=1.8, style=Qt.PenStyle.DashLine))
            self._scatter_plot.plot(
                y_true,
                y_pred,
                pen=None,
                symbol="o",
                symbolSize=7,
                symbolBrush=pg.mkBrush(91, 200, 255, 190),
                symbolPen=None,
            )

            residuals = y_pred - y_true
            self._resid_plot.clear()
            self._resid_plot.addItem(pg.InfiniteLine(pos=0.0, angle=0, pen=pg.mkPen(theme.STATUS_WARNING, width=1.5, style=Qt.PenStyle.DashLine)))
            self._resid_plot.plot(
                y_pred,
                residuals,
                pen=None,
                symbol="o",
                symbolSize=7,
                symbolBrush=pg.mkBrush(167, 139, 250, 190),
                symbolPen=None,
            )

        def err(msg: str) -> None:
            self._loaded_plots = False
            self._meta_text.appendPlainText(f"\nPlot load error: {msg}")

        run_in_background(work, ok, err, lambda: self._on_status("Ready"), self._keepalive)


class HistoryPage(QWidget):
    def __init__(self, on_changed: Callable[[], None]) -> None:
        super().__init__()
        self._on_changed = on_changed
        self._rows: list[dict[str, Any]] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)
        root.addLayout(
            make_header(
                "Run history",
                "Immutable local records of lookups, calculations, predictions and reported laboratory measurements.",
                "SQLite Local",
                "BadgeCyan",
            )
        )

        bar_card, bar_lay = make_card()
        bar = QHBoxLayout()
        self._filter = QComboBox()
        self._filter.addItems(["all", "compound_lookup", "mass_balance", "unit_conversion", "fuel_experiment", "fuel_measurement", "ml_prediction"])
        self._filter.currentTextChanged.connect(lambda _: self.refresh())
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh)
        clear_btn = QPushButton("Clear History")
        clear_btn.clicked.connect(self._clear)
        bar.addWidget(QLabel("Filter:"))
        bar.addWidget(self._filter)
        bar.addStretch(1)
        bar.addWidget(refresh_btn)
        bar.addWidget(clear_btn)
        bar_lay.addLayout(bar)
        root.addWidget(bar_card)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(["Time (UTC)", "Type", "Summary", "Provenance", "Status"])
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        self._table.itemSelectionChanged.connect(self._show_selected)

        insp_card, insp_lay = make_card("Inspector")
        t = QLabel("Run Snapshot Inspector")
        t.setObjectName("SectionTitle")
        insp_lay.addWidget(t)
        self._inspector = QPlainTextEdit()
        self._inspector.setReadOnly(True)
        insp_lay.addWidget(self._inspector, stretch=1)

        splitter.addWidget(self._table)
        splitter.addWidget(insp_card)
        splitter.setSizes([640, 380])
        root.addWidget(splitter, stretch=1)

        self.refresh()

    def refresh(self) -> None:
        selected = self._filter.currentText()
        kind = None if selected == "all" else selected
        self._rows = history.list_runs(kind=kind)
        self._table.setRowCount(len(self._rows))
        for i, rec in enumerate(self._rows):
            self._table.setItem(i, 0, QTableWidgetItem(rec["created_at_utc"][:19].replace("T", " ")))
            self._table.setItem(i, 1, QTableWidgetItem(rec["kind"]))
            self._table.setItem(i, 2, QTableWidgetItem(rec["title"]))
            self._table.setItem(i, 3, QTableWidgetItem(rec["provenance"]))
            self._table.setItem(i, 4, QTableWidgetItem(rec["status"]))
        self._table.resizeColumnsToContents()
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        if not self._rows:
            self._inspector.setPlainText("No recorded runs yet.")

    def _show_selected(self) -> None:
        rows = self._table.selectionModel().selectedRows()
        if not rows:
            return
        rec = self._rows[rows[0].row()]
        payload = {
            "id": rec["id"],
            "created_at_utc": rec["created_at_utc"],
            "kind": rec["kind"],
            "provenance": rec["provenance"],
            "status": rec["status"],
            "inputs": json.loads(rec["input_json"]),
            "result": json.loads(rec["result_json"]),
        }
        self._inspector.setPlainText(json.dumps(payload, indent=2))

    def _clear(self) -> None:
        history.clear_runs()
        self.refresh()
        self._on_changed()
