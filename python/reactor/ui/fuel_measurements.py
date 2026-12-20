"""External fuel laboratory observations, kept separate from calculated blend results."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from reactor.storage import history

# Method identifiers and applicable sample classes are based on ASTM's published
# accreditation scope. Actual procedures and fuel-specific acceptance limits
# must come from the applicable edition and sample specification.
METHODS = {
    "General": [
        ("Appearance / clarity", "Visual", "Observation"),
        ("Density", "ASTM D4052", "kg/m³"),
        ("Water content", "ASTM D6304", "mg/kg"),
        ("Heat of combustion", "ASTM D240", "MJ/kg"),
    ],
    "Gasoline": [
        ("Research octane number", "ASTM D2699", "RON"),
        ("Motor octane number", "ASTM D2700", "MON"),
        ("Distillation T90", "ASTM D86", "°C"),
    ],
    "Diesel": [
        ("Closed-cup flash point", "ASTM D93", "°C"),
        ("Distillation T90", "ASTM D86", "°C"),
        ("Water and sediment", "ASTM D2709", "vol %"),
        ("Cetane number", "ASTM D613", "CN"),
    ],
}

SOURCE = "https://www.astm.org/v3/assets/blt5eb0a2cb04534832/blt3988a2bb693630da/68641313cc0ae5e83b4c72b3/ISO-IEC_17043_ASTM_July_2025.pdf"


class FuelMeasurements(QWidget):
    def __init__(self, on_recorded: Callable[[], None], on_status: Callable[[str], None]) -> None:
        super().__init__()
        self._on_recorded = on_recorded
        self._on_status = on_status
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 10, 6, 6)
        layout.setSpacing(10)

        intro = QLabel("Record actual instrument readings from a laboratory report. Blank values are unmeasured.")
        intro.setObjectName("PageSubtitle")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self._sample = QLineEdit()
        self._sample.setPlaceholderText("Sample ID or report reference")
        self._sample.setAccessibleName("Sample ID")
        self._profile = QComboBox()
        self._profile.addItems(["Gasoline", "Diesel", "General"])
        self._profile.setAccessibleName("Fuel class")
        fields = QHBoxLayout()
        fields.addWidget(self._sample, stretch=1)
        fields.addWidget(self._profile)
        layout.addLayout(fields)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(["Property", "Method", "Unit", "Measured", "Conditions / notes"])
        self._table.verticalHeader().setVisible(False)
        self._table.setAlternatingRowColors(True)
        self._table.setWordWrap(True)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self._table.setColumnWidth(0, 135)
        self._table.setColumnWidth(1, 110)
        self._table.setColumnWidth(2, 68)
        self._table.setColumnWidth(3, 90)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self._table, stretch=1)

        self._feedback = QLabel("No measurements recorded for this sample.")
        self._feedback.setWordWrap(True)
        self._feedback.setObjectName("Muted")
        layout.addWidget(self._feedback)
        source = QLabel(f'<a href="{SOURCE}">ASTM laboratory method reference</a> · Confirm applicability before use.')
        source.setOpenExternalLinks(True)
        source.setWordWrap(True)
        layout.addWidget(source)

        save = QPushButton("Save measured observations")
        save.setObjectName("PrimaryButton")
        save.clicked.connect(self._save)
        layout.addWidget(save)
        self._rows: dict[str, list[tuple[str, str]]] = {}
        self._profile.currentTextChanged.connect(self._populate)
        self._active_profile: str | None = None
        self._populate(self._profile.currentText())

    def _populate(self, profile: str) -> None:
        if self._active_profile:
            self._rows[self._active_profile] = [
                tuple(self._table.item(row, col).text() for col in (3, 4))
                for row in range(self._table.rowCount())
            ]
        methods = METHODS["General"] + METHODS.get(profile, []) if profile != "General" else METHODS["General"]
        self._table.setRowCount(len(methods))
        prior = self._rows.get(profile, [("", "") for _ in methods])
        for row, method in enumerate(methods):
            for column, value in enumerate((*method, *prior[row])):
                item = QTableWidgetItem(value)
                if column < 3:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self._table.setItem(row, column, item)
        self._active_profile = profile

    def _save(self) -> None:
        sample = self._sample.text().strip()
        if not sample:
            self._feedback.setText("Enter the laboratory sample ID or report reference.")
            return
        measurements = []
        for row in range(self._table.rowCount()):
            prop, method, unit, value, notes = (
                self._table.item(row, col).text().strip() for col in range(5)
            )
            if value:
                measurements.append({
                    "property": prop, "method": method, "unit": unit,
                    "reported_value": value, "conditions": notes,
                })
        if not measurements:
            self._feedback.setText("Enter at least one actual observation or instrument reading.")
            return
        try:
            history.record_run(
                "fuel_measurement", f"Fuel sample: {sample}", "User-entered laboratory report",
                "reported_unverified",
                {"sample_id": sample, "fuel_class": self._profile.currentText()},
                {"measurements": measurements, "method_reference": SOURCE,
                 "assessment": "No automatic specification or safety assessment."},
            )
        except (OSError, ValueError, sqlite3.Error) as exc:
            self._feedback.setText(f"Could not save observations: {exc}")
            return
        self._feedback.setText(f"Saved {len(measurements)} reported observations to History.")
        self._on_recorded()
        self._on_status(f"Fuel sample {sample} recorded")
