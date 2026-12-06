"""
Robust Calculator State Machine with Windows Calculator Behaviors.
Manages distinct Expression Trail vs. Active Token, CE vs C,
unary operations, repeated equals chaining, and edge-case sanitization.
"""

import re
from decimal import Decimal, InvalidOperation
from typing import Optional, Callable
from src.core.engine import (
    MathEngine, is_expression_incomplete, format_int_in_radix, parse_int_in_radix
)
from src.database.history_db import HistoryDB
from src.core.crash_reporter import record_breadcrumb
from src.core.input_validator import is_char_allowed, sanitize_leading_zeros


UNARY_DISPLAY_TEMPLATES = {
    "recip": "1/({x})",
    "sqr": "sqr({x})",
    "sqrt": "√({x})",
    "cube": "cube({x})",
    "cbrt": "³√({x})",
    "pow10": "10^({x})",
    "pow2": "2^({x})",
    "exp_e": "e^({x})",
    "fact": "fact({x})",
    "abs": "abs({x})",
    "log": "log({x})",
    "log2": "log2({x})",
    "ln": "ln({x})",
    "floor": "floor({x})",
    "ceil": "ceil({x})",
    "dms": "dms({x})",
    "deg": "degrees({x})",
    "NOT": "NOT({x})",
    "negate": "negate({x})",
    # Trigonometric functions
    "sin": "sin({x})",
    "cos": "cos({x})",
    "tan": "tan({x})",
    "asin": "asin({x})",
    "acos": "acos({x})",
    "atan": "atan({x})",
    "sinh": "sinh({x})",
    "cosh": "cosh({x})",
    "tanh": "tanh({x})",
    "asinh": "asinh({x})",
    "acosh": "acosh({x})",
    "atanh": "atanh({x})",
    "sec": "sec({x})",
    "csc": "csc({x})",
    "cot": "cot({x})",
    "asec": "asec({x})",
    "acsc": "acsc({x})",
    "acot": "acot({x})",
    "sech": "sech({x})",
    "csch": "csch({x})",
    "coth": "coth({x})",
    "asech": "asech({x})",
    "acsch": "acsch({x})",
    "acoth": "acoth({x})",
}


# A displayed (formatted) number token, e.g. "1,234.5", "0.3333333333333333", "1e+21"
_NUM_TOKEN = re.compile(r'(?<![\w.,])\d[\d,]*(?:\.\d+)?(?:e[+-]\d+)?(?![\w.])')
# A Programmer-mode number token (uppercase radix digits, optional DEC grouping)
_PROG_TOKEN = re.compile(r'\b[0-9A-F][0-9A-F,]*\b')
_KNOWN_OPS = ("+", "-", "*", "/", "×", "÷", "−", "AND", "OR", "XOR", "<<", ">>", "mod", "%")
_MAX_PRECISE_ENTRIES = 64


class CalculatorState:
    def __init__(self, engine: MathEngine, db: HistoryDB, on_state_changed: Callable):
        self.engine = engine
        self.db = db
        self.on_state_changed = on_state_changed

        self.mode = "Standard"
        self.radix = "DEC"
        self.expression_trail = ""   # Preceding tokens, e.g. "10 + 20 +"
        self.active_token = "0"      # Currently active number being keyed in
        self.pinned_expression = ""  # Post-evaluation formula, e.g. "10 + 20 + 30 ="
        self.current_operand_repr: Optional[str] = None  # Operand expression representation, e.g. "√(sqr(1/(10)))"
        self.is_unary_active = False # True when active_token was created by a unary operation
        self.is_evaluated = False
        self.has_error = False

        # Repeated equals support: preserves (last_operator, last_operand)
        self.last_op_repeat = None
        self.last_operand_repeat = None

        self.open_parentheses_count: int = 0

        self.last_result: Optional[Decimal] = None
        self.memory_value: Decimal = Decimal("0")
        self.memory_has_value: bool = False

        # Full-precision values behind rounded display strings (e.g. "0.3333333333333333" -> 1/3),
        # so chaining from a displayed result never compounds display rounding (1/3 = x 3 = 1).
        self._precise_values: dict = {}
        self._after_close_paren = False
        self._last_committed_val = "0"

    # ─── PRECISION / RADIX HELPERS ───────────────────────────────────
    def _radix_arg(self) -> Optional[str]:
        return getattr(self, "radix", "DEC") if self.mode == "Programmer" else None

    def _fmt(self, value: Decimal) -> str:
        return self.engine.format_number(value, mode=self.mode, radix=self._radix_arg())

    def _remember(self, display: str, value: Optional[Decimal]):
        """Registers the exact value behind a rounded display string."""
        if self.mode == "Programmer" or value is None or not display:
            return
        key = display.lstrip("-")
        if not _NUM_TOKEN.fullmatch(key):
            return
        try:
            if not value.is_finite() or value == 0:
                return
        except AttributeError:
            return
        self._precise_values.pop(key, None)
        self._precise_values[key] = abs(value)
        while len(self._precise_values) > _MAX_PRECISE_ENTRIES:
            self._precise_values.pop(next(iter(self._precise_values)))

    def _with_precise(self, expr: str) -> str:
        if not self._precise_values or self.mode == "Programmer":
            return expr
        def _sub(m):
            v = self._precise_values.get(m.group(0))
            return str(v) if v is not None else m.group(0)
        return _NUM_TOKEN.sub(_sub, expr)

    def _eval(self, expr: str, allow_incomplete: bool = True):
        return self.engine.evaluate(
            self._with_precise(expr), mode=self.mode,
            allow_incomplete=allow_incomplete, radix=self._radix_arg()
        )

    def _token_value(self, token: str) -> Optional[Decimal]:
        """Numeric value of a displayed token, using the exact value when known."""
        if not token:
            return None
        try:
            if self.mode == "Programmer":
                return Decimal(parse_int_in_radix(token, getattr(self, "radix", "DEC")))
            precise = self._precise_values.get(token.lstrip("-"))
            if precise is not None:
                return -precise if token.startswith("-") else precise
            return Decimal(token.replace(",", ""))
        except (InvalidOperation, ValueError):
            return None

    def current_value(self) -> Optional[Decimal]:
        """The number currently shown in the primary display (used by MS / M+ / M-)."""
        if self.has_error:
            return None
        if self.is_evaluated and self.last_result is not None:
            return self.last_result
        if self.active_token:
            val = self._token_value(self.active_token)
            if val is not None:
                return val
            ok, _, dec = self._eval(self.active_token)
            return dec if ok else None
        return self._token_value(getattr(self, "_last_committed_val", "0") or "0")

    # ─── MEMORY ──────────────────────────────────────────────────────
    def memory_store(self):
        val = self.current_value()
        if val is not None:
            self.memory_value = val
            self.memory_has_value = True
            self._commit_displayed_number()

    def memory_add(self, sign: int = 1):
        val = self.current_value()
        if val is not None:
            self.memory_value = (self.memory_value if self.memory_has_value else Decimal(0)) + (val if sign >= 0 else -val)
            self.memory_has_value = True
            self._commit_displayed_number()

    def memory_clear(self):
        self.memory_value = Decimal("0")
        self.memory_has_value = False

    def memory_recall(self):
        if not self.memory_has_value:
            return
        if self.has_error:
            self.clear_all()
        val_str = self._fmt(self.memory_value)
        self._remember(val_str, self.memory_value)
        if self.is_evaluated:
            self.expression_trail = ""
            self.is_evaluated = False
        self.active_token = val_str
        self.current_operand_repr = None
        self.is_unary_active = True  # the next digit starts a new number
        self._after_close_paren = False
        self._notify()

    def _commit_displayed_number(self):
        """After MS / M+ / M-, typing a digit starts a fresh number (Windows behavior)."""
        if self.active_token and not self.is_evaluated and not self.current_operand_repr:
            self.is_unary_active = True

    def set_radix(self, new_radix: str):
        """Switches the Programmer radix, converting every number currently on screen."""
        new = (new_radix or "DEC").upper()
        old = (getattr(self, "radix", "DEC") or "DEC").upper()
        self.radix = new
        if self.mode != "Programmer" or old == new:
            return

        def conv_token(tok: str) -> str:
            try:
                return format_int_in_radix(parse_int_in_radix(tok, old), new)
            except ValueError:
                return tok

        def conv_text(text: str) -> str:
            if not text:
                return text
            return _PROG_TOKEN.sub(lambda m: conv_token(m.group(0)), text)

        if not self.has_error and self.active_token:
            neg = self.active_token.startswith("-")
            body = conv_token(self.active_token.lstrip("-"))
            self.active_token = f"-{body}" if neg and body != "0" else body
        self.expression_trail = conv_text(self.expression_trail)
        self.pinned_expression = conv_text(self.pinned_expression)
        if self.current_operand_repr:
            self.current_operand_repr = conv_text(self.current_operand_repr)
        if self.last_operand_repeat:
            self.last_operand_repeat = conv_token(self.last_operand_repeat)
        if getattr(self, "_last_committed_val", None):
            self._last_committed_val = conv_token(self._last_committed_val)
        self._notify()

    def input_digit(self, char: str):
        record_breadcrumb("Input", f"Keyed digit '{char}'", mode=self.mode)
        # Decimal point is strictly forbidden in Programmer mode
        if char in (".", ",") and self.mode == "Programmer":
            return

        rad = getattr(self, "radix", "HEX").upper()
        if not is_char_allowed(char, self.mode, rad):
            return

        if char in (",", "."):
            char = "."

        if self.mode == "Programmer" and rad == "HEX":
            char = char.upper()

        if (self._after_close_paren and not self.is_evaluated and not self.has_error
                and not self.current_operand_repr and self.expression_trail.rstrip().endswith(")")):
            # Typing a number right after a closed group means implicit multiplication: (2+3)4 -> (2+3) x 4
            self.expression_trail = f"{self.expression_trail.rstrip()} × "
            self.active_token = "0." if char == "." else char
            self.is_unary_active = False
            self._after_close_paren = False
            self._notify()
            return
        self._after_close_paren = False

        if self.is_unary_active:
            # Typing fresh digits after unary operation starts a brand new number
            self.active_token = "0." if char == "." else char
            self.current_operand_repr = None
            self.is_unary_active = False
            self.is_evaluated = False
            self.has_error = False
            self.last_op_repeat = None
            self._notify()
            return

        if self.has_error or self.is_evaluated:
            # Overwrite after error or evaluation
            self.active_token = "0." if char == "." else char
            if self.is_evaluated:
                self.expression_trail = ""
            self.current_operand_repr = None
            self.is_unary_active = False
            self.is_evaluated = False
            self.has_error = False
            self.last_op_repeat = None
        else:
            if char == ".":
                if "." in self.active_token:
                    return  # Disallow multiple decimals in a single number
                if not self.active_token or self.active_token == "0":
                    self.active_token = "0."
                elif self.active_token == "-0":
                    self.active_token = "-0."
                else:
                    self.active_token += "."
            else:
                if not self.active_token or self.active_token == "0":
                    self.active_token = char
                elif self.active_token == "-0":
                    self.active_token = f"-{char}"
                else:
                    if self.mode != "Programmer":
                        if char.isdigit():
                            digit_count = sum(1 for c in self.active_token if c.isdigit())
                            if digit_count >= 16:
                                return
                    else:
                        rad = getattr(self, "radix", "HEX").upper()
                        clean = self.active_token.lstrip("-")
                        if rad == "HEX" and len(clean) >= 16:
                            return
                        elif rad == "BIN" and len(clean) >= 64:
                            return
                        elif rad == "OCT" and len(clean) >= 22:
                            return
                        elif rad == "DEC" and len(clean) >= 20:
                            return
                    self.active_token += char

                self.active_token = sanitize_leading_zeros(self.active_token, self.mode)

        self._notify()

    def input_operator(self, op: str):
        record_breadcrumb("Input", f"Operator '{op}'", trail=self.expression_trail, active=self.active_token)
        if self.has_error:
            return

        KNOWN_OPS = _KNOWN_OPS
        committed_repr = self.current_operand_repr if self.current_operand_repr else self.active_token
        self._after_close_paren = False

        if self.is_evaluated:
            # Ans chaining: use the previous result as the base (exact value kept behind the display)
            res_str = self._fmt(self.last_result) if self.last_result is not None else "0"
            self._remember(res_str, self.last_result)
            self.expression_trail = f"{res_str} {op} "
            self._last_committed_val = res_str
            self.active_token = ""
            self.current_operand_repr = None
            self.is_unary_active = False
            self.is_evaluated = False
            self.last_op_repeat = None
        elif self.expression_trail.rstrip().endswith(")") and not self.current_operand_repr:
            # Trailing closed parenthesis: apply operator directly to parenthesized expression
            self.expression_trail = f"{self.expression_trail.rstrip()} {op} "
            self.active_token = ""
            self.current_operand_repr = None
            self.is_unary_active = False
        else:
            if not self.active_token and not self.current_operand_repr:
                # If active_token is empty and we already have a trailing operator, replace it!
                if any(self.expression_trail.rstrip().endswith(o) for o in KNOWN_OPS):
                    tokens = self.expression_trail.strip().split()
                    if tokens:
                        tokens[-1] = op
                        self.expression_trail = " ".join(tokens) + " "
            else:
                self.expression_trail += f"{committed_repr} {op} "
                self._last_committed_val = self.active_token
                self.active_token = ""
                self.current_operand_repr = None
                self.is_unary_active = False

        self._notify()

    def input_unary_operation(self, func_type: str):
        """
        Immediate unary operations: 1/x (recip), x² (sqr), ²√x (sqrt), fact, abs, log, ln.
        Operates immediately on the active token and chains ribbon representation like Windows Calculator.
        """
        record_breadcrumb("Input", f"Unary op '{func_type}'", active=self.active_token)
        if self.has_error:
            return

        group_inner = None
        if (self._after_close_paren and not self.is_evaluated and not self.current_operand_repr
                and self.expression_trail.rstrip().endswith(")")):
            # Unary right after a closed group applies to the whole group: sqr((2 + 3))
            split = self._split_trailing_group()
            if split:
                prefix, group_inner = split
        self._after_close_paren = False

        if self.is_evaluated and self.last_result is not None:
            operand_str = self._fmt(self.last_result)
            self._remember(operand_str, self.last_result)
        elif self.active_token:
            operand_str = self.active_token
        else:
            operand_str = "0"

        success, val_str, dec_val = self._eval(f"{func_type}({operand_str})")
        if success and dec_val is not None:
            if self.is_evaluated:
                self.expression_trail = ""
            # Build Windows Calculator style operand representation
            if group_inner is not None:
                self.expression_trail = prefix
                inner = group_inner
            elif self.current_operand_repr:
                inner = self.current_operand_repr
            else:
                inner = operand_str
            self._remember(val_str, dec_val)

            template = UNARY_DISPLAY_TEMPLATES.get(func_type, f"{func_type}({{x}})")
            self.current_operand_repr = template.format(x=inner)
            self.active_token = val_str
            self.is_unary_active = True
            self.is_evaluated = False
            self._notify()
        else:
            self._trigger_error(val_str)

    def input_percentage(self):
        """
        Context-aware percentage on the active token (Windows Calculator standard behavior).
        - In addition/subtraction ('A + B%', 'A - B%'): calculates B% of A -> (A * (B / 100)),
          replacing active_token with this percentage delta so '=' evaluates A ± (A * B / 100).
        - In multiplication/division ('A * B%', 'A / B%'): calculates B / 100 -> (B / 100).
        - Standalone ('B%'): calculates B / 100.
        """
        record_breadcrumb("Input", "Percentage (%)", trail=self.expression_trail, active=self.active_token)
        if self.has_error or self.mode == "Programmer":
            return
        self._after_close_paren = False

        # If active_token is empty, check if we have a base or evaluated value
        if not self.active_token:
            if self.is_evaluated and self.last_result is not None:
                self.active_token = self._fmt(self.last_result)
                self._remember(self.active_token, self.last_result)
                self.is_evaluated = False
            elif not self.expression_trail:
                return

        trail_clean = self.expression_trail.strip()
        matched_op = None
        for op in ("mod", "+", "-", "*", "/", "×", "÷", "−"):
            if trail_clean.endswith(op):
                matched_op = op
                break

        if matched_op:
            preceding_expr = trail_clean[:-len(matched_op)].strip()
            succ, _, base_dec = self._eval(preceding_expr) if preceding_expr else (True, "0", Decimal("0"))
            base_val = base_dec if (succ and base_dec is not None) else Decimal("0")

            act_val = self._token_value(self.active_token) if self.active_token else base_val
            if act_val is None:
                act_val = base_val

            if matched_op in ("+", "-", "−"):
                pct_val = base_val * (act_val / Decimal("100"))
            else:  # *, /, ×, ÷, mod
                pct_val = act_val / Decimal("100")
        else:
            act_val = self._token_value(self.active_token) if self.active_token else Decimal("0")
            pct_val = (act_val if act_val is not None else Decimal("0")) / Decimal("100")

        self.active_token = self._fmt(pct_val)
        self._remember(self.active_token, pct_val)
        self.current_operand_repr = None
        # The percentage result is a computed value: the next digit starts a new number
        self.is_unary_active = True
        self._notify()

    def negate(self):
        """
        Toggles +/- sign on the active token and syncs preview ribbon representation.
        """
        record_breadcrumb("Input", "Negate (+/-)", active=self.active_token)
        if self.has_error:
            return

        self._after_close_paren = False
        if self.is_evaluated and self.last_result is not None:
            prev_token = self._fmt(self.last_result)
            self.last_result = -self.last_result
            self.active_token = self._fmt(self.last_result)
            self._remember(self.active_token, self.last_result)
            self.expression_trail = ""
            self.current_operand_repr = f"negate({prev_token})"
            self.is_evaluated = False
        elif self.current_operand_repr:
            # If current representation already has negate(...) wrap, unwrap it; otherwise wrap
            if self.current_operand_repr.startswith("negate(") and self.current_operand_repr.endswith(")"):
                self.current_operand_repr = self.current_operand_repr[7:-1]
            else:
                self.current_operand_repr = f"negate({self.current_operand_repr})"

            if self.active_token.startswith("-"):
                self.active_token = self.active_token[1:]
            elif self.active_token and self.active_token != "0":
                self.active_token = f"-{self.active_token}"
        else:
            if self.active_token.startswith("-"):
                self.active_token = self.active_token[1:]
                if self.expression_trail:
                    self.current_operand_repr = None
            else:
                if self.active_token and self.active_token != "0":
                    self.active_token = f"-{self.active_token}"
                    if self.expression_trail:
                        self.current_operand_repr = f"negate({self.active_token[1:]})"
                else:
                    self.active_token = "-0"

        self._notify()

    def backspace(self):
        record_breadcrumb("Input", "Backspace", active=self.active_token)
        if self.has_error or self.is_evaluated:
            self.clear_all()
            return
        if self._after_close_paren:
            # The display only previews the closed group's computed value; like Windows
            # Calculator, a computed value cannot be edited digit by digit.
            return

        if self.current_operand_repr or self.is_unary_active:
            self.current_operand_repr = None
            self.is_unary_active = False
            self.active_token = "0"
            self.open_parentheses_count = max(0, self.expression_trail.count("(") - self.expression_trail.count(")"))
            self._notify()
            return

        if self.active_token and self.active_token != "0":
            s = self.active_token[:-1]
            if not s or s == "-":
                self.active_token = "0"
            else:
                self.active_token = s
            self.open_parentheses_count = max(0, self.expression_trail.count("(") - self.expression_trail.count(")"))
            self._notify()
        elif self.expression_trail:
            trail = self.expression_trail.rstrip()
            if trail.endswith(")"):
                self.expression_trail = trail[:-1]
            elif trail.endswith("("):
                if trail.endswith(" × ("):
                    self.expression_trail = trail[:-4]
                else:
                    self.expression_trail = trail[:-1]
            else:
                # Active token is empty or "0", remove the trailing operator and restore previous operand
                tokens = trail.split()
                if tokens:
                    tokens.pop()  # remove operator
                    self.active_token = tokens.pop() if tokens else "0"
                    self.expression_trail = " ".join(tokens) + (" " if tokens else "")

            self.open_parentheses_count = max(0, self.expression_trail.count("(") - self.expression_trail.count(")"))
            self._notify()

    def clear_entry(self):
        """
        CE: Clears only the active token, keeping the expression trail intact!
        """
        record_breadcrumb("Action", "Clear Entry (CE)", active=self.active_token)
        if self.has_error:
            self.clear_all()
        else:
            self.active_token = "0"
            self.current_operand_repr = None
            self.is_unary_active = False
            self._notify()

    def clear_all(self):
        """
        C: Resets all active calculation buffers.
        """
        record_breadcrumb("Action", "Clear All (C)")
        self.expression_trail = ""
        self.active_token = "0"
        self.open_parentheses_count = 0
        self.current_operand_repr = None
        self.is_unary_active = False
        self.pinned_expression = ""
        self.is_evaluated = False
        self.has_error = False
        self.last_op_repeat = None
        self._after_close_paren = False
        self._last_committed_val = "0"
        self._notify()

    def input_parenthesis(self, paren: str):
        record_breadcrumb("Input", f"Parenthesis '{paren}'", trail=self.expression_trail, active=self.active_token)
        if self.has_error:
            return

        if paren == "(":
            if self.open_parentheses_count >= 50:
                return
            self._after_close_paren = False

            if self.is_evaluated:
                self.expression_trail = "("
                self.active_token = "0"
                self.current_operand_repr = None
                self.is_evaluated = False
                self.open_parentheses_count = 1
                self._notify()
                return

            trail = self.expression_trail.rstrip()
            if trail.endswith(")"):
                self.expression_trail = f"{trail} × ("
                self.active_token = "0"
                self.current_operand_repr = None
                self.open_parentheses_count += 1
            elif self.current_operand_repr:
                self.expression_trail = f"{trail} {self.current_operand_repr} × (".strip()
                self.current_operand_repr = None
                self.active_token = "0"
                self.open_parentheses_count += 1
            elif self.active_token and self.active_token != "0":
                if trail:
                    self.expression_trail = f"{trail} {self.active_token} × ("
                else:
                    self.expression_trail = f"{self.active_token} × ("
                self.active_token = "0"
                self.open_parentheses_count += 1
            else:
                if trail:
                    self.expression_trail = f"{self.expression_trail}("
                else:
                    self.expression_trail = "("
                self.active_token = "0"
                self.open_parentheses_count += 1

            self._notify()

        elif paren == ")":
            if self.open_parentheses_count <= 0:
                return

            trail = self.expression_trail.rstrip()
            if trail.endswith("("):
                tok = self.current_operand_repr if self.current_operand_repr else self.active_token
                self.expression_trail = f"{trail}{tok})"
            elif trail.endswith(")"):
                self.expression_trail = f"{trail})"
            else:
                tok = self.current_operand_repr if self.current_operand_repr else self.active_token
                if tok:
                    self.expression_trail = f"{trail} {tok})".strip()
                else:
                    self.expression_trail = f"{trail})"

            self.open_parentheses_count = max(0, self.open_parentheses_count - 1)
            self.current_operand_repr = None

            # Show evaluated inner value of the closed bracket group in active token display
            split = self._split_trailing_group()
            if split:
                succ, val_str, dec = self._eval(split[1])
                if succ and val_str:
                    self.active_token = val_str
                    self._remember(val_str, dec)
                else:
                    self.active_token = "0"
            else:
                self.active_token = "0"
            self._after_close_paren = True

            self._notify()

    def _split_trailing_group(self):
        """Splits a trail ending with a balanced '(...)' group into (prefix, group_text)."""
        trail = self.expression_trail.rstrip()
        if not trail.endswith(")"):
            return None
        depth = 0
        for i in range(len(trail) - 1, -1, -1):
            ch = trail[i]
            if ch == ")":
                depth += 1
            elif ch == "(":
                depth -= 1
                if depth == 0:
                    # Keep a preceding function name / unary prefix (e.g. "√(" or "sqr(") with the group
                    j = i
                    while j > 0 and (trail[j - 1].isalnum() or trail[j - 1] in "√³²/^_"):
                        j -= 1
                    if j > 0 and trail[j - 1] not in " (":
                        j = i
                    return trail[:j], trail[j:]
        return None

    def evaluate(self):
        """
        Executes calculation upon pressing '=' or Numpad Enter.
        Supports repeated '=' chaining like Windows Calculator!
        """
        record_breadcrumb("Evaluation", "Evaluate '='", trail=self.expression_trail, active=self.active_token)
        if self.has_error:
            self.clear_all()
            return

        # ─── CASE A: REPEATED EQUALS CHAINING ────────────────────────
        if self.is_evaluated and self.last_op_repeat and self.last_operand_repeat:
            op, operand = self.last_op_repeat, self.last_operand_repeat
            base = self._fmt(self.last_result) if self.last_result is not None else "0"
            self._remember(base, self.last_result)
            expr_to_eval = f"{base} {op} {operand}"
            success, result_str, dec_val = self._eval(expr_to_eval)
            if success and dec_val is not None:
                self.last_result = dec_val
                self._remember(result_str, dec_val)
                self.pinned_expression = f"{expr_to_eval} ="
                self.active_token = result_str
                self._record_history(expr_to_eval, result_str)
                self.on_state_changed(
                    is_evaluated=True,
                    expression_trail=self.pinned_expression,
                    active_token=result_str,
                    live_preview=""
                )
            return

        # ─── CASE B: STANDARD EVALUATION ─────────────────────────────
        # If user pressed '=' with empty expression and active_token is 0
        if not self.expression_trail and (not self.active_token or self.active_token == "0") and not self.current_operand_repr:
            self.pinned_expression = "0 ="
            self.is_evaluated = True
            self.on_state_changed(
                is_evaluated=True,
                expression_trail="0 =",
                active_token="0",
                live_preview=""
            )
            return

        # Build complete display formula for pinned ribbon & expression to evaluate
        if self.open_parentheses_count > 0:
            trail = self.expression_trail.rstrip()
            if trail.endswith("(") or any(trail.endswith(op) for op in ("+", "-", "*", "/", "×", "÷", "−")):
                if self.active_token:
                    trail = f"{trail} {self.active_token}"
            elif not trail.endswith(")"):
                if self.active_token and self.active_token != "0":
                    trail = f"{trail} {self.active_token}"
            trail += ")" * self.open_parentheses_count
            self.open_parentheses_count = 0
            display_formula = trail
            expr_to_eval = trail
        elif self.expression_trail.rstrip().endswith(")") and not self.current_operand_repr:
            display_formula = self.expression_trail.strip()
            expr_to_eval = self.expression_trail.strip()
        else:
            final_repr = self.current_operand_repr if self.current_operand_repr else self.active_token
            if final_repr:
                display_formula = f"{self.expression_trail.strip()} {final_repr.strip()}".strip()
            else:
                display_formula = self.expression_trail.strip()

            if self.active_token:
                expr_to_eval = f"{self.expression_trail.strip()} {self.active_token.strip()}".strip()
            else:
                expr_to_eval = self.expression_trail.strip()

        # Capture repeat operation components ("2 + 3 = =" repeats "+ 3"; "5 + = =" repeats "+ 5")
        tokens = expr_to_eval.split()
        plain_number = _PROG_TOKEN if self.mode == "Programmer" else _NUM_TOKEN
        self.last_op_repeat = None
        self.last_operand_repeat = None
        if len(tokens) >= 3 and tokens[-2] in _KNOWN_OPS and plain_number.fullmatch(tokens[-1].lstrip("-")):
            self.last_op_repeat = tokens[-2]
            self.last_operand_repeat = tokens[-1]
        elif len(tokens) >= 2 and tokens[-1] in _KNOWN_OPS and plain_number.fullmatch(tokens[-2].lstrip("-")):
            self.last_op_repeat = tokens[-1]
            self.last_operand_repeat = tokens[-2]
        self._after_close_paren = False

        success, result_str, dec_val = self._eval(expr_to_eval)

        if success and dec_val is not None:
            self.last_result = dec_val
            self._remember(result_str, dec_val)
            self.pinned_expression = f"{display_formula} ="
            self.is_evaluated = True
            self.active_token = result_str
            self.expression_trail = ""
            self.current_operand_repr = None
            self.is_unary_active = False

            self._record_history(display_formula, result_str)

            self.on_state_changed(
                is_evaluated=True,
                expression_trail=self.pinned_expression,
                active_token=result_str,
                live_preview=""
            )
        else:
            self._trigger_error(result_str)

    def restore_expression(self, expr: str):
        self.clear_all()
        expr = (expr or "").replace("...", " ").strip()
        if expr.endswith("="):
            expr = expr[:-1].strip()
        tokens = expr.strip().split()
        if tokens:
            self.active_token = sanitize_leading_zeros(tokens[-1], self.mode)
            self.expression_trail = " ".join(tokens[:-1]) + (" " if len(tokens) > 1 else "")
        else:
            self.active_token = "0"
        self.open_parentheses_count = max(0, self.expression_trail.count("(") - self.expression_trail.count(")"))
        self._notify()

    def _trigger_error(self, message: str):
        self.has_error = True
        self.active_token = message
        self.on_state_changed(
            is_evaluated=False,
            expression_trail=self.expression_trail,
            active_token=message,
            live_preview=""
        )

    def _record_history(self, expression: str, result: str):
        try:
            self.db.add_calculation(expression=expression, result=result, mode=self.mode)
        except Exception:
            pass

    def _notify(self):
        # Determine the display trail
        if self.is_evaluated:
            displayed_trail = self.pinned_expression
        elif self.current_operand_repr:
            displayed_trail = f"{self.expression_trail}{self.current_operand_repr}"
        else:
            displayed_trail = self.expression_trail

        # Calculate real-time live preview if expression features are present
        live_ghost = ""
        full_expr = f"{self.expression_trail.strip()} {self.active_token.strip()}".strip()

        if full_expr and not self.is_evaluated and not self.has_error:
            if not is_expression_incomplete(full_expr):
                has_expr_features = (
                    bool(self.expression_trail)
                    or any(ch in full_expr for ch in ("+", "*", "/", "×", "÷", "^", "%", "(", ")"))
                    or ("-" in full_expr and not (full_expr.startswith("-") and "-" not in full_expr[1:]))
                    or any(fn in full_expr.lower() for fn in ("sin", "cos", "tan", "log", "ln", "sqrt", "mod", "fact", "abs", "pi", "e"))
                )
                if has_expr_features:
                    try:
                        success, val, _ = self._eval(full_expr, allow_incomplete=False)
                        if success and val and val != self.active_token:
                            live_ghost = val
                    except Exception:
                        pass

        self.on_state_changed(
            is_evaluated=self.is_evaluated,
            expression_trail=displayed_trail,
            active_token=self.active_token,
            live_preview=live_ghost
        )
