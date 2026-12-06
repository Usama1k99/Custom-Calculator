"""
Unit and Currency Converter View (Windows Calculator Style).
Supports instant two-way conversion across 12 domains. Zero emojis.
"""

import math
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject, QRegularExpression, QSize
from PyQt6.QtGui import QRegularExpressionValidator
from PyQt6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QLineEdit, QGridLayout, QPushButton, QWidget
)

from src.core.currency_engine import CurrencyEngine, code_from_label
from src.ui.mode_icons import get_themed_icon

CONVERTER_SIGNIFICANT_DIGITS = 12


class _CurrencySyncBridge(QObject):
    """
    Delivers the background currency-sync result to the GUI thread. Signals emitted from a
    plain Python thread are queued to the receiver's (GUI) thread; QTimer.singleShot called
    from such a thread never fires, which left the UI stuck on 'Syncing live rates...'.
    """
    finished = pyqtSignal(bool, str)


def format_converter_value(result: float) -> str:
    """Formats a conversion result with up to 12 significant digits (no float noise)."""
    if result is None or math.isnan(result):
        return "Invalid input"
    if math.isinf(result):
        return "Overflow"
    if result == 0:
        return "0"
    a = abs(result)
    if a >= 1e15 or a < 1e-9:
        mantissa, exp = f"{result:.{CONVERTER_SIGNIFICANT_DIGITS - 1}e}".split("e")
        if "." in mantissa:
            mantissa = mantissa.rstrip("0").rstrip(".")
        sign = exp[0]
        digits = exp[1:].lstrip("0") or "0"
        return f"{mantissa}e{sign}{digits}"
    try:
        d = Decimal(repr(result))
        exp = d.adjusted() - (CONVERTER_SIGNIFICANT_DIGITS - 1)
        d = d.quantize(Decimal(1).scaleb(exp))
        text = f"{d:f}"
    except (InvalidOperation, ValueError):
        text = f"{result:.{CONVERTER_SIGNIFICANT_DIGITS}g}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


CONVERSION_FACTORS: Dict[str, Dict[str, float]] = {
    "Length": {
        "Meters": 1.0,
        "Kilometers": 1000.0,
        "Centimeters": 0.01,
        "Millimeters": 0.001,
        "Miles": 1609.344,
        "Yards": 0.9144,
        "Feet": 0.3048,
        "Inches": 0.0254
    },
    "Weight and Mass": {
        "Kilograms": 1.0,
        "Grams": 0.001,
        "Milligrams": 0.000001,
        "Metric Tons": 1000.0,
        "Pounds": 0.45359237,
        "Ounces": 0.028349523125,
        "Stone": 6.35029318
    },
    "Volume": {
        "Cubic Meters (m³)": 1000.0,
        "Cubic Centimeters (cm³)": 0.001,
        "Cubic Millimeters (mm³)": 0.000001,
        "Cubic Inches (in³)": 0.016387064,
        "Cubic Feet (ft³)": 28.316846592,
        "Cubic Yards (yd³)": 764.554857984,
        "Liters (L)": 1.0,
        "Milliliters (mL)": 0.001,
        "US Gallons (gal)": 3.785411784,
        "US Quarts (qt)": 0.946352946,
        "US Pints (pt)": 0.473176473,
        "US Cups": 0.2365882365,
        "US Fluid Ounces (fl oz)": 0.0295735295625,
        "Imperial Gallons (UK gal)": 4.54609,
        "US Tablespoons (tbsp)": 0.01478676478125,
        "US Teaspoons (tsp)": 0.00492892159375
    },
    "Speed": {
        "Meters per second": 1.0,
        "Kilometers per hour": 1.0 / 3.6,
        "Miles per hour": 0.44704,
        "Knots": 1852.0 / 3600.0
    },
    "Time": {
        "Seconds": 1.0,
        "Minutes": 60.0,
        "Hours": 3600.0,
        "Days": 86400.0,
        "Weeks": 604800.0,
        "Years": 31536000.0
    },
    "Data": {
        "Bits (b)": 0.125,
        "Bytes (B)": 1.0,
        "Kilobits (Kb)": 128.0,
        "Kilobytes (KB)": 1024.0,
        "Megabits (Mb)": 131072.0,
        "Megabytes (MB)": 1048576.0,
        "Gigabits (Gb)": 134217728.0,
        "Gigabytes (GB)": 1073741824.0,
        "Terabits (Tb)": 137438953472.0,
        "Terabytes (TB)": 1099511627776.0,
        "Petabits (Pb)": 140737488355328.0,
        "Petabytes (PB)": 1125899906842624.0,
        "Exabits (Eb)": 144115188075855872.0,
        "Exabytes (EB)": 1152921504606846976.0,
        "Zettabytes (ZB)": 1180591620717411303424.0,
        "Yottabytes (YB)": 1208925819614629174706176.0
    },
    "Area": {
        "Square meters": 1.0,
        "Square kilometers": 1000000.0,
        "Square feet": 0.09290304,
        "Acres": 4046.8564224,
        "Hectares": 10000.0
    },
    "Energy": {
        "Joules": 1.0,
        "Kilojoules": 1000.0,
        "Calories": 4.184,
        "Kilocalories": 4184.0,
        "Watt-hours": 3600.0,
        "Kilowatt-hours": 3600000.0
    },
    "Power": {
        "Watts": 1.0,
        "Kilowatts": 1000.0,
        "Horsepower": 745.6998715822702
    },
    "Pressure": {
        "Pascals": 1.0,
        "Bar": 100000.0,
        "PSI": 6894.757293168361,
        "Atmospheres": 101325.0
    },
    "Angle": {
        "Degrees": 1.0,
        "Radians": 180.0 / math.pi,
        "Gradians": 0.9
    }
}


class ConverterView(QFrame):
    def __init__(self, category: str = "Length", parent=None):
        super().__init__(parent)
        self.setObjectName("ConverterView")
        self.category = category
        self.currency_engine = CurrencyEngine()
        self._sync_bridge = _CurrencySyncBridge(self)
        self._sync_bridge.finished.connect(self._apply_currency_sync_result)
        self._init_ui()

    def set_category(self, category: str):
        self.category = category
        self._populate_units()
        self._update_input_rules()
        if self.category == "Currency":
            # Auto refresh currency rates if offline or older than 1 hour
            self.currency_engine.fetch_live_rates_async(self._on_currency_synced)
        self._calculate()

    def _allows_negative(self) -> bool:
        return self.category == "Temperature"

    def _update_input_rules(self):
        """Negative values only make sense for Temperature (Windows Calculator behavior)."""
        allow_neg = self._allows_negative()
        pattern = r"^-?\d{0,15}(\.\d{0,10})?$" if allow_neg else r"^\d{0,15}(\.\d{0,10})?$"
        if hasattr(self, "input1"):
            self.input1.setValidator(QRegularExpressionValidator(QRegularExpression(pattern), self.input1))
            if not allow_neg and self.input1.text().startswith("-"):
                self.input1.setText(self.input1.text().lstrip("-") or "0")
        if hasattr(self, "btn_negate"):
            self.btn_negate.setEnabled(allow_neg)

    def update_theme_icons(self, text_color: str):
        btn = getattr(self, "btn_backspace", None)
        if btn:
            try:
                btn.setIcon(get_themed_icon("Backspace", text_color, size=20))
            except RuntimeError:
                pass

    def handle_key_press(self, event) -> bool:
        """Keyboard input routed from MainWindow while the converter is shown."""
        key = event.key()
        text = event.text()
        if text and text.isdigit():
            self._on_key_clicked(text)
            return True
        if text in (".", ","):
            self._on_key_clicked(".")
            return True
        if key == Qt.Key.Key_Backspace:
            self._on_key_clicked("⌫")
            return True
        if key in (Qt.Key.Key_Escape, Qt.Key.Key_Delete):
            self._on_key_clicked("C")
            return True
        if text in ("-", "−") and self._allows_negative():
            self._on_key_clicked("±")
            return True
        return False

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(6)

        # ─── SECTION 1 & 2 & 3: COMPACT TOP CONVERTER INPUTS ────────
        top_container = QWidget()
        top_layout = QVBoxLayout(top_container)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(4)

        # Input 1
        v1 = QVBoxLayout()
        v1.setSpacing(2)
        self.input1 = QLineEdit("1")
        self.input1.setProperty("class", "converterInput")
        self.input1.textChanged.connect(self._on_input1_changed)
        v1.addWidget(self.input1)

        self.combo1 = QComboBox()
        self.combo1.setProperty("class", "unitCombo")
        self.combo1.currentIndexChanged.connect(self._calculate)
        v1.addWidget(self.combo1)
        top_layout.addLayout(v1)

        # Equals Divider
        equals_lbl = QLabel("=")
        equals_lbl.setStyleSheet("font-size: 16px; font-weight: bold; color: #888; padding: 1px 0;")
        top_layout.addWidget(equals_lbl)

        # Input 2
        v2 = QVBoxLayout()
        v2.setSpacing(2)
        self.input2 = QLineEdit("1")
        self.input2.setProperty("class", "converterInput")
        self.input2.setReadOnly(True)
        v2.addWidget(self.input2)

        self.combo2 = QComboBox()
        self.combo2.setProperty("class", "unitCombo")
        self.combo2.currentIndexChanged.connect(self._calculate)
        v2.addWidget(self.combo2)
        top_layout.addLayout(v2)

        # Currency Live Sync Row
        self.currency_status_row = QWidget()
        c_layout = QHBoxLayout(self.currency_status_row)
        c_layout.setContentsMargins(2, 2, 2, 2)
        c_layout.setSpacing(6)

        self.currency_status_lbl = QLabel(self.currency_engine.last_updated_str)
        self.currency_status_lbl.setStyleSheet("font-size: 11px; color: #888888;")
        c_layout.addWidget(self.currency_status_lbl, stretch=1)

        self.btn_refresh_rates = QPushButton("Sync Rates")
        self.btn_refresh_rates.setFixedHeight(22)
        self.btn_refresh_rates.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh_rates.setStyleSheet(
            "QPushButton { font-size: 11px; font-weight: 500; padding: 2px 8px; border-radius: 4px; }"
        )
        self.btn_refresh_rates.clicked.connect(self._sync_live_currency_rates)
        c_layout.addWidget(self.btn_refresh_rates)

        self.currency_status_row.setVisible(self.category == "Currency")
        top_layout.addWidget(self.currency_status_row)

        layout.addWidget(top_container, stretch=0)
        layout.addSpacing(6)

        # ─── SECTION 4: MINI NUMPAD EXPANDING TO FILL BOTTOM ────────
        grid_container = QWidget()
        grid = QGridLayout(grid_container)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(3)
        # Windows-style converter pad: clear + backspace, digits, and +/- (Temperature only)
        key_map = [
            [("C", 0, 0, 1, 2), ("⌫", 0, 2, 1, 1)],
            [("7", 1, 0, 1, 1), ("8", 1, 1, 1, 1), ("9", 1, 2, 1, 1)],
            [("4", 2, 0, 1, 1), ("5", 2, 1, 1, 1), ("6", 2, 2, 1, 1)],
            [("1", 3, 0, 1, 1), ("2", 3, 1, 1, 1), ("3", 3, 2, 1, 1)],
            [("±", 4, 0, 1, 1), ("0", 4, 1, 1, 1), (".", 4, 2, 1, 1)],
        ]
        from PyQt6.QtWidgets import QSizePolicy
        for row in key_map:
            for key, r, c, rs, cs in row:
                btn = QPushButton(key)
                btn.setProperty("class", "calcKey numKey" if key.isdigit() or key in (".", "±") else "calcKey fnKey")
                btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
                btn.setMinimumHeight(38)
                btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                btn.clicked.connect(lambda _, k=key: self._on_key_clicked(k))
                if key == "⌫":
                    btn.setText("")
                    btn.setToolTip("Backspace")
                    btn.setIcon(get_themed_icon("Backspace", "#FFFFFF", size=20))
                    btn.setIconSize(QSize(20, 20))
                    self.btn_backspace = btn
                elif key == "±":
                    btn.setText("+/-")
                    btn.setToolTip("Negate (Temperature only)")
                    self.btn_negate = btn
                grid.addWidget(btn, r, c, rs, cs)
        layout.addWidget(grid_container, stretch=1)

        self._populate_units()
        self._update_input_rules()
        self._calculate()

    def _populate_units(self):
        self.combo1.blockSignals(True)
        self.combo2.blockSignals(True)
        self.combo1.clear()
        self.combo2.clear()

        if self.category == "Temperature":
            units = ["Celsius", "Fahrenheit", "Kelvin"]
            self.currency_status_row.setVisible(False)
        elif self.category == "Currency":
            units = self.currency_engine.get_currency_list()
            self.currency_status_row.setVisible(True)
            self.currency_status_lbl.setText(self.currency_engine.last_updated_str)
        else:
            factors = CONVERSION_FACTORS.get(self.category, CONVERSION_FACTORS["Length"])
            units = list(factors.keys())
            self.currency_status_row.setVisible(False)

        for u in units:
            self.combo1.addItem(u)
            self.combo2.addItem(u)

        if len(units) > 1:
            self.combo2.setCurrentIndex(1)

        self.combo1.blockSignals(False)
        self.combo2.blockSignals(False)

    def _sync_live_currency_rates(self):
        self.btn_refresh_rates.setEnabled(False)
        self.currency_status_lbl.setText("Syncing live rates...")
        self.currency_engine.fetch_live_rates_async(self._on_currency_synced)

    def _on_currency_synced(self, success: bool, msg: str):
        # Called on the worker thread: hop to the GUI thread through a queued Qt signal
        try:
            self._sync_bridge.finished.emit(bool(success), str(msg))
        except RuntimeError:
            pass  # view already destroyed

    def _apply_currency_sync_result(self, success=True, msg: str = ""):
        if isinstance(success, str) and not msg:  # backward-compatible single-arg call
            success, msg = True, success
        self.btn_refresh_rates.setEnabled(True)
        self.currency_status_lbl.setText(msg)
        self._calculate()

    def _on_key_clicked(self, key: str):
        cur = self.input1.text()
        if key == "C":
            self.input1.setText("0")
        elif key == "⌫":
            new = cur[:-1]
            self.input1.setText(new if new not in ("", "-") else "0")
        elif key == "±":
            if not self._allows_negative():
                return
            if cur.startswith("-"):
                self.input1.setText(cur[1:] or "0")
            elif cur not in ("", "0"):
                self.input1.setText("-" + cur)
        elif key == ".":
            if "." not in cur:
                self.input1.setText((cur or "0") + ".")
        else:
            digits = sum(ch.isdigit() for ch in cur)
            if cur in ("0", ""):
                self.input1.setText(key)
            elif cur == "-0":
                self.input1.setText("-" + key)
            elif digits < 15:
                self.input1.setText(cur + key)

    def _on_input1_changed(self, text: str):
        self._calculate()

    def _calculate(self):
        text = self.input1.text().strip()
        if text in ("", "-", ".", "-."):
            # Partially typed number: treat as zero instead of flashing an error
            text = "0"

        try:
            val = float(text)
        except ValueError:
            self.input2.setText("Invalid input")
            return

        unit1 = self.combo1.currentText()
        unit2 = self.combo2.currentText()

        if self.category == "Temperature":
            result = self._convert_temperature(val, unit1, unit2)
        elif self.category == "Currency":
            code1 = code_from_label(unit1)
            code2 = code_from_label(unit2)
            result = self.currency_engine.convert(val, code1, code2)
        else:
            factors = CONVERSION_FACTORS.get(self.category, CONVERSION_FACTORS["Length"])
            f1 = factors.get(unit1, 1.0)
            f2 = factors.get(unit2, 1.0)
            # base = val * f1; result = base / f2
            result = (val * f1) / f2

        self.input2.setText(format_converter_value(result))

    def _convert_temperature(self, val: float, u1: str, u2: str) -> float:
        # Convert u1 to Celsius
        if u1 == "Fahrenheit":
            c = (val - 32) * 5 / 9
        elif u1 == "Kelvin":
            c = val - 273.15
        else:
            c = val

        # Convert Celsius to u2
        if u2 == "Fahrenheit":
            return (c * 9 / 5) + 32
        elif u2 == "Kelvin":
            return c + 273.15
        else:
            return c
