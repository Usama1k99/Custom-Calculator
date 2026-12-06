"""
Main Application Window for Custom-Calculator.
Replicates Windows Calculator UI/UX:
- Seamless acrylic glass blur effect via Windows DWM
- Custom title bar with amber/green/red hover highlights (Min/Max/Close)
- Flyout sidebar overlay (slides OVER calculator without squishing buttons)
- Single hamburger menu button
- Blinking clickable writing cursor in primary display
- Complete settings persistence (theme, mode, window size, always-on-top)
- Robust hardware Numpad event handling
"""

import os
from pathlib import Path
import sys
from PyQt6.QtCore import Qt, QPoint, QSize, QTimer, QEvent, QMargins
from PyQt6.QtGui import QIcon, QKeyEvent, QMouseEvent, QCursor
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QFrame, QLabel, QPushButton, QStackedWidget, QApplication,
    QSizePolicy, QLineEdit, QAbstractSpinBox, QTextEdit, QPlainTextEdit, QComboBox
)
from src.core.config import ConfigManager
from src.core.engine import MathEngine, AngleMode
from src.core.state import CalculatorState
from src.core.updater import (
    VersionCheckWorker, VERSION_STATUS_DEPRECATED,
    VERSION_STATUS_NOT_RECOMMENDED, VERSION_STATUS_FUNCTIONAL,
    is_connected_to_internet
)
from src.database.history_db import HistoryDB
from src.ui.theme_manager import ThemeManager
from src.ui.title_bar import CustomTitleBar
from src.ui.native_window import (
    apply_native_window_frame, get_maximized_overhang, set_window_blur,
    HTMAXBUTTON, HTCLIENT, HTCAPTION,
    HTLEFT, HTRIGHT, HTTOP, HTBOTTOM,
    HTTOPLEFT, HTTOPRIGHT, HTBOTTOMLEFT, HTBOTTOMRIGHT
)
from src.ui.display_widget import DualTierDisplay
from src.ui.keypad_widget import KeypadWidget
from src.ui.sidebar_drawer import NavigationSidebar
from src.ui.converter_view import ConverterView
from src.ui.date_calc_view import DateCalcView
from src.ui.graphing_view import GraphingView
from src.ui.history_drawer import HistoryDrawer
from src.ui.theme_dialog import ThemeDialog
from src.ui.update_dialog import UpdatePromptDialog, DeprecatedUpdateDialog
from src.ui.mode_icons import get_themed_icon
from src.core.crash_reporter import (
    register_context_provider, unregister_context_provider, record_breadcrumb
)
from src.core.input_validator import is_char_allowed, sanitize_leading_zeros


class MainWindow(QMainWindow):
    def __init__(self, check_updates: bool = True):
        super().__init__()

        # ─── 1. FRAMELESS WINDOW & TRANSLUCENCY SETUP ────────────────
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._history_auto_expanded_delta = 0

        # Load Configuration
        self.config = ConfigManager()
        saved_theme = self.config.get("theme_id", "dark_monokai")
        saved_mode = self.config.get("mode", "Standard")
        w = self.config.get("window_width", 360)
        h = self.config.get("window_height", 580)
        always_on_top = self.config.get("always_on_top", False)

        self.resize(w, h)
        self.setMinimumSize(320, 520)

        if always_on_top:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        # Set Window Icon (Prefer multi-resolution ICO for native Windows taskbar & alt-tab; fallback to SVG)
        base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent))
        icon_ico = base_dir / "assets" / "icons" / "app_icon.ico"
        if not icon_ico.exists():
            icon_ico = Path("assets") / "icons" / "app_icon.ico"
        icon_svg = base_dir / "assets" / "icons" / "app_icon.svg"
        if not icon_svg.exists():
            icon_svg = Path("assets") / "icons" / "app_icon.svg"

        if icon_ico.exists():
            self.setWindowIcon(QIcon(str(icon_ico)))
        elif icon_svg.exists():
            self.setWindowIcon(QIcon(str(icon_svg)))

        # ─── 2. LOGIC INITIALIZATION ─────────────────────────────────
        self.engine = MathEngine()
        self.db = HistoryDB()
        self.theme_mgr = ThemeManager(initial_theme_id=saved_theme)
        self.state = CalculatorState(self.engine, self.db, self._on_calculator_state_changed)

        self._init_ui()
        self._switch_mode(saved_mode, save_config=False)
        register_context_provider(self._get_crash_context)
        record_breadcrumb("Lifecycle", f"MainWindow initialized with theme '{saved_theme}', mode '{saved_mode}'")
        is_testing = "unittest" in sys.modules or "pytest" in sys.modules or bool(os.environ.get("PYTEST_CURRENT_TEST"))
        if is_testing:
            check_updates = False
        if check_updates:
            QTimer.singleShot(1000, self._start_version_check)

    def _init_ui(self):
        # Master root container holding TitleBar + Central Body
        self.root_container = QWidget(self)
        self.root_container.setObjectName("CentralWidget")
        self.root_container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.root_container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCentralWidget(self.root_container)

        self.master_layout = QVBoxLayout(self.root_container)
        self.master_layout.setContentsMargins(0, 0, 0, 0)
        self.master_layout.setSpacing(0)

        # 1. Custom Title Bar with Yellow/Green/Red Window Controls
        self.title_bar = CustomTitleBar(self, title="Calculator")
        self.master_layout.addWidget(self.title_bar)
        self.btn_minimize = self.title_bar.btn_minimize
        self.btn_maximize = self.title_bar.btn_maximize
        self.btn_close = self.title_bar.btn_close

        # 2. Main Content Widget (Calculator + Overlays)
        self.content_widget = QWidget()
        self.content_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.master_layout.addWidget(self.content_widget, stretch=1)

        # Content Horizontal Layout: Main Area (left) + History Drawer (right)
        self.content_layout = QHBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(0)

        # Center Calculator Container
        self.center_container = QWidget()
        self.center_container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        center_layout = QVBoxLayout(self.center_container)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.setSpacing(0)

        # ─── WINDOWS CALC HEADER BAR ─────────────────────────────────
        header_frame = QFrame()
        header_frame.setObjectName("HeaderBar")
        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(4, 2, 4, 2)
        header_layout.setSpacing(2)

        self.hamburger_btn = QPushButton()
        self.hamburger_btn.setObjectName("HamburgerBtn")
        self.hamburger_btn.setFixedSize(36, 32)
        self.hamburger_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hamburger_btn.setToolTip("Open Navigation Menu")
        self.hamburger_btn.clicked.connect(self._toggle_sidebar)
        header_layout.addWidget(self.hamburger_btn)

        self.mode_title = QLabel("Standard")
        self.mode_title.setObjectName("ModeTitle")
        header_layout.addWidget(self.mode_title)

        header_layout.addStretch()

        # Always-on-top button
        self.pin_btn = QPushButton("◳")
        self.pin_btn.setProperty("class", "iconHeaderBtn")
        self.pin_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pin_btn.setCheckable(True)
        self.pin_btn.setChecked(self.config.get("always_on_top", False))
        self.pin_btn.setToolTip("Keep on top")
        self.pin_btn.clicked.connect(self._toggle_always_on_top)
        header_layout.addWidget(self.pin_btn)

        # History button
        self.history_btn = QPushButton("◷")
        self.history_btn.setProperty("class", "iconHeaderBtn")
        self.history_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.history_btn.setToolTip("History (Ctrl+H)")
        self.history_btn.clicked.connect(self._toggle_history_drawer)
        header_layout.addWidget(self.history_btn)

        center_layout.addWidget(header_frame)

        # ─── STACKED VIEWS (CALCULATOR, CONVERTER, PLACEHOLDERS) ────
        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        # Page 0: Calculator Keypad & Display
        self.calc_page = QWidget()
        self.calc_page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        calc_page_layout = QVBoxLayout(self.calc_page)
        calc_page_layout.setContentsMargins(0, 0, 0, 0)
        calc_page_layout.setSpacing(0)

        # 3-Tier Display with Blinking Writing Cursor
        self.display = DualTierDisplay(self)
        self.display.expressionClicked.connect(self.state.restore_expression)
        self.display.userTyped.connect(self._on_user_typed_in_display)
        self.display.operatorClicked.connect(self.state.input_operator)
        self.display.equalsClicked.connect(self._on_equals_clicked)
        self.display.clearClicked.connect(self.state.clear_all)
        self.display.clearEntryClicked.connect(self.state.clear_entry)
        self.display.unaryClicked.connect(self._on_display_unary_clicked)
        self.display.parenthesisClicked.connect(self._on_display_parenthesis_clicked)
        calc_page_layout.addWidget(self.display)

        # Memory Bar (MC, MR, M+, M-, MS)
        self.mem_bar = QFrame()
        self.mem_bar.setObjectName("MemoryBar")
        mem_layout = QHBoxLayout(self.mem_bar)
        mem_layout.setContentsMargins(8, 0, 8, 4)
        mem_layout.setSpacing(2)

        mem_buttons = [
            ("MC", self._memory_clear),
            ("MR", self._memory_recall),
            ("M+", self._memory_add),
            ("M-", self._memory_sub),
            ("MS", self._memory_store)
        ]
        self.mem_widgets = {}
        for label, handler in mem_buttons:
            btn = QPushButton(label)
            btn.setProperty("class", "memBtn")
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.clicked.connect(handler)
            mem_layout.addWidget(btn)
            self.mem_widgets[label] = btn

        self._update_memory_buttons()
        calc_page_layout.addWidget(self.mem_bar)

        # Keypad (Windows 4x6 Layout with 2px tight spacing)
        self.keypad = KeypadWidget(mode="Standard", parent=self)
        self.keypad.digitClicked.connect(self.state.input_digit)
        self.keypad.operatorClicked.connect(self.state.input_operator)
        self.keypad.unaryFunctionClicked.connect(self.state.input_unary_operation)
        self.keypad.equalsClicked.connect(self._on_equals_clicked)
        self.keypad.clearClicked.connect(self.state.clear_all)
        self.keypad.clearEntryClicked.connect(self.state.clear_entry)
        self.keypad.backspaceClicked.connect(self.state.backspace)
        self.keypad.negateClicked.connect(self.state.negate)
        self.keypad.percentageClicked.connect(self.state.input_percentage)
        self.keypad.parenthesisClicked.connect(self.state.input_parenthesis)
        self.keypad.angleModeToggled.connect(self._on_angle_mode_toggled)
        self.keypad.feToggled.connect(self._on_fe_toggled)
        self.keypad.radixSelected.connect(self.set_radix)
        saved_radix = str(self.config.get("programmer_radix", "DEC") or "DEC").upper()
        if saved_radix not in ("HEX", "DEC", "OCT", "BIN"):
            saved_radix = "DEC"
        self.keypad.current_radix = saved_radix
        self.state.radix = saved_radix

        calc_page_layout.addWidget(self.keypad, stretch=1)
        self.stack.addWidget(self.calc_page)

        # Page 1: Unit & Currency Converter View
        self.converter_page = ConverterView(category=self.config.get("converter_category", "Length"), parent=self)
        self.stack.addWidget(self.converter_page)

        # Page 2: Date Calculation View
        self.date_calc_page = DateCalcView(parent=self)
        self.stack.addWidget(self.date_calc_page)

        # Page 3: Graphing Mode View
        self.graphing_page = GraphingView(parent=self)
        self.stack.addWidget(self.graphing_page)

        center_layout.addWidget(self.stack, stretch=1)
        self.content_layout.addWidget(self.center_container, stretch=1)

        # ─── RIGHT: HISTORY DRAWER (COLLAPSIBLE SIDE PANEL) ──────────
        self.history_drawer = HistoryDrawer(self.db, self)
        self.history_drawer.expressionSelected.connect(self._on_history_expression_selected)
        self.history_drawer.closeRequested.connect(self._toggle_history_drawer)
        self.history_drawer.setVisible(self.config.get("history_open", False))
        self.content_layout.addWidget(self.history_drawer)

        # ─── FLYOUT OVERLAY: NAVIGATION SIDEBAR & SCRIM ──────────────
        # Scrim / Backdrop covers the calculator when sidebar opens; clicking it closes the sidebar
        self.scrim = QWidget(self.content_widget)
        self.scrim.setStyleSheet("background-color: rgba(0, 0, 0, 0.45);")
        self.scrim.setVisible(False)
        self.scrim.mousePressEvent = lambda e: self._toggle_sidebar()

        # Sidebar Drawer overlays on top of the UI without pushing or resizing buttons!
        self.sidebar = NavigationSidebar(current_mode=self.config.get("mode", "Standard"), parent=self.content_widget)
        self.sidebar.modeSelected.connect(self._on_sidebar_mode_selected)
        self.sidebar.themeSettingsRequested.connect(self._open_theme_dialog)
        self.sidebar.closeRequested.connect(self._toggle_sidebar)
        self.sidebar.setVisible(False)

        # Global event filter to ensure Enter/Return/Equals reliably evaluates and flashes equals button
        app_inst = QApplication.instance()
        if app_inst:
            app_inst.installEventFilter(self)

    def _is_window_maximized(self) -> bool:
        """Qt state OR native Win32 zoom state (Aero Snap can maximize without Qt knowing yet)."""
        is_max = self.isMaximized()
        if sys.platform == "win32" and not is_max and getattr(self, "_win32_setup_done", False):
            try:
                import ctypes
                is_max = bool(ctypes.windll.user32.IsZoomed(ctypes.c_void_p(int(self.winId()))))
            except Exception:
                pass
        return is_max

    def _sync_window_chrome(self):
        """
        Keeps native window chrome consistent with the maximize state:
        - Maximized: Windows parks an invisible ~8px resize border off-screen. The client
          area intentionally covers it (see native_window WM_NCCALCSIZE), so pad the
          content with transparent margins to keep it exactly inside the work area.
        - Blur-behind is enabled only while transparency is on and the window is restored
          (maximized windows are drawn opaque, and blur must not bleed into the overhang).
        - Maximized windows use square, opaque, borderless styling from the current theme.
        """
        if not getattr(self, "_win32_setup_done", False):
            return
        is_max = self._is_window_maximized()

        margins = QMargins(0, 0, 0, 0)
        if sys.platform == "win32" and is_max:
            try:
                l, t, r, b = get_maximized_overhang(int(self.winId()))
                dpr = self.devicePixelRatioF() or 1.0
                margins = QMargins(*(int(round(v / dpr)) for v in (l, t, r, b)))
            except Exception:
                pass
        if self.contentsMargins() != margins:
            self.setContentsMargins(margins)

        want_blur = bool(self.config.get("transparency_enabled", True)) and not is_max
        if sys.platform == "win32" and want_blur != getattr(self, "_blur_active", None):
            try:
                set_window_blur(int(self.winId()), want_blur)
            except Exception:
                pass
            self._blur_active = want_blur

        if hasattr(self, "root_container") and self.root_container:
            if is_max:
                bg_window = self.theme_mgr.current_tokens.get("bg_base", "#202020")
                style = f"QWidget#CentralWidget {{ background-color: {bg_window}; border-radius: 0px; border: none; }}"
            else:
                style = ""
            if self.root_container.styleSheet() != style:
                self.root_container.setStyleSheet(style)
                self.root_container.update()

    def _on_equals_clicked(self):
        self.state.evaluate()
        self.keypad.flash_button("=")

    def _is_calculator_key_target(self, watched) -> bool:
        """
        True only for key events aimed at THIS window's calculator surface. The application-wide
        filter must not hijack Enter / '=' typed into other inputs (history search, theme
        dialog fields, combo boxes) or into other windows and dialogs.
        """
        if not isinstance(watched, QWidget):
            return False
        try:
            if watched.window() is not self:
                return False
        except RuntimeError:
            return False
        text_inputs = (QLineEdit, QAbstractSpinBox, QTextEdit, QPlainTextEdit, QComboBox)
        if isinstance(watched, text_inputs) and watched is not getattr(self.display, "primary_display", None):
            return False
        return True

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress:
            key = event.key()
            text = event.text()
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Equal) or text == "=":
                if (hasattr(self, "stack") and hasattr(self, "calc_page")
                        and self.stack.currentWidget() == self.calc_page
                        and self._is_calculator_key_target(watched)):
                    self._on_equals_clicked()
                    return True
        return super().eventFilter(watched, event)

    def _on_user_typed_in_display(self, text: str):
        sanitized = sanitize_leading_zeros(text, self.state.mode)
        self.state.active_token = sanitized
        self.state.is_evaluated = False
        self.state._notify()

    def _on_display_unary_clicked(self, func_name: str):
        self.state.input_unary_operation(func_name)
        if func_name == "fact":
            self.keypad.flash_button("n!")
        else:
            self.keypad.flash_button(func_name)

    def _on_display_parenthesis_clicked(self, paren: str):
        self.state.input_parenthesis(paren)
        self.keypad.flash_button(paren)

    def _on_calculator_state_changed(self, is_evaluated: bool, expression_trail: str, active_token: str, live_preview: str):
        if is_evaluated:
            self.display.set_evaluated_state(expression_trail, active_token)
            if self.history_drawer.isVisible():
                self.history_drawer.refresh_history()
        else:
            self.display.set_drafting_state(expression_trail, active_token, live_preview)

        # Sync open parentheses count on the keypad button
        count = getattr(self.state, "open_parentheses_count", 0)
        self.keypad.update_open_parentheses_count(count)

        # Programmer radix panel mirrors the displayed value in HEX / DEC / OCT / BIN
        if self.state.mode == "Programmer" and not self.state.has_error:
            val = self.state.current_value()
            if val is not None:
                try:
                    self.keypad.update_radix_values(int(val))
                except (ValueError, OverflowError):
                    pass

    def _toggle_sidebar(self):
        is_visible = not self.sidebar.isVisible()
        if is_visible:
            # Position flyout overlay over content without pushing layout
            cw = self.content_widget.width()
            ch = self.content_widget.height()
            self.scrim.setGeometry(0, 0, cw, ch)
            self.scrim.setVisible(True)
            self.scrim.raise_()

            self.sidebar.setGeometry(0, 0, min(260, int(cw * 0.85)), ch)
            self.sidebar.setVisible(True)
            self.sidebar.raise_()

            # Hide main header hamburger so only ONE hamburger button exists
            self.hamburger_btn.setVisible(False)
        else:
            self.sidebar.setVisible(False)
            self.scrim.setVisible(False)
            self.hamburger_btn.setVisible(True)

    def _on_sidebar_mode_selected(self, mode: str):
        self._toggle_sidebar()
        self._switch_mode(mode)

    def _switch_mode(self, mode: str, save_config: bool = True):
        record_breadcrumb("Navigation", f"Switched mode to '{mode}'")
        self.mode_title.setText(mode)
        prev_mode = self.state.mode
        self.state.mode = mode
        if (prev_mode == "Programmer") != (mode == "Programmer"):
            # Integer radix values and decimal values are not interchangeable: start clean
            self.state.clear_all()
        self.sidebar.set_current_mode(mode)

        if mode in ("Standard", "Scientific", "Programmer"):
            radix = getattr(self.keypad, "current_radix", "HEX" if mode == "Programmer" else "DEC")
            self.display.set_mode(mode, radix)
            self.state.radix = radix
            self.stack.setCurrentIndex(0)
            self.keypad.set_mode(mode)
            self.keypad.update_open_parentheses_count(getattr(self.state, "open_parentheses_count", 0))
            if mode == "Scientific":
                self.keypad.set_angle_mode_text(self.engine.angle_mode)
            self.keypad.update_theme_icons(self.theme_mgr.current_tokens.get("text_primary", "#FFFFFF"))
            self.display.setVisible(True)
            self.mem_bar.setVisible(mode != "Programmer")
            self.history_btn.setVisible(True)
        elif mode == "Date Calculation":
            self.stack.setCurrentIndex(2)
            self.display.setVisible(False)
            self.mem_bar.setVisible(False)
            self.history_btn.setVisible(False)
            if self.history_drawer.isVisible():
                self.history_drawer.setVisible(False)
                self._history_auto_expanded_delta = 0
        elif mode == "Graphing":
            self.stack.setCurrentIndex(3)
            self.display.setVisible(False)
            self.mem_bar.setVisible(False)
            self.history_btn.setVisible(False)
            if self.history_drawer.isVisible():
                self.history_drawer.setVisible(False)
                self._history_auto_expanded_delta = 0
        else:
            # 12 Unit Converters
            self.stack.setCurrentIndex(1)
            self.display.setVisible(False)
            self.mem_bar.setVisible(False)
            self.converter_page.set_category(mode)
            self.history_btn.setVisible(False)
            if self.history_drawer.isVisible():
                self.history_drawer.setVisible(False)
                self._history_auto_expanded_delta = 0

        if save_config:
            self.config.set("mode", mode)

        # Set minimum width per mode (for calculation modes, enforce ergonomic min width)
        calc_min_widths = {
            "Standard": 340,
            "Scientific": 430,
            "Programmer": 380,
            "Date Calculation": 360,
            "Graphing": 460,
        }
        base_min_w = calc_min_widths.get(mode, 320)
        h_open = hasattr(self, "history_drawer") and self.history_drawer.isVisible()
        h_w = self.history_drawer.width() if h_open else 0
        total_min_w = base_min_w + h_w
        self.setMinimumWidth(total_min_w)
        is_max = self.isMaximized()
        if sys.platform == "win32":
            try:
                import ctypes
                hwnd = int(self.winId())
                is_max = is_max or bool(ctypes.windll.user32.IsZoomed(ctypes.c_void_p(hwnd)))
            except Exception:
                pass
        if not is_max and self.width() < total_min_w:
            self.resize(total_min_w, self.height())

    def set_radix(self, radix: str):
        radix = (radix or "DEC").upper()
        if radix not in ("HEX", "DEC", "OCT", "BIN"):
            return
        # Convert numbers already on screen into the new radix before switching input rules
        self.state.set_radix(radix)
        if hasattr(self, "keypad"):
            self.keypad.set_radix(radix)
        if hasattr(self, "display"):
            self.display.set_mode(self.state.mode, radix)
        self.state.radix = radix
        self.config.set("programmer_radix", radix)

    def _toggle_history_drawer(self):
        is_visible = not self.history_drawer.isVisible()
        calc_min_widths = {
            "Standard": 340,
            "Scientific": 430,
            "Programmer": 380,
            "Date Calculation": 360,
            "Graphing": 460,
        }
        mode_min_w = calc_min_widths.get(self.state.mode, 340)
        h_w = self.history_drawer.width() or 290
        is_max = self.isMaximized()
        if sys.platform == "win32":
            try:
                import ctypes
                hwnd = int(self.winId())
                is_max = is_max or bool(ctypes.windll.user32.IsZoomed(ctypes.c_void_p(hwnd)))
            except Exception:
                pass

        if is_visible:
            # Check if there is already more than enough width (only resize if NOT maximized)
            if not is_max:
                if self.width() < mode_min_w + h_w:
                    delta = (mode_min_w + h_w) - self.width()
                    new_w = self.width() + delta
                    self.setMinimumWidth(mode_min_w + h_w)
                    self.resize(new_w, self.height())
                    self._history_auto_expanded_delta = delta
                else:
                    self.setMinimumWidth(mode_min_w + h_w)
                    self._history_auto_expanded_delta = 0
            else:
                self.setMinimumWidth(mode_min_w + h_w)
                self._history_auto_expanded_delta = 0

            self.history_drawer.setVisible(True)
            self.history_drawer.refresh_history()
        else:
            self.history_drawer.setVisible(False)
            self.history_drawer.clear_rendered_cards()
            # CRITICAL: setMinimumWidth BEFORE resize so Qt does not clamp new_w to (mode_min_w + h_w)
            self.setMinimumWidth(mode_min_w)

            delta = getattr(self, "_history_auto_expanded_delta", 0)
            if not is_max:
                if delta > 0:
                    new_w = max(mode_min_w, self.width() - delta)
                    self.resize(new_w, self.height())
            else:
                # If closed while maximized, adjust Win32 rcNormalPosition so restored state shrinks back
                if delta > 0 and sys.platform == "win32":
                    try:
                        from src.ui.native_window import WINDOWPLACEMENT
                        import ctypes
                        hwnd = int(self.winId())
                        wp = WINDOWPLACEMENT()
                        wp.length = ctypes.sizeof(WINDOWPLACEMENT)
                        if ctypes.windll.user32.GetWindowPlacement(ctypes.c_void_p(hwnd), ctypes.byref(wp)):
                            wp.rcNormalPosition.right = max(
                                wp.rcNormalPosition.left + mode_min_w,
                                wp.rcNormalPosition.right - delta
                            )
                            ctypes.windll.user32.SetWindowPlacement(ctypes.c_void_p(hwnd), ctypes.byref(wp))
                    except Exception:
                        pass
            self._history_auto_expanded_delta = 0

        self.config.set("history_open", is_visible)

    def _toggle_always_on_top(self):
        is_pinned = self.pin_btn.isChecked()
        self.config.set("always_on_top", is_pinned)

        if sys.platform == "win32":
            try:
                import ctypes
                hwnd = int(self.winId())
                HWND_TOPMOST = -1
                HWND_NOTOPMOST = -2
                SWP_NOMOVE = 0x0002
                SWP_NOSIZE = 0x0001
                SWP_NOACTIVATE = 0x0010
                res = ctypes.windll.user32.SetWindowPos(
                    ctypes.c_void_p(hwnd),
                    ctypes.c_void_p(HWND_TOPMOST if is_pinned else HWND_NOTOPMOST),
                    0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
                )
                if res:
                    return
            except Exception:
                pass

        # Non-Win32 fallback
        is_max = self.isMaximized()
        pos = self.pos()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, is_pinned)
        if is_max:
            self.showMaximized()
        else:
            self.show()
            self.move(pos)

    def _on_history_expression_selected(self, expr: str):
        self.state.restore_expression(expr)

    def _open_theme_dialog(self, initial_tab: int = 0):
        if self.sidebar.isVisible():
            self._toggle_sidebar()
        dlg = ThemeDialog(self.theme_mgr, config=self.config, parent=self, initial_tab=initial_tab)
        dlg.themeApplied.connect(self._on_theme_updated)
        dlg.exec()

    def _on_theme_updated(self):
        self._apply_theme()

    def _apply_theme(self):
        transparency_enabled = self.config.get("transparency_enabled", True)
        window_transparency = self.config.get("window_transparency", 15)

        qss = self.theme_mgr.generate_qss(
            transparency_enabled=transparency_enabled,
            window_transparency=window_transparency
        )
        self.setStyleSheet(qss)
        tokens = self.theme_mgr.current_tokens
        # Dynamically recolor vector icons (Backspace, Navigation modes & converters)
        text_color = tokens.get("text_primary", "#FFFFFF")
        accent_color = tokens.get("accent_primary", "#F92672")
        if hasattr(self, "hamburger_btn"):
            self.hamburger_btn.setIcon(get_themed_icon("Hamburger", text_color, size=20))
            self.hamburger_btn.setIconSize(QSize(20, 20))
        if hasattr(self, "keypad"):
            self.keypad.update_theme_icons(text_color)
        if hasattr(self, "sidebar"):
            self.sidebar.update_theme_icons(text_color, accent_color)
        if hasattr(self, "history_drawer"):
            self.history_drawer.update_theme_icons(text_color)
        if hasattr(self, "graphing_page"):
            self.graphing_page.set_theme_tokens(tokens)
        if hasattr(self, "converter_page") and hasattr(self.converter_page, "update_theme_icons"):
            self.converter_page.update_theme_icons(text_color)
        if hasattr(self, "title_bar") and hasattr(self.title_bar, "update_theme_icons"):
            self.title_bar.update_theme_icons(text_color)

        self._apply_window_opacity()
        self._sync_window_chrome()
        self.update()

    def _apply_window_opacity(self):
        """
        Applies window opacity. The central body is rendered with subtle RGBA translucency
        via WA_TranslucentBackground while keeping NavSidebar 100% solid and opaque.
        """
        self.setWindowOpacity(1.0)

    def _on_angle_mode_toggled(self, new_mode: str):
        self.engine.set_angle_mode(new_mode)
        self.config.set("angle_mode", new_mode)

    def _on_fe_toggled(self, fe_active: bool):
        self.engine.scientific_notation = fe_active
        self.state._notify()

    # ─── MEMORY OPERATIONS ───────────────────────────────────────────
    # Memory keys act on the number currently SHOWN (typed or computed), like Windows Calculator
    def _memory_clear(self):
        self.state.memory_clear()
        self._update_memory_buttons()

    def _memory_recall(self):
        self.state.memory_recall()

    def _memory_add(self):
        self.state.memory_add(1)
        self._update_memory_buttons()

    def _memory_sub(self):
        self.state.memory_add(-1)
        self._update_memory_buttons()

    def _memory_store(self):
        self.state.memory_store()
        self._update_memory_buttons()

    def _update_memory_buttons(self):
        has_mem = bool(getattr(self.state, "memory_has_value", False))
        self.mem_widgets["MC"].setEnabled(has_mem)
        self.mem_widgets["MR"].setEnabled(has_mem)

    # ─── HARDWARE NUMPAD & KEYBOARD INTERCEPTION ─────────────────────
    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        modifiers = event.modifiers()
        text = event.text()

        # Keyboard shortcuts
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            if key == Qt.Key.Key_H:
                self._toggle_history_drawer()
                return
            elif key == Qt.Key.Key_M:
                self._toggle_sidebar()
                return
            elif key == Qt.Key.Key_T:
                self._open_theme_dialog()
                return
            elif key == Qt.Key.Key_C:
                self.display.copy_to_clipboard()
                return

        # Keys typed while a converter / date / graph page is shown must never edit the hidden
        # calculator expression: hand them to the active page (or ignore them).
        current_page = self.stack.currentWidget() if hasattr(self, "stack") else None
        if current_page is not None and current_page is not getattr(self, "calc_page", None):
            handler = getattr(current_page, "handle_key_press", None)
            if callable(handler) and handler(event):
                return
            super().keyPressEvent(event)
            return

        # 1. Factorial (!) in Scientific mode (Num Row Shift+1 or Key_Exclam)
        if key == Qt.Key.Key_Exclam or text == "!":
            if self.state.mode == "Scientific":
                self.state.input_unary_operation("fact")
                self.keypad.flash_button("n!")
                return

        # 2. Parentheses (Num Row Shift+9, Shift+0 or Key_ParenLeft / Key_ParenRight)
        if key == Qt.Key.Key_ParenLeft or text == "(":
            if self.state.mode in ("Scientific", "Programmer"):
                self.state.input_parenthesis("(")
                self.keypad.flash_button("(")
            return
        elif key == Qt.Key.Key_ParenRight or text == ")":
            if self.state.mode in ("Scientific", "Programmer"):
                self.state.input_parenthesis(")")
                self.keypad.flash_button(")")
            return

        # 3. Arithmetic Operators: Multiply, Add, Percentage, Subtract, Divide
        # Multiplication (Numpad * or Num Row Shift+8)
        if key == Qt.Key.Key_Asterisk or text in ("*", "×"):
            self.state.input_operator("×")
            self.keypad.flash_button("×")
            return
        # Addition (Numpad + or Num Row Shift+=)
        elif key == Qt.Key.Key_Plus or text == "+":
            self.state.input_operator("+")
            self.keypad.flash_button("+")
            return
        # Percentage (Num Row Shift+5); in Programmer mode '%' is the modulo operator
        elif key == Qt.Key.Key_Percent or text == "%":
            if self.state.mode == "Programmer":
                self.state.input_operator("mod")
                self.keypad.flash_button("mod")
            else:
                self.state.input_percentage()
                self.keypad.flash_button("%")
            return
        # Subtraction (Numpad - or Num Row -)
        elif (key == Qt.Key.Key_Minus or text in ("-", "−")) and not (modifiers & Qt.KeyboardModifier.ShiftModifier):
            self.state.input_operator("−")
            self.keypad.flash_button("−")
            return
        # Division (Numpad / or Num Row /)
        elif (key == Qt.Key.Key_Slash or text in ("/", "÷")) and not (modifiers & Qt.KeyboardModifier.ShiftModifier):
            self.state.input_operator("÷")
            self.keypad.flash_button("÷")
            return

        # 4. Exponentiation / XOR (Num Row Shift+6)
        if key == Qt.Key.Key_AsciiCircum or text == "^":
            if self.state.mode == "Scientific":
                self.state.input_operator("^")
            elif self.state.mode == "Programmer":
                self.state.input_operator("XOR")
                self.keypad.flash_button("XOR")
            return

        # 5. Bitwise operations in Programmer mode
        if self.state.mode == "Programmer":
            if key == Qt.Key.Key_Ampersand or text == "&":
                self.state.input_operator("AND")
                self.keypad.flash_button("AND")
                return
            elif key == Qt.Key.Key_Bar or text == "|":
                self.state.input_operator("OR")
                self.keypad.flash_button("OR")
                return
            elif key == Qt.Key.Key_AsciiTilde or text == "~":
                self.state.input_unary_operation("NOT")
                self.keypad.flash_button("NOT")
                return

        # 6. Evaluation (=, Enter, Return)
        if key in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Equal) or text == "=":
            self._on_equals_clicked()
            return

        # 7. Decimal Point (Numpad . or Num Row .)
        if (key in (Qt.Key.Key_Period, Qt.Key.Key_Comma) or text in (".", ",")) and not (modifiers & Qt.KeyboardModifier.ShiftModifier):
            if self.state.mode != "Programmer":
                self.state.input_digit(".")
                self.keypad.flash_button(".")
            return

        # 8. Digits 0-9 (Both Numpad and Num Row)
        if (text and text.isdigit()) or (Qt.Key.Key_0 <= key <= Qt.Key.Key_9 and not (modifiers & Qt.KeyboardModifier.ShiftModifier)):
            digit = text if (text and text.isdigit()) else chr(ord('0') + (key - Qt.Key.Key_0))
            self.state.input_digit(digit)
            self.keypad.flash_button(digit)
            return

        # 9. Hex digits in Programmer Mode (A-F)
        if self.state.mode == "Programmer":
            if Qt.Key.Key_A <= key <= Qt.Key.Key_F or (text and text.upper() in "ABCDEF"):
                char = text.upper() if (text and text.upper() in "ABCDEF") else chr(ord('A') + (key - Qt.Key.Key_A))
                self.state.input_digit(char)
                self.keypad.flash_button("C " if char == "C" else char)
                return

        # 10. Controls (Backspace, Clear, Clear Entry)
        if key == Qt.Key.Key_Backspace:
            self.state.backspace()
            self.keypad.flash_button("⌫")
            return
        elif key == Qt.Key.Key_Escape:
            self.state.clear_all()
            self.keypad.flash_button("C")
            return
        elif key == Qt.Key.Key_Delete:
            self.state.clear_entry()
            self.keypad.flash_button("CE")
            return

        super().keyPressEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            if self.isMinimized():
                return

            is_max = self._is_window_maximized()

            if hasattr(self, "title_bar"):
                if hasattr(self.title_bar, "update_maximize_state"):
                    self.title_bar.update_maximize_state(is_max)
                else:
                    self.title_bar.btn_maximize.setToolTip("Restore" if is_max else "Maximize")
            if hasattr(self, "master_layout"):
                self.master_layout.setContentsMargins(0, 0, 0, 0)

            # Synchronize native frame and styling
            if sys.platform == "win32":
                try:
                    hwnd = int(self.winId())
                    from src.ui.native_window import set_window_corner_preference
                    set_window_corner_preference(hwnd, is_max)
                except Exception:
                    pass

            self._sync_window_chrome()
            self.update()

    def moveEvent(self, event):
        super().moveEvent(event)
        # Maximized windows moved across monitors (Win+Shift+Arrow) get a new overhang
        if self._is_window_maximized():
            self._sync_window_chrome()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = self.width()
        h = self.height()
        is_max = self._is_window_maximized()
        self._sync_window_chrome()
        if not is_max:
            self.config.set("window_width", w, auto_save=False)
            self.config.set("window_height", h, auto_save=False)
        # Update flyout overlay geometry if visible
        if hasattr(self, "sidebar") and self.sidebar.isVisible():
            cw = self.content_widget.width()
            ch = self.content_widget.height()
            self.scrim.setGeometry(0, 0, cw, ch)
            self.sidebar.setGeometry(0, 0, min(260, int(cw * 0.85)), ch)

    def _force_layout_update(self):
        """Compatibility stub; Qt layouts update natively without geometry overrides."""
        self.update()

    def closeEvent(self, event):
        record_breadcrumb("Lifecycle", "MainWindow closeEvent triggered")
        unregister_context_provider(self._get_crash_context)
        is_max = self.isMaximized()
        if sys.platform == "win32":
            try:
                import ctypes
                hwnd = int(self.winId())
                is_max = is_max or bool(ctypes.windll.user32.IsZoomed(ctypes.c_void_p(hwnd)))
            except Exception:
                pass
        if not is_max:
            self.config.set("window_width", self.width(), auto_save=False)
            self.config.set("window_height", self.height(), auto_save=True)
        else:
            self.config.save()
        if hasattr(self, "version_worker") and self.version_worker:
            try:
                self.version_worker.checkCompleted.disconnect()
            except Exception:
                pass
            if self.version_worker.isRunning():
                self.version_worker.requestInterruption()
                self.version_worker.quit()
                self.version_worker.wait(50)
        if hasattr(self, "_native_event_filter") and self._native_event_filter:
            app = QApplication.instance()
            if app:
                app.removeNativeEventFilter(self._native_event_filter)
            self._native_event_filter = None
        super().closeEvent(event)

    def _get_crash_context(self) -> dict:
        """Captures real-time calculator context and inputs for crash reports."""
        ctx = {
            "mode": getattr(self.state, "mode", "Unknown"),
            "active_token": getattr(self.state, "active_token", "N/A"),
            "expression_trail": getattr(self.state, "expression_trail", "N/A"),
            "live_preview": getattr(self.state, "pinned_expression", "N/A"),
            "is_evaluated": getattr(self.state, "is_evaluated", False),
            "has_error": getattr(self.state, "has_error", False),
            "memory": str(getattr(self.state, "memory_value", "0")),
            "angle_mode": getattr(self.engine, "angle_mode", "DEG"),
            "theme": getattr(self.theme_mgr, "current_theme_id", "default"),
            "window_size": f"{self.width()}x{self.height()}",
            "is_maximized": self.isMaximized(),
            "history_open": self.history_drawer.isVisible() if hasattr(self, "history_drawer") else False,
            "sidebar_open": self.sidebar.isVisible() if hasattr(self, "sidebar") else False,
        }

        # Rich Mode-Specific Details
        mode = ctx["mode"]
        if mode == "Programmer" and hasattr(self, "keypad"):
            ctx["programmer_radix"] = getattr(self.keypad, "current_radix", "DEC")
            ctx["programmer_word_size"] = getattr(self.keypad, "current_word_size", "QWORD")
        elif mode == "Graphing" and hasattr(self, "graphing_page"):
            gp = self.graphing_page
            if hasattr(gp, "canvas"):
                ctx["graph_bounds"] = f"X[{gp.canvas.x_min:.4g}, {gp.canvas.x_max:.4g}], Y[{gp.canvas.y_min:.4g}, {gp.canvas.y_max:.4g}]"
                ctx["graph_functions"] = [f.raw_expression for f in gp.canvas.functions if f.raw_expression]
        elif mode == "Date Calculation" and hasattr(self, "date_calc_page"):
            dp = self.date_calc_page
            ctx["date_submode"] = dp.mode_combo.currentText() if hasattr(dp, "mode_combo") else "Unknown"
            if hasattr(dp, "from_date_edit"):
                ctx["date_from"] = dp.from_date_edit.date().toString("dd-MM-yyyy")
            if hasattr(dp, "to_date_edit"):
                ctx["date_to"] = dp.to_date_edit.date().toString("dd-MM-yyyy")
        elif hasattr(self, "converter_page"):
            cp = self.converter_page
            ctx["converter_category"] = cp.category
            if hasattr(cp, "combo_from") and hasattr(cp, "combo_to"):
                ctx["converter_from_unit"] = cp.combo_from.currentText()
                ctx["converter_to_unit"] = cp.combo_to.currentText()
            if hasattr(cp, "input_from") and hasattr(cp, "input_to"):
                ctx["converter_input"] = cp.input_from.text()
                ctx["converter_output"] = cp.input_to.text()

        return ctx

    def _start_version_check(self):
        self.version_worker = VersionCheckWorker(self)
        self.version_worker.checkCompleted.connect(self._on_version_check_result)
        self.version_worker.start()

    def _on_version_check_result(self, update_available: bool, release_info: dict):
        if not update_available or release_info.get("is_offline"):
            return

        status = release_info.get("current_status", VERSION_STATUS_FUNCTIONAL)
        if status == VERSION_STATUS_DEPRECATED:
            # Deprecated: directly show notice and update without prompt
            dlg = DeprecatedUpdateDialog(release_info, self)
            dlg.exec()
        elif status == VERSION_STATUS_NOT_RECOMMENDED:
            # Not Recommended: inform user with highlighted warning that updating is highly recommended
            dlg = UpdatePromptDialog(release_info, mode=VERSION_STATUS_NOT_RECOMMENDED, parent=self)
            dlg.exec()
        else:
            # Functional: standard prompt for newer release
            dlg = UpdatePromptDialog(release_info, mode=VERSION_STATUS_FUNCTIONAL, parent=self)
            dlg.exec()

    # ─── WIN32 NATIVE FRAMELESS & AERO SNAP INTEGRATION ─────────────
    _RESIZE_MARGIN = 4
    _CORNER_MARGIN = 8

    def showEvent(self, event):
        super().showEvent(event)
        if not hasattr(self, "_win32_setup_done"):
            self._win32_setup_done = True
            apply_native_window_frame(self)
            self._apply_theme()

    def _toggle_maximize(self):
        self.title_bar._toggle_maximize()

    def _set_btn_maximize_hover(self, hover: bool):
        self.title_bar.set_btn_maximize_hover(hover)
        if hover:
            QTimer.singleShot(50, self._check_maximize_hover_liveness)

    def _set_btn_maximize_pressed(self, pressed: bool):
        self.title_bar.set_btn_maximize_pressed(pressed)

    def _check_maximize_hover_liveness(self):
        if not getattr(self, "_btn_maximize_hovered", False):
            return
        p_max = self.btn_maximize.mapFromGlobal(QCursor.pos())
        if not self.btn_maximize.rect().contains(p_max):
            self._btn_maximize_hovered = False
            self._set_btn_maximize_hover(False)
            self._set_btn_maximize_pressed(False)
        else:
            QTimer.singleShot(50, self._check_maximize_hover_liveness)

    def _handle_nchittest(self, global_x: int, global_y: int):
        pt = self.mapFromGlobal(QPoint(global_x, global_y))
        lx = pt.x()
        ly = pt.y()
        w = self.width()
        h = self.height()
        B = self._RESIZE_MARGIN
        C = self._CORNER_MARGIN
        is_max = self.isMaximized()

        # 1. Edge & Corner resizing (ONLY when NOT maximized)
        if not is_max:
            if (ly < C) and (lx < C):
                return HTTOPLEFT
            if (ly < C) and (lx >= w - C):
                return HTTOPRIGHT
            if (ly >= h - C) and (lx < C):
                return HTBOTTOMLEFT
            if (ly >= h - C) and (lx >= w - C):
                return HTBOTTOMRIGHT

            if ly < B:
                if hasattr(self, "btn_maximize") and self.btn_maximize.isVisible():
                    p_max = self.btn_maximize.mapFromGlobal(QPoint(global_x, global_y))
                    if self.btn_maximize.rect().contains(p_max):
                        if getattr(self, "_native_event_filter", None) is not None:
                            return HTMAXBUTTON
                        return HTCLIENT
                if hasattr(self, "btn_close") and self.btn_close.isVisible():
                    p_close = self.btn_close.mapFromGlobal(QPoint(global_x, global_y))
                    if self.btn_close.rect().contains(p_close):
                        return HTCLIENT
                if hasattr(self, "btn_minimize") and self.btn_minimize.isVisible():
                    p_min = self.btn_minimize.mapFromGlobal(QPoint(global_x, global_y))
                    if self.btn_minimize.rect().contains(p_min):
                        return HTCLIENT
                return HTTOP
            if ly >= h - B:
                return HTBOTTOM
            if lx < B:
                return HTLEFT
            if lx >= w - B:
                return HTRIGHT

        # 2. Title bar hit-testing (for Aero Snap, window controls, and dragging)
        if hasattr(self, "title_bar") and self.title_bar.isVisible():
            tb_rect = self.title_bar.rect()
            tb_pt = self.title_bar.mapFromGlobal(QPoint(global_x, global_y))
            if tb_rect.contains(tb_pt):
                # Maximize button -> HTMAXBUTTON when native filter is active (enabling Win11 Snap Layouts), else HTCLIENT
                if hasattr(self, "btn_maximize") and self.btn_maximize.isVisible():
                    p_max = self.btn_maximize.mapFromGlobal(QPoint(global_x, global_y))
                    if self.btn_maximize.rect().contains(p_max):
                        if getattr(self, "_native_event_filter", None) is not None:
                            return HTMAXBUTTON
                        return HTCLIENT

                if hasattr(self, "btn_minimize") and self.btn_minimize.isVisible():
                    p_min = self.btn_minimize.mapFromGlobal(QPoint(global_x, global_y))
                    if self.btn_minimize.rect().contains(p_min):
                        return HTCLIENT

                if hasattr(self, "btn_close") and self.btn_close.isVisible():
                    p_close = self.btn_close.mapFromGlobal(QPoint(global_x, global_y))
                    if self.btn_close.rect().contains(p_close):
                        return HTCLIENT

                # Other title bar areas -> HTCAPTION for native Aero Snap & double click maximize
                return HTCAPTION

        return HTCLIENT
