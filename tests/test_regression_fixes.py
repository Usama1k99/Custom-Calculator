"""
Regression tests for the window, precision, percentage, memory, Programmer radix,
converter and history fixes. Each test pins down a bug that was observed in a real
launch so it cannot silently return.
Run via: python -m unittest tests.test_regression_fixes
"""

import os
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from src.core.engine import MathEngine, format_int_in_radix, parse_int_in_radix, wrap_qword
from src.core.state import CalculatorState
from src.database.history_db import HistoryDB


def _make_state(mode="Standard", radix="DEC"):
    captured = {}

    def cb(is_evaluated, expression_trail, active_token, live_preview):
        captured.update(ev=is_evaluated, trail=expression_trail, tok=active_token, prev=live_preview)

    st = CalculatorState(MathEngine(), HistoryDB(":memory:"), cb)
    st.mode = mode
    st.radix = radix
    return st, captured


def _press(st, keys):
    for k in keys:
        if k in ("+", "−", "×", "÷", "AND", "OR", "XOR", "mod", "<<", ">>", "^"):
            st.input_operator(k)
        elif k == "=":
            st.evaluate()
        elif k == "%":
            st.input_percentage()
        elif k == "±":
            st.negate()
        elif k in ("(", ")"):
            st.input_parenthesis(k)
        elif len(k) == 1:
            st.input_digit(k)
        else:
            st.input_unary_operation(k)


class TestPrecisionAndRounding(unittest.TestCase):
    """Results were truncated to 10 decimals, so 1/3*3 showed 0.9999999999."""

    def setUp(self):
        self.engine = MathEngine()

    def test_rounds_to_16_significant_digits(self):
        cases = {
            "1/3*3": "1",
            "10/3*3": "10",
            "2/3": "0.6666666666666667",
            "1/7": "0.1428571428571429",
            "100/3": "33.33333333333333",
            "2^0.5": "1.414213562373095",
            "123456789012345678": "1.234567890123457e+17",
        }
        for expr, expected in cases.items():
            ok, res, _ = self.engine.evaluate(expr)
            self.assertTrue(ok, expr)
            self.assertEqual(res, expected, expr)

    def test_float_noise_removed_from_functions(self):
        self.assertEqual(self.engine.evaluate("acos(0.5)", mode="Scientific")[1], "60")
        self.assertEqual(self.engine.evaluate("ln(e)", mode="Scientific")[1], "1")
        self.assertEqual(self.engine.evaluate("log2(8)", mode="Scientific")[1], "3")
        self.assertEqual(self.engine.evaluate("sqr(1.1)", mode="Scientific")[1], "1.21")

    def test_large_values_no_longer_false_overflow(self):
        ok, res, _ = self.engine.evaluate("10^400")
        self.assertTrue(ok)
        self.assertEqual(res, "1e+400")
        self.assertEqual(self.engine.evaluate("10^10001")[1], "Overflow")

    def test_ans_chaining_keeps_full_precision(self):
        st, cap = _make_state()
        _press(st, ["1", "÷", "3", "=", "×", "3", "="])
        self.assertEqual(cap["tok"], "1")
        st, cap = _make_state()
        _press(st, ["2", "sqrt", "sqr", "="])
        self.assertEqual(cap["tok"], "2")


class TestPercentages(unittest.TestCase):
    def setUp(self):
        self.engine = MathEngine()

    def test_percentage_of_whole_left_operand(self):
        self.assertEqual(self.engine.evaluate("2*3+10%")[1], "6.6")
        self.assertEqual(self.engine.evaluate("5-3+10%")[1], "2.2")
        self.assertEqual(self.engine.evaluate("200+10%")[1], "220")
        self.assertEqual(self.engine.evaluate("(50 + 50) - 10%")[1], "90")
        self.assertEqual(self.engine.evaluate("50*10%")[1], "5")
        self.assertEqual(self.engine.evaluate("10 % 3")[1], "1")

    def test_digit_after_percentage_starts_new_number(self):
        st, cap = _make_state()
        _press(st, ["5", "0", "+", "1", "0", "%", "4", "="])
        self.assertEqual(cap["tok"], "54")


class TestStateFlows(unittest.TestCase):
    def test_repeat_equals_with_trailing_operator(self):
        st, cap = _make_state()
        _press(st, ["5", "+", "=", "="])
        self.assertEqual(cap["tok"], "15")

    def test_digit_after_closed_group_is_implicit_multiplication(self):
        st, cap = _make_state("Scientific")
        _press(st, ["(", "2", "+", "3", ")", "4", "="])
        self.assertEqual(cap["tok"], "20")

    def test_unary_after_closed_group_applies_to_group(self):
        st, cap = _make_state("Scientific")
        _press(st, ["(", "2", "+", "3", ")", "sqr", "="])
        self.assertEqual(cap["tok"], "25")
        self.assertIn("sqr((2 + 3))", cap["trail"])

    def test_memory_uses_displayed_value(self):
        st, cap = _make_state()
        _press(st, ["4", "2"])
        st.memory_store()
        self.assertEqual(st.memory_value, Decimal(42))
        _press(st, ["7"])
        self.assertEqual(cap["tok"], "7", "digit after MS must start a new number")
        st.memory_add(1)
        self.assertEqual(st.memory_value, Decimal(49))
        st.memory_add(-1)
        self.assertEqual(st.memory_value, Decimal(42))

    def test_memory_recall_of_grouped_number(self):
        st, cap = _make_state()
        _press(st, ["1", "2", "3", "4", "="])
        st.memory_store()
        st.clear_all()
        st.memory_recall()
        self.assertEqual(cap["tok"], "1,234")
        st.memory_clear()
        self.assertFalse(st.memory_has_value)

    def test_restore_expression_strips_ellipsis_and_equals(self):
        st, cap = _make_state()
        st.restore_expression("12 + 30 =")
        st.evaluate()
        self.assertEqual(cap["tok"], "42")


class TestProgrammerRadix(unittest.TestCase):
    def setUp(self):
        self.engine = MathEngine()

    def test_literals_follow_radix_and_results_are_formatted_in_radix(self):
        self.assertEqual(self.engine.evaluate("FF + 1", mode="Programmer", radix="HEX")[1], "100")
        self.assertEqual(self.engine.evaluate("10 + 1", mode="Programmer", radix="HEX")[1], "11")
        self.assertEqual(self.engine.evaluate("17 + 1", mode="Programmer", radix="OCT")[1], "20")
        self.assertEqual(self.engine.evaluate("1010 AND 0110", mode="Programmer", radix="BIN")[1], "10")
        self.assertFalse(self.engine.evaluate("8 + 1", mode="Programmer", radix="OCT")[0])

    def test_integer_division_and_qword_wraparound(self):
        self.assertEqual(self.engine.evaluate("10 / 3", mode="Programmer", radix="DEC")[1], "3")
        self.assertEqual(self.engine.evaluate("-7 / 2", mode="Programmer", radix="DEC")[1], "-3")
        self.assertEqual(self.engine.evaluate("0 - 1", mode="Programmer", radix="HEX")[1], "FFFFFFFFFFFFFFFF")
        self.assertEqual(
            self.engine.evaluate("9223372036854775807 + 1", mode="Programmer", radix="DEC")[1],
            "-9,223,372,036,854,775,808",
        )

    def test_legacy_radix_free_behavior_unchanged(self):
        self.assertEqual(self.engine.evaluate("A + B", mode="Programmer")[1], "21")

    def test_radix_helpers_round_trip(self):
        for value in (0, 1, 255, -1, -254, 2 ** 63 - 1, -(2 ** 63)):
            for radix in ("HEX", "DEC", "OCT", "BIN"):
                self.assertEqual(parse_int_in_radix(format_int_in_radix(value, radix), radix), value)
        self.assertEqual(wrap_qword(2 ** 64), 0)

    def test_state_switching_radix_converts_expression(self):
        st, cap = _make_state("Programmer", "HEX")
        _press(st, ["F", "F", "+", "1"])
        st.set_radix("DEC")
        self.assertEqual(cap["trail"].strip(), "255 +")
        self.assertEqual(cap["tok"], "1")
        st.evaluate()
        self.assertEqual(cap["tok"], "256")
        st.set_radix("BIN")
        self.assertEqual(cap["tok"], "100000000")

    def test_negate_inside_programmer_expression(self):
        st, cap = _make_state("Programmer", "DEC")
        _press(st, ["5", "+", "3", "±", "×", "2", "="])
        self.assertFalse(st.has_error)
        self.assertEqual(cap["tok"], "-1")


class TestConverterFixes(unittest.TestCase):
    def test_format_keeps_twelve_significant_digits(self):
        from src.ui.converter_view import format_converter_value
        self.assertEqual(format_converter_value(123456.78), "123456.78")
        self.assertEqual(format_converter_value(1.0), "1")
        self.assertEqual(format_converter_value((3.6 * (1.0 / 3.6))), "1")
        self.assertEqual(format_converter_value(1e20), "1e+20")
        self.assertEqual(format_converter_value(float("inf")), "Overflow")

    def test_conversion_factors_are_exact(self):
        from src.ui.converter_view import CONVERSION_FACTORS, format_converter_value
        kmh = CONVERSION_FACTORS["Speed"]["Kilometers per hour"]
        self.assertEqual(format_converter_value(100 * kmh), "27.7777777778")
        rad = CONVERSION_FACTORS["Angle"]["Radians"]
        self.assertEqual(format_converter_value(3.141592653589793 * rad), "180")


class TestUiFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def _window(self):
        from src.ui.main_window import MainWindow
        with mock.patch("src.core.config.ConfigManager.save"):
            win = MainWindow(check_updates=False)
        win.config.save = lambda *a, **k: None  # never touch the developer's real config
        win.config.set = lambda key, value, auto_save=True: win.config.config.__setitem__(key, value)
        return win

    def test_main_window_background_is_transparent_in_qss(self):
        from src.ui.theme_manager import ThemeManager
        qss = ThemeManager().generate_qss(transparency_enabled=True, window_transparency=15)
        main_block = qss.split("QMainWindow {", 1)[1].split("}", 1)[0]
        self.assertIn("background-color: transparent", main_block)

    def test_display_font_shrinks_to_fit(self):
        win = self._window()
        win.resize(360, 600)
        win.show()
        self.app.processEvents()
        win._switch_mode("Standard", save_config=False)
        for ch in "9999999999999999":
            win.state.input_digit(ch)
        self.app.processEvents()
        d = win.display.primary_display
        self.assertLessEqual(d.fontMetrics().horizontalAdvance(d.text()), d.width())
        win.close()

    def test_ribbon_click_restores_full_formula(self):
        win = self._window()
        long_expr = " + ".join(str(i) for i in range(1, 40))
        win.display._set_ribbon_text(long_expr + " =")
        captured = []
        win.display.expressionClicked.connect(captured.append)
        win.display._on_ribbon_clicked(None)
        self.assertEqual(captured[-1], long_expr)
        win.close()

    def test_enter_in_history_search_does_not_evaluate(self):
        win = self._window()
        self.assertFalse(win._is_calculator_key_target(win.history_drawer.search_box))
        self.assertTrue(win._is_calculator_key_target(win.display.primary_display))
        win.close()

    def test_digit_keys_in_converter_mode_do_not_touch_calculator(self):
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QKeyEvent
        from PyQt6.QtCore import QEvent
        win = self._window()
        win._switch_mode("Length", save_config=False)
        before = win.state.active_token
        ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_7, Qt.KeyboardModifier.NoModifier, "7")
        win.keyPressEvent(ev)
        self.assertEqual(win.state.active_token, before)
        self.assertTrue(win.converter_page.input1.text().endswith("7"))
        win.close()

    def test_programmer_radix_panel_switches_radix(self):
        win = self._window()
        win._switch_mode("Programmer", save_config=False)
        win.set_radix("HEX")
        for ch in "FF":
            win.state.input_digit(ch)
        self.assertIn("255", win.keypad.radix_buttons["DEC"].text())
        win.keypad._on_radix_clicked("DEC")
        self.assertEqual(win.state.active_token, "255")
        self.assertTrue(win.keypad.radix_buttons["DEC"].isChecked())
        win.close()

    def test_currency_sync_result_reaches_gui_thread(self):
        import threading
        from src.ui.converter_view import ConverterView
        view = ConverterView(category="Length")
        view.btn_refresh_rates.setEnabled(False)
        t = threading.Thread(target=lambda: view._on_currency_synced(True, "Live rates (test)"))
        t.start()
        t.join()
        for _ in range(20):
            self.app.processEvents()
        self.assertTrue(view.btn_refresh_rates.isEnabled())
        self.assertEqual(view.currency_status_lbl.text(), "Live rates (test)")

    def test_history_export_failure_is_reported_not_raised(self):
        from src.ui.history_drawer import HistoryDrawer
        drawer = HistoryDrawer(HistoryDB(":memory:"))
        with mock.patch("src.ui.history_drawer.QFileDialog.getSaveFileName", return_value=("x.csv", "")), \
                mock.patch("builtins.open", side_effect=PermissionError(13, "Permission denied")), \
                mock.patch("src.ui.history_drawer.QMessageBox.warning") as warn:
            drawer._export_to_csv()
        warn.assert_called_once()


class TestNativeWindowHelpers(unittest.TestCase):
    def test_overhang_is_zero_for_non_window(self):
        from src.ui.native_window import get_maximized_overhang
        self.assertEqual(get_maximized_overhang(0), (0, 0, 0, 0))

    def test_blur_helper_is_safe_on_invalid_handle(self):
        from src.ui.native_window import set_window_blur
        self.assertIn(set_window_blur(0, True), (True, False))


if __name__ == "__main__":
    unittest.main()
