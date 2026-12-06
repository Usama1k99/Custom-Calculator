"""
Windows Calculator-Style Keypad Grid.
Replicates Windows Calculator's exact Standard (4x6), Scientific (5x7),
and Programmer layouts with 2px tight spacing.
Includes Trigonometry and Function popovers, 2nd key toggles, and themed SVG icons.
"""

from pathlib import Path
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QSize
from PyQt6.QtGui import QColor, QFont, QFontMetrics
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QFrame, QLabel, QSizePolicy, QGraphicsDropShadowEffect, QLayout
)
from src.ui.mode_icons import get_themed_icon
from src.core.engine import format_int_in_radix

RADIX_ORDER = ("HEX", "DEC", "OCT", "BIN")


class SciDropdownButton(QPushButton):
    """Compound dropdown button with vector mode icon, clean typography, and chevron."""

    def __init__(self, mode_icon_name: str, label_text: str, parent=None):
        super().__init__(parent)
        self.setProperty("class", "sciDropdownBtn")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mode_icon_name = mode_icon_name
        self.label_text = label_text

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(6)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        self.lbl_icon = QLabel(self)
        self.lbl_icon.setFixedSize(18, 18)
        self.lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.lbl_icon)

        self.lbl_text = QLabel(label_text, self)
        self.lbl_text.setStyleSheet("font-size: 13px; font-weight: 500; background: transparent;")
        self.lbl_text.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.lbl_text)

        self.lbl_chevron = QLabel(self)
        self.lbl_chevron.setFixedSize(12, 12)
        self.lbl_chevron.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.lbl_chevron)

        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(32)

        font = QFont("Segoe UI", 10)
        font.setWeight(QFont.Weight.Medium)
        fm = QFontMetrics(font)
        text_w = fm.horizontalAdvance(self.label_text)
        self.setMinimumWidth(text_w + 18 + 12 + 28)

    def sizeHint(self) -> QSize:
        font = QFont("Segoe UI", 10)
        font.setWeight(QFont.Weight.Medium)
        fm = QFontMetrics(font)
        text_w = fm.horizontalAdvance(self.label_text)
        return QSize(text_w + 18 + 12 + 28, 32)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def update_icons(self, text_color: str):
        self.lbl_icon.setPixmap(get_themed_icon(self.mode_icon_name, text_color, size=18).pixmap(18, 18))
        self.lbl_chevron.setPixmap(get_themed_icon("ChevronDown", text_color, size=12).pixmap(12, 12))
        self.lbl_text.setStyleSheet(f"font-size: 13px; font-weight: 500; color: {text_color}; background: transparent;")
        font = QFont("Segoe UI", 10)
        font.setWeight(QFont.Weight.Medium)
        fm = QFontMetrics(font)
        text_w = fm.horizontalAdvance(self.label_text)
        self.setMinimumWidth(text_w + 18 + 12 + 28)


class KeypadParenButton(QPushButton):
    """
    Open parenthesis button with a prominent '(' and a dedicated
    bottom-right corner badge indicating the number of open parentheses.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("class", "calcKey fnKey")
        self.setObjectName("Key_(")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.lbl_paren = QLabel("(", self)
        self.lbl_paren.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_paren.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.lbl_paren.setStyleSheet(
            "background: transparent; border: none; font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif; font-size: 17px; font-weight: 500; color: #FFFFFF;"
        )

        self.lbl_badge = QLabel("", self)
        self.lbl_badge.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        self.lbl_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.lbl_badge.setStyleSheet(
            "background: transparent; border: none; font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif; font-size: 11px; font-weight: 700; color: #CCCCCC;"
        )
        self.lbl_badge.setVisible(False)
        self._count = 0
        self._text_color = "#FFFFFF"
        self._scale = 1.0

    def text(self) -> str:
        return self.lbl_paren.text()

    def set_open_count(self, count: int):
        self._count = count
        if count <= 0:
            self.lbl_badge.setText("")
            self.lbl_badge.setVisible(False)
            self.setToolTip("Open parenthesis")
        else:
            self.lbl_badge.setText(str(count))
            self.lbl_badge.setVisible(True)
            self.setToolTip(f"Open parenthesis ({count} open)")
        self._reposition()

    def update_theme(self, text_color: str):
        self._text_color = text_color
        self._apply_label_styles()

    def set_font_scale(self, scale: float):
        """Keeps the '(' label in step with the keypad's size-based font scaling."""
        if abs(scale - self._scale) >= 0.05:
            self._scale = scale
            self._apply_label_styles()

    def _apply_label_styles(self):
        paren_px = int(round(17 * self._scale))
        badge_px = int(round(11 * min(self._scale, 1.6)))
        self.lbl_paren.setStyleSheet(
            f"background: transparent; border: none; font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif; font-size: {paren_px}px; font-weight: 500; color: {self._text_color};"
        )
        self.lbl_badge.setStyleSheet(
            f"background: transparent; border: none; font-family: 'Segoe UI Variable Text', 'Segoe UI', sans-serif; font-size: {badge_px}px; font-weight: 700; color: {self._text_color};"
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition()

    def _reposition(self):
        w = self.width()
        h = self.height()
        if w <= 0 or h <= 0:
            return
        offset_x = -4 if self._count > 0 else 0
        self.lbl_paren.setGeometry(offset_x, 0, w, h)
        bw = 24
        bh = 16
        self.lbl_badge.setGeometry(w - bw - 6, h - bh - 5, bw, bh)


class KeypadWidget(QWidget):
    # Signals
    digitClicked = pyqtSignal(str)
    operatorClicked = pyqtSignal(str)
    unaryFunctionClicked = pyqtSignal(str)
    equalsClicked = pyqtSignal()
    clearClicked = pyqtSignal()
    clearEntryClicked = pyqtSignal()
    backspaceClicked = pyqtSignal()
    negateClicked = pyqtSignal()
    percentageClicked = pyqtSignal()
    parenthesisClicked = pyqtSignal(str)
    angleModeToggled = pyqtSignal(str)
    feToggled = pyqtSignal(bool)
    radixSelected = pyqtSignal(str)

    def __init__(self, mode: str = "Standard", parent=None):
        super().__init__(parent)
        self.setObjectName("KeypadFrame")
        self.mode = mode
        self.current_radix = "DEC"
        self.radix_buttons = {}
        self._radix_value = 0
        self._font_scale = 1.0
        self.button_map = {}
        self._current_text_color = "#FFFFFF"
        self._is_2nd_active = False
        self._is_trig_2nd = False
        self._is_trig_hyp = False
        self._angle_mode = "DEG"
        self._fe_active = False
        self._init_ui()

    def set_mode(self, mode: str):
        if self.mode != mode:
            self.mode = mode
            self._is_2nd_active = False
            self._init_ui()

    def set_angle_mode_text(self, mode_str: str):
        self._angle_mode = mode_str
        if hasattr(self, "btn_angle_mode") and self.btn_angle_mode:
            self.btn_angle_mode.setText(mode_str)

    def update_theme_icons(self, text_color: str):
        self._current_text_color = text_color
        btn = self.button_map.get("⌫")
        if btn:
            try:
                btn.setText("")
                btn.setIcon(get_themed_icon("Backspace", text_color, size=20))
            except RuntimeError:
                pass
        if self.mode == "Scientific":
            if hasattr(self, "btn_trig") and isinstance(self.btn_trig, SciDropdownButton):
                try:
                    self.btn_trig.update_icons(text_color)
                except RuntimeError:
                    pass
            if hasattr(self, "btn_func") and isinstance(self.btn_func, SciDropdownButton):
                try:
                    self.btn_func.update_icons(text_color)
                except RuntimeError:
                    pass
        btn_paren = self.button_map.get("(")
        if isinstance(btn_paren, KeypadParenButton):
            try:
                btn_paren.update_theme(text_color)
            except RuntimeError:
                pass

    def _init_ui(self):
        if self.layout() is not None:
            QWidget().setLayout(self.layout())

        self.button_map.clear()
        master_layout = QVBoxLayout(self)
        master_layout.setContentsMargins(4, 2, 4, 4)
        master_layout.setSpacing(2)

        if self.mode == "Standard":
            grid = QGridLayout()
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setSpacing(2)
            self._build_windows_standard_grid(grid)
            master_layout.addLayout(grid, stretch=1)

        elif self.mode == "Scientific":
            self._build_windows_scientific_layout(master_layout)

        elif self.mode == "Programmer":
            self._build_radix_panel(master_layout)
            grid = QGridLayout()
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setSpacing(2)
            self._build_programmer_grid(grid)
            master_layout.addLayout(grid, stretch=1)
        else:
            self.radix_buttons = {}
        if self.mode != "Programmer":
            self.radix_buttons = {}
        QTimer.singleShot(0, self._update_font_scale)

    # ─────────────────────────────────────────────────────────────────────────
    # STANDARD MODE (4x6)
    # ─────────────────────────────────────────────────────────────────────────
    def _build_windows_standard_grid(self, grid: QGridLayout):
        layout_map = [
            [("%", "fnKey", self.percentageClicked),
             ("CE", "fnKey", self.clearEntryClicked),
             ("C", "fnKey", self.clearClicked),
             ("⌫", "fnKey", self.backspaceClicked)],
            [("1/x", "fnKey", lambda: self.unaryFunctionClicked.emit("recip")),
             ("x²", "fnKey", lambda: self.unaryFunctionClicked.emit("sqr")),
             ("²√x", "fnKey", lambda: self.unaryFunctionClicked.emit("sqrt")),
             ("÷", "opKey", lambda: self.operatorClicked.emit("÷"))],
            [("7", "numKey", lambda: self.digitClicked.emit("7")),
             ("8", "numKey", lambda: self.digitClicked.emit("8")),
             ("9", "numKey", lambda: self.digitClicked.emit("9")),
             ("×", "opKey", lambda: self.operatorClicked.emit("×"))],
            [("4", "numKey", lambda: self.digitClicked.emit("4")),
             ("5", "numKey", lambda: self.digitClicked.emit("5")),
             ("6", "numKey", lambda: self.digitClicked.emit("6")),
             ("−", "opKey", lambda: self.operatorClicked.emit("−"))],
            [("1", "numKey", lambda: self.digitClicked.emit("1")),
             ("2", "numKey", lambda: self.digitClicked.emit("2")),
             ("3", "numKey", lambda: self.digitClicked.emit("3")),
             ("+", "opKey", lambda: self.operatorClicked.emit("+"))],
            [("+/-", "numKey", self.negateClicked),
             ("0", "numKey", lambda: self.digitClicked.emit("0")),
             (".", "numKey", lambda: self.digitClicked.emit(".")),
             ("=", "equalsKey", self.equalsClicked)]
        ]
        self._populate_grid(grid, layout_map)
    # ─────────────────────────────────────────────────────────────────────────
    # SCIENTIFIC MODE (Ribbon + Flyouts + 5x7 Grid)
    # ─────────────────────────────────────────────────────────────────────────
    def _build_windows_scientific_layout(self, parent_layout: QVBoxLayout):
        # 1. Top Ribbon: DEG and F-E
        ribbon_frame = QFrame()
        ribbon_frame.setObjectName("ScientificHeaderBar")
        ribbon_layout = QHBoxLayout(ribbon_frame)
        ribbon_layout.setContentsMargins(0, 0, 0, 2)
        ribbon_layout.setSpacing(6)

        self.btn_angle_mode = QPushButton(self._angle_mode)
        self.btn_angle_mode.setProperty("class", "sciRibbonBtn")
        self.btn_angle_mode.setToolTip("Angle mode: DEG / RAD / GRAD")
        self.btn_angle_mode.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_angle_mode.clicked.connect(self._on_angle_mode_clicked)
        ribbon_layout.addWidget(self.btn_angle_mode)

        self.btn_fe = QPushButton("F-E")
        self.btn_fe.setProperty("class", "sciRibbonBtn")
        self.btn_fe.setCheckable(True)
        self.btn_fe.setChecked(self._fe_active)
        self.btn_fe.setToolTip("Toggle scientific exponential notation")
        self.btn_fe.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_fe.clicked.connect(self._on_fe_clicked)
        ribbon_layout.addWidget(self.btn_fe)

        ribbon_layout.addStretch()
        parent_layout.addWidget(ribbon_frame)

        # 2. Function Dropdowns Row: Trigonometry and Function
        func_row = QHBoxLayout()
        func_row.setContentsMargins(0, 0, 0, 2)
        func_row.setSpacing(6)

        self.btn_trig = SciDropdownButton("Trigonometry", "Trigonometry", self)
        self.btn_trig.clicked.connect(self._toggle_trig_flyout)
        self.btn_trig.update_icons(self._current_text_color)
        func_row.addWidget(self.btn_trig)

        self.btn_func = SciDropdownButton("Function", "Function", self)
        self.btn_func.clicked.connect(self._toggle_func_flyout)
        self.btn_func.update_icons(self._current_text_color)
        func_row.addWidget(self.btn_func)

        func_row.addStretch()
        parent_layout.addLayout(func_row)

        # 3. Trigonometry Popover Drawer (4x2 grid) - Floating overlay over keypad grid
        self.trig_popover = QFrame(self)
        self.trig_popover.setObjectName("SciFlyoutPanel")
        self.trig_popover.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.trig_popover.setAutoFillBackground(True)
        self.trig_popover.setVisible(False)

        trig_shadow = QGraphicsDropShadowEffect(self.trig_popover)
        trig_shadow.setBlurRadius(20)
        trig_shadow.setOffset(0, 6)
        trig_shadow.setColor(QColor(0, 0, 0, 160))
        self.trig_popover.setGraphicsEffect(trig_shadow)

        trig_grid = QGridLayout(self.trig_popover)
        trig_grid.setContentsMargins(4, 4, 4, 4)
        trig_grid.setSpacing(3)
        for col in range(4):
            trig_grid.setColumnStretch(col, 1)
        for row in range(2):
            trig_grid.setRowStretch(row, 1)

        self.trig_2nd_btn = QPushButton("2ⁿᵈ")
        self.trig_2nd_btn.setProperty("class", "sciFlyoutKey")
        self.trig_2nd_btn.setCheckable(True)
        self.trig_2nd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.trig_2nd_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.trig_2nd_btn.clicked.connect(self._toggle_trig_2nd)
        trig_grid.addWidget(self.trig_2nd_btn, 0, 0)

        self.trig_hyp_btn = QPushButton("hyp")
        self.trig_hyp_btn.setProperty("class", "sciFlyoutKey")
        self.trig_hyp_btn.setCheckable(True)
        self.trig_hyp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.trig_hyp_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.trig_hyp_btn.clicked.connect(self._toggle_trig_hyp)
        trig_grid.addWidget(self.trig_hyp_btn, 1, 0)

        self.trig_buttons = {}
        trig_keys = [
            (0, 1, "sin"), (0, 2, "cos"), (0, 3, "tan"),
            (1, 1, "sec"), (1, 2, "csc"), (1, 3, "cot")
        ]
        for r, c, base_fn in trig_keys:
            btn = QPushButton(base_fn)
            btn.setProperty("class", "sciFlyoutKey")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            btn.clicked.connect(lambda _, fn=base_fn: self._on_trig_key_clicked(fn))
            trig_grid.addWidget(btn, r, c)
            self.trig_buttons[base_fn] = btn

        # 4. Function Popover Drawer (3x2 grid) - Floating overlay over keypad grid
        self.func_popover = QFrame(self)
        self.func_popover.setObjectName("SciFlyoutPanel")
        self.func_popover.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.func_popover.setAutoFillBackground(True)
        self.func_popover.setVisible(False)

        func_shadow = QGraphicsDropShadowEffect(self.func_popover)
        func_shadow.setBlurRadius(20)
        func_shadow.setOffset(0, 6)
        func_shadow.setColor(QColor(0, 0, 0, 160))
        self.func_popover.setGraphicsEffect(func_shadow)

        func_grid = QGridLayout(self.func_popover)
        func_grid.setContentsMargins(4, 4, 4, 4)
        func_grid.setSpacing(3)
        for col in range(3):
            func_grid.setColumnStretch(col, 1)
        for row in range(2):
            func_grid.setRowStretch(row, 1)

        funcs = [
            (0, 0, "|x|", "abs"),
            (0, 1, "⌊x⌋", "floor"),
            (0, 2, "⌈x⌉", "ceil"),
            (1, 0, "rand", "rand"),
            (1, 1, "→dms", "dms"),
            (1, 2, "→deg", "deg")
        ]
        for r, c, label, action in funcs:
            btn = QPushButton(label)
            btn.setProperty("class", "sciFlyoutKey")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            btn.clicked.connect(lambda _, act=action: self._on_func_key_clicked(act))
            func_grid.addWidget(btn, r, c)

        # 5. Main Scientific Keypad Grid (5x7)
        self.sci_grid = QGridLayout()
        self.sci_grid.setContentsMargins(0, 0, 0, 0)
        self.sci_grid.setSpacing(2)

        self.sci_key_map = [
            # Row 0: 2nd, pi, e, C, ⌫
            [("2ⁿᵈ", "fnKey", self._toggle_scientific_2nd),
             ("π", "fnKey", lambda: self.digitClicked.emit("π")),
             ("e", "fnKey", lambda: self.digitClicked.emit("e")),
             ("C", "fnKey", self.clearClicked),
             ("⌫", "fnKey", self.backspaceClicked)],
            # Row 1: x², 1/x, |x|, exp, mod
            [("x²", "fnKey", lambda: self._on_sci_2nd_variant("sqr", "cube")),
             ("1/x", "fnKey", lambda: self.unaryFunctionClicked.emit("recip")),
             ("|x|", "fnKey", lambda: self.unaryFunctionClicked.emit("abs")),
             ("exp", "fnKey", lambda: self.operatorClicked.emit("e+")),
             ("mod", "opKey", lambda: self.operatorClicked.emit("mod"))],
            # Row 2: ²√x, (, ), n!, ÷
            [("²√x", "fnKey", lambda: self._on_sci_2nd_variant("sqrt", "cbrt")),
             ("(", "fnKey", lambda: self.parenthesisClicked.emit("(")),
             (")", "fnKey", lambda: self.parenthesisClicked.emit(")")),
             ("n!", "fnKey", lambda: self.unaryFunctionClicked.emit("fact")),
             ("÷", "opKey", lambda: self.operatorClicked.emit("÷"))],
            # Row 3: xʸ, 7, 8, 9, ×
            [("xʸ", "fnKey", lambda: self.operatorClicked.emit("^")),
             ("7", "numKey", lambda: self.digitClicked.emit("7")),
             ("8", "numKey", lambda: self.digitClicked.emit("8")),
             ("9", "numKey", lambda: self.digitClicked.emit("9")),
             ("×", "opKey", lambda: self.operatorClicked.emit("×"))],
            # Row 4: 10ˣ, 4, 5, 6, −
            [("10ˣ", "fnKey", lambda: self._on_sci_2nd_variant("pow10", "pow2")),
             ("4", "numKey", lambda: self.digitClicked.emit("4")),
             ("5", "numKey", lambda: self.digitClicked.emit("5")),
             ("6", "numKey", lambda: self.digitClicked.emit("6")),
             ("−", "opKey", lambda: self.operatorClicked.emit("−"))],
            # Row 5: log, 1, 2, 3, +
            [("log", "fnKey", lambda: self._on_sci_2nd_variant("log", "log2")),
             ("1", "numKey", lambda: self.digitClicked.emit("1")),
             ("2", "numKey", lambda: self.digitClicked.emit("2")),
             ("3", "numKey", lambda: self.digitClicked.emit("3")),
             ("+", "opKey", lambda: self.operatorClicked.emit("+"))],
            # Row 6: ln, +/-, 0, ., =
            [("ln", "fnKey", lambda: self._on_sci_2nd_variant("ln", "exp_e")),
             ("+/-", "numKey", self.negateClicked),
             ("0", "numKey", lambda: self.digitClicked.emit("0")),
             (".", "numKey", lambda: self.digitClicked.emit(".")),
             ("=", "equalsKey", self.equalsClicked)]
        ]

        self._populate_grid(self.sci_grid, self.sci_key_map)
        parent_layout.addLayout(self.sci_grid, stretch=1)

    def _on_angle_mode_clicked(self):
        # Cycles DEG -> RAD -> GRAD -> DEG
        next_map = {"DEG": "RAD", "RAD": "GRAD", "GRAD": "DEG"}
        new_mode = next_map.get(self._angle_mode, "DEG")
        self._angle_mode = new_mode
        self.btn_angle_mode.setText(new_mode)
        self.angleModeToggled.emit(new_mode)

    def _on_fe_clicked(self):
        self._fe_active = self.btn_fe.isChecked()
        self.feToggled.emit(self._fe_active)

    def _toggle_trig_flyout(self):
        is_open = self.btn_trig.isChecked()
        if is_open:
            if hasattr(self, "btn_func"):
                self.btn_func.setChecked(False)
                self.func_popover.setVisible(False)
            btn_pos = self.btn_trig.pos()
            w = 232
            h = 66
            x = max(4, min(btn_pos.x(), self.width() - w - 4))
            self.trig_popover.setGeometry(x, btn_pos.y() + self.btn_trig.height() + 4, w, h)
            self.trig_popover.raise_()
            self.trig_popover.setVisible(True)
        else:
            self.trig_popover.setVisible(False)

    def _toggle_func_flyout(self):
        is_open = self.btn_func.isChecked()
        if is_open:
            if hasattr(self, "btn_trig"):
                self.btn_trig.setChecked(False)
                self.trig_popover.setVisible(False)
            btn_pos = self.btn_func.pos()
            w = 176
            h = 66
            x = max(4, min(btn_pos.x(), self.width() - w - 4))
            self.func_popover.setGeometry(x, btn_pos.y() + self.btn_func.height() + 4, w, h)
            self.func_popover.raise_()
            self.func_popover.setVisible(True)
        else:
            self.func_popover.setVisible(False)

    def _toggle_trig_2nd(self):
        self._is_trig_2nd = self.trig_2nd_btn.isChecked()
        self._update_trig_button_labels()

    def _toggle_trig_hyp(self):
        self._is_trig_hyp = self.trig_hyp_btn.isChecked()
        self._update_trig_button_labels()

    def _update_trig_button_labels(self):
        for base_fn, btn in self.trig_buttons.items():
            fn_label = self._resolve_trig_name(base_fn)
            btn.setText(fn_label)

    def _resolve_trig_name(self, base_fn: str) -> str:
        # Standard: sin, cos, tan, sec, csc, cot
        # 2nd: sin⁻¹, cos⁻¹, tan⁻¹, sec⁻¹, csc⁻¹, cot⁻¹
        # hyp: sinh, cosh, tanh, sech, csch, coth
        # 2nd + hyp: sinh⁻¹, cosh⁻¹, tanh⁻¹, sech⁻¹, csch⁻¹, coth⁻¹
        is_2nd = self._is_trig_2nd
        is_hyp = self._is_trig_hyp

        name = base_fn
        if is_hyp:
            name = f"{base_fn}h"
        if is_2nd:
            name = f"{name}⁻¹"
        return name

    def _on_trig_key_clicked(self, base_fn: str):
        is_2nd = self._is_trig_2nd
        is_hyp = self._is_trig_hyp

        # Resolve function ID for engine
        fn_id = base_fn
        if is_2nd and is_hyp:
            fn_id = f"a{base_fn}h"
        elif is_2nd:
            fn_id = f"a{base_fn}"
        elif is_hyp:
            fn_id = f"{base_fn}h"

        self.unaryFunctionClicked.emit(fn_id)
        # Close popover after execution
        self.btn_trig.setChecked(False)
        self.trig_popover.setVisible(False)

    def _on_func_key_clicked(self, action: str):
        self.unaryFunctionClicked.emit(action)
        self.btn_func.setChecked(False)
        self.func_popover.setVisible(False)

    def _toggle_scientific_2nd(self):
        self._is_2nd_active = not self._is_2nd_active
        btn_2nd = self.button_map.get("2ⁿᵈ")
        if btn_2nd:
            btn_2nd.setChecked(self._is_2nd_active)

        # Update labels of keys that change with 2nd
        swaps = {
            "x²": "x³" if self._is_2nd_active else "x²",
            "²√x": "³√x" if self._is_2nd_active else "²√x",
            "10ˣ": "2ˣ" if self._is_2nd_active else "10ˣ",
            "log": "log₂" if self._is_2nd_active else "log",
            "ln": "eˣ" if self._is_2nd_active else "ln"
        }
        for orig, current in swaps.items():
            btn = self.button_map.get(orig)
            if btn:
                btn.setText(current)

    def _on_sci_2nd_variant(self, primary_fn: str, secondary_fn: str):
        fn = secondary_fn if self._is_2nd_active else primary_fn
        self.unaryFunctionClicked.emit(fn)

    # ─────────────────────────────────────────────────────────────────────────
    # PROGRAMMER MODE
    # ─────────────────────────────────────────────────────────────────────────
    def _build_programmer_grid(self, grid: QGridLayout):
        layout_map = [
            [("Lsh", "fnKey", lambda: self.operatorClicked.emit("<<")),
             ("Rsh", "fnKey", lambda: self.operatorClicked.emit(">>")),
             ("mod", "fnKey", lambda: self.operatorClicked.emit("mod")),
             ("CE", "fnKey", self.clearEntryClicked),
             ("C", "fnKey", self.clearClicked),
             ("⌫", "fnKey", self.backspaceClicked)],
            [("AND", "fnKey", lambda: self.operatorClicked.emit("AND")),
             ("OR", "fnKey", lambda: self.operatorClicked.emit("OR")),
             ("XOR", "fnKey", lambda: self.operatorClicked.emit("XOR")),
             ("NOT", "fnKey", lambda: self.unaryFunctionClicked.emit("NOT")),
             ("(", "fnKey", lambda: self.parenthesisClicked.emit("(")),
             (")", "fnKey", lambda: self.parenthesisClicked.emit(")"))],
            [("A", "fnKey", lambda: self.digitClicked.emit("A")),
             ("B", "fnKey", lambda: self.digitClicked.emit("B")),
             ("7", "numKey", lambda: self.digitClicked.emit("7")),
             ("8", "numKey", lambda: self.digitClicked.emit("8")),
             ("9", "numKey", lambda: self.digitClicked.emit("9")),
             ("÷", "opKey", lambda: self.operatorClicked.emit("÷"))],
            [("C ", "fnKey", lambda: self.digitClicked.emit("C")),
             ("D", "fnKey", lambda: self.digitClicked.emit("D")),
             ("4", "numKey", lambda: self.digitClicked.emit("4")),
             ("5", "numKey", lambda: self.digitClicked.emit("5")),
             ("6", "numKey", lambda: self.digitClicked.emit("6")),
             ("×", "opKey", lambda: self.operatorClicked.emit("×"))],
            [("E", "fnKey", lambda: self.digitClicked.emit("E")),
             ("F", "fnKey", lambda: self.digitClicked.emit("F")),
             ("1", "numKey", lambda: self.digitClicked.emit("1")),
             ("2", "numKey", lambda: self.digitClicked.emit("2")),
             ("3", "numKey", lambda: self.digitClicked.emit("3")),
             ("−", "opKey", lambda: self.operatorClicked.emit("−"))],
            [("+/-", "numKey", self.negateClicked, 2),
             ("0", "numKey", lambda: self.digitClicked.emit("0"), 2),
             ("+", "opKey", lambda: self.operatorClicked.emit("+")),
             ("=", "equalsKey", self.equalsClicked)]
        ]
        self._populate_grid(grid, layout_map)
        self._update_programmer_button_states()

    def set_radix(self, radix: str):
        radix = (radix or "DEC").upper()
        if radix not in RADIX_ORDER:
            radix = "DEC"
        self.current_radix = radix
        self._update_programmer_button_states()
        self.update_radix_values(self._radix_value)

    # ─────────────────────────────────────────────────────────────────────────
    # PROGRAMMER RADIX PANEL (HEX / DEC / OCT / BIN, like Windows Calculator)
    # ─────────────────────────────────────────────────────────────────────────
    def _build_radix_panel(self, parent_layout: QVBoxLayout):
        panel = QFrame()
        panel.setObjectName("RadixPanel")
        v = QVBoxLayout(panel)
        v.setContentsMargins(0, 0, 0, 4)
        v.setSpacing(0)
        self.radix_buttons = {}
        for r in RADIX_ORDER:
            btn = QPushButton()
            btn.setProperty("class", "radixRow")
            btn.setObjectName(f"Radix_{r}")
            btn.setCheckable(True)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(f"Switch input and display to {r}")
            # Long BIN strings must never force the window wider
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            btn.clicked.connect(lambda _=False, rr=r: self._on_radix_clicked(rr))
            v.addWidget(btn)
            self.radix_buttons[r] = btn
        parent_layout.addWidget(panel)
        self.update_radix_values(self._radix_value)

    def _on_radix_clicked(self, radix: str):
        if radix != self.current_radix:
            self.radixSelected.emit(radix)
        else:
            self.update_radix_values(self._radix_value)

    @staticmethod
    def _group_digits(text: str, size: int) -> str:
        neg = text.startswith("-")
        body = text.lstrip("-")
        groups = []
        while body:
            groups.insert(0, body[-size:])
            body = body[:-size]
        out = " ".join(groups) or "0"
        return f"-{out}" if neg else out

    def update_radix_values(self, value: int):
        """Shows the current value in every radix; highlights the active one."""
        try:
            self._radix_value = int(value)
        except (TypeError, ValueError):
            self._radix_value = 0
        for r, btn in list(self.radix_buttons.items()):
            try:
                txt = format_int_in_radix(self._radix_value, r)
                if r == "HEX":
                    txt = self._group_digits(txt, 4)
                elif r == "BIN":
                    txt = self._group_digits(txt, 4)
                elif r == "OCT":
                    txt = self._group_digits(txt, 3)
                btn.setText(f"{r}    {txt}")
                btn.setChecked(r == self.current_radix)
            except RuntimeError:
                self.radix_buttons.pop(r, None)

    def _update_programmer_button_states(self):
        if self.mode != "Programmer":
            return
        rad = self.current_radix.upper()
        hex_digits = ("A", "B", "C ", "D", "E", "F")
        oct_disallowed = ("8", "9")

        for h in hex_digits:
            btn = self.button_map.get(h)
            if btn:
                btn.setEnabled(rad == "HEX")

        for d in range(10):
            ds = str(d)
            btn = self.button_map.get(ds)
            if not btn:
                continue
            if rad == "BIN":
                btn.setEnabled(ds in ("0", "1"))
            elif rad == "OCT":
                btn.setEnabled(ds not in oct_disallowed)
            else:
                btn.setEnabled(True)
    # ─────────────────────────────────────────────────────────────────────────
    # POPULATION & FLASH EFFECT
    # ─────────────────────────────────────────────────────────────────────────
    def _populate_grid(self, grid: QGridLayout, layout_map: list):
        for r, row in enumerate(layout_map):
            col = 0
            for item in row:
                label, style_class, handler = item[0], item[1], item[2]
                col_span = item[3] if len(item) > 3 else 1
                c = col
                col += col_span
                if label == "(":
                    btn = KeypadParenButton(self)
                else:
                    btn = QPushButton(label.strip())
                    if label == "⌫":
                        btn.setText("")
                        btn.setIcon(get_themed_icon("Backspace", self._current_text_color, size=20))
                        btn.setIconSize(QSize(20, 20))
                    btn.setProperty("class", f"calcKey {style_class}")
                    btn.setObjectName(f"Key_{label.strip()}")
                    btn.setCursor(Qt.CursorShape.PointingHandCursor)
                    btn.setSizePolicy(
                        btn.sizePolicy().Policy.Expanding,
                        btn.sizePolicy().Policy.Expanding
                    )

                btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                if handler:
                    if callable(handler):
                        btn.clicked.connect(handler)

                grid.addWidget(btn, r, c, 1, col_span)
                self.button_map[label] = btn

    def update_open_parentheses_count(self, count: int):
        btn = self.button_map.get("(")
        if not btn:
            for k, b in self.button_map.items():
                if k.startswith("("):
                    btn = b
                    break
        if btn:
            if isinstance(btn, KeypadParenButton):
                btn.set_open_count(count)
            else:
                if count <= 0:
                    btn.setText("(")
                else:
                    btn.setText(f"({count}")

    def flash_button(self, label: str):
        key_alias = {
            "/": "÷",
            "*": "×",
            "-": "−",
            "+": "+",
            "Enter": "=",
            "Return": "=",
            "=": "=",
            "Backspace": "⌫",
            "!": "n!",
            "fact": "n!",
            "Escape": "C",
            "Delete": "CE",
        }
        resolved = key_alias.get(label, label)
        btn = self.button_map.get(resolved)
        if not btn and resolved.startswith("("):
            btn = self.button_map.get("(")
            if not btn:
                for k, b in self.button_map.items():
                    if k.startswith("("):
                        btn = b
                        break
        if btn:
            btn.setDown(True)
            btn.update()
            QTimer.singleShot(120, lambda b=btn: (b.setDown(False), b.update()))

    def mousePressEvent(self, event):
        if hasattr(self, "trig_popover") and self.trig_popover.isVisible():
            if not self.trig_popover.geometry().contains(event.pos()) and hasattr(self, "btn_trig") and not self.btn_trig.geometry().contains(event.pos()):
                self.btn_trig.setChecked(False)
                self.trig_popover.setVisible(False)
        if hasattr(self, "func_popover") and self.func_popover.isVisible():
            if not self.func_popover.geometry().contains(event.pos()) and hasattr(self, "btn_func") and not self.btn_func.geometry().contains(event.pos()):
                self.btn_func.setChecked(False)
                self.func_popover.setVisible(False)
        super().mousePressEvent(event)

    def _update_font_scale(self):
        """
        Scales key labels with key size so large/maximized windows don't show tiny text.
        Font sizes come from the theme stylesheet, so the scaled sizes are applied through
        this widget's own stylesheet (which wins over inherited rules), only when the
        scale bucket actually changes.
        """
        try:
            ref = self.button_map.get("=") or self.button_map.get("0")
            if ref is None:
                return
            bw, bh = ref.width(), ref.height()
        except RuntimeError:
            return
        if bw <= 0 or bh <= 0:
            return
        scale = max(1.0, min(2.2, min(bh / 53.0, bw / 86.0)))
        scale = round(scale * 10) / 10.0
        if abs(scale - self._font_scale) < 0.05 and self.styleSheet():
            return
        paren = self.button_map.get("(")
        if isinstance(paren, KeypadParenButton):
            try:
                paren.set_font_scale(scale)
            except RuntimeError:
                pass
        if scale <= 1.0:
            if self.styleSheet():
                self.setStyleSheet("")
            self._font_scale = 1.0
            return
        self._font_scale = scale
        px = lambda base: int(round(base * scale))
        self.setStyleSheet(
            f"QPushButton.calcKey {{ font-size: {px(15)}px; }}"
            f"QPushButton.numKey {{ font-size: {px(17)}px; }}"
            f"QPushButton.opKey {{ font-size: {px(17)}px; }}"
            f"QPushButton.fnKey {{ font-size: {px(13)}px; }}"
            f"QPushButton.equalsKey {{ font-size: {px(18)}px; }}"
        )
        icon_px = px(20)
        btn = self.button_map.get("⌫")
        if btn:
            try:
                btn.setIconSize(QSize(icon_px, icon_px))
            except RuntimeError:
                pass

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self._update_font_scale)
        if hasattr(self, "btn_trig") and hasattr(self, "trig_popover") and self.trig_popover.isVisible():
            btn_pos = self.btn_trig.pos()
            w = 232
            x = max(4, min(btn_pos.x(), self.width() - w - 4))
            self.trig_popover.move(x, btn_pos.y() + self.btn_trig.height() + 4)
        if hasattr(self, "btn_func") and hasattr(self, "func_popover") and self.func_popover.isVisible():
            btn_pos = self.btn_func.pos()
            w = 176
            x = max(4, min(btn_pos.x(), self.width() - w - 4))
            self.func_popover.move(x, btn_pos.y() + self.btn_func.height() + 4)
