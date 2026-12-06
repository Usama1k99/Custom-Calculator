"""
Robust Mathematical Engine with Exhaustive Edge-Case Handling.
Prevents IEEE-754 float drift, safely evaluates complex expressions,
handles domain errors, divisions by zero, and malformed inputs gracefully.
"""

import ast
import decimal
from decimal import Decimal, InvalidOperation, Overflow, ROUND_HALF_EVEN
import math
import random
import re
from typing import Tuple, Optional

# 36 digits of precision
decimal.getcontext().prec = 36

# Windows Calculator displays at most 16 significant digits
DISPLAY_SIGNIFICANT_DIGITS = 16
# Largest representable magnitude (Windows Calculator overflows above ~1e9999)
MAX_DECIMAL_EXPONENT = 9999

PROGRAMMER_RADIX_BASES = {"HEX": 16, "DEC": 10, "OCT": 8, "BIN": 2}

PI_36 = "3.14159265358979323846264338327950288"
E_36 = "2.71828182845904523536028747135266250"
_QWORD_MASK = (1 << 64) - 1


def wrap_qword(value: int) -> int:
    """Wraps an integer into the signed 64-bit (QWORD) range, like Windows Programmer mode."""
    value &= _QWORD_MASK
    if value >= (1 << 63):
        value -= (1 << 64)
    return value


def format_int_in_radix(value: int, radix: str) -> str:
    """
    Formats a signed QWORD integer in the given radix. DEC is signed with digit grouping;
    HEX/OCT/BIN show the 64-bit two's complement pattern (e.g. -1 -> FFFFFFFFFFFFFFFF).
    """
    value = wrap_qword(int(value))
    radix = (radix or "DEC").upper()
    if radix == "DEC":
        return f"{value:,}"
    unsigned = value & _QWORD_MASK
    if radix == "HEX":
        return f"{unsigned:X}"
    if radix == "OCT":
        return f"{unsigned:o}"
    if radix == "BIN":
        return f"{unsigned:b}"
    return f"{value:,}"


def parse_int_in_radix(text: str, radix: str) -> int:
    """Parses a Programmer-mode token (optionally signed / digit-grouped) into a signed QWORD."""
    clean = (text or "0").replace(",", "").replace(" ", "").strip() or "0"
    negative = clean.startswith("-")
    clean = clean.lstrip("+-") or "0"
    base = PROGRAMMER_RADIX_BASES.get((radix or "DEC").upper(), 10)
    value = int(clean, base)
    return wrap_qword(-value if negative else value)


class AngleMode:
    DEG = "DEG"
    RAD = "RAD"
    GRAD = "GRAD"


def is_expression_incomplete(expr: str) -> bool:
    """
    Checks if an expression ends in an operator, open parenthesis, comma, or incomplete syntax
    where evaluating a live preview would be meaningless or generate invalid repetitions.
    """
    if not expr or not expr.strip():
        return True
    s = expr.strip()
    # A postfix percentage directly attached to a number or closing parenthesis with no whitespace
    # (e.g. '50%', '(2+3)%') is a complete expression. Binary operators like '60 % ' remain incomplete.
    if re.search(r'[\d\)]%$', s):
        return False
    # Covers +, -, *, /, ×, ÷, −, %, ^, &, |, ~, <<, >>, <, >, <=, >=, ==, !=
    # and words AND, OR, XOR, NOT, mod, or opening parenthesis (
    op_pattern = r'([\+\-\*/%&\|\^×÷−~<>=]|<<|>>|\bAND\b|\bOR\b|\bXOR\b|\bNOT\b|\bmod\b|\(|,)\s*$'
    return bool(re.search(op_pattern, s, flags=re.IGNORECASE))


class MathEngine:
    def __init__(self):
        self.angle_mode = AngleMode.DEG
        self.scientific_notation = False

    def set_angle_mode(self, mode: str):
        if mode in (AngleMode.DEG, AngleMode.RAD, AngleMode.GRAD):
            self.angle_mode = mode

    def toggle_angle_mode(self) -> str:
        if self.angle_mode == AngleMode.DEG:
            self.angle_mode = AngleMode.RAD
        elif self.angle_mode == AngleMode.RAD:
            self.angle_mode = AngleMode.GRAD
        else:
            self.angle_mode = AngleMode.DEG
        return self.angle_mode

    def toggle_fe_notation(self) -> bool:
        self.scientific_notation = not self.scientific_notation
        return self.scientific_notation

    def _to_radians(self, val: float) -> float:
        if self.angle_mode == AngleMode.DEG:
            return math.radians(val)
        elif self.angle_mode == AngleMode.GRAD:
            return val * math.pi / 200.0
        return val

    def _from_radians(self, rad: float) -> float:
        if self.angle_mode == AngleMode.DEG:
            return math.degrees(rad)
        elif self.angle_mode == AngleMode.GRAD:
            return rad * 200.0 / math.pi
        return rad

    def sanitize_expression(self, expr: str, mode: str = "Standard", allow_incomplete: bool = True,
                            radix: Optional[str] = None) -> str:
        """
        Cleans and normalizes user input into a valid Python AST string.
        Gracefully repairs unclosed parentheses, removes empty brackets,
        and standardizes math operators, percentages, constants, and radix formats.
        """
        s = expr.strip()
        if not s:
            return "0"

        # Strip trailing '='
        if s.endswith("="):
            s = s[:-1].strip()

        # Replace UI Unicode glyphs with standard arithmetic tokens
        s = s.replace("×", "*")
        s = s.replace("÷", "/")
        s = s.replace("−", "-")
        s = s.replace("—", "-")
        s = s.replace("^", "**")
        s = s.replace("³√", "cbrt")
        s = s.replace("²√", "sqrt")
        s = s.replace("√", "sqrt")

        # Replace programmer & scientific logical operators before AST parsing
        s = re.sub(r'\bAND\b', '&', s, flags=re.IGNORECASE)
        s = re.sub(r'\bOR\b', '|', s, flags=re.IGNORECASE)
        s = re.sub(r'\bXOR\b', '^', s, flags=re.IGNORECASE)
        s = re.sub(r'\bNOT\b', '~', s, flags=re.IGNORECASE)

        # Remove digit grouping commas in formatted numbers (e.g. 1,000,000 -> 1000000)
        s = re.sub(r'(?<=\d),(?=\d{3}(?:\D|$))', '', s)

        # Normalize redundant leading zeros in decimal integers (e.g. 05 -> 5, 007 -> 7)
        if mode != "Programmer":
            s = re.sub(r'(?<![\.\d])0+([1-9]\d*|0)\b(?!\.)', r'\1', s)

        # Support factorial exclamation mark notation: 5! -> fact(5), (2+3)! -> fact(2+3)
        s = re.sub(r'(\b\d+|\([^\(\)]+\))!', r'fact(\1)', s)

        # Radix & constant normalization based on mode
        if mode == "Programmer" and radix:
            # Explicit radix: every literal is a number in that radix (HEX "10" is sixteen)
            base = PROGRAMMER_RADIX_BASES.get(radix.upper(), 10)
            reserved_prog = {'and', 'or', 'xor', 'not', 'mod', 'lsh', 'rsh', 'negate'}
            def _radix_literal(m):
                w = m.group(0)
                if w.lower() in reserved_prog:
                    return w
                value = int(w, base)  # ValueError on digits invalid for the radix -> Invalid input
                return str(wrap_qword(value)) if value < (1 << 63) else f"({wrap_qword(value)})"
            s = s.replace(",", "")
            s = re.sub(r'\b[0-9a-zA-Z]+\b', _radix_literal, s)
        elif mode == "Programmer":
            reserved_prog = {'and', 'or', 'xor', 'not', 'mod', 'lsh', 'rsh'}
            def _replace_hex(m):
                w = m.group(0)
                if w.lower() in reserved_prog:
                    return w
                if any(c in 'abcdefABCDEF' for c in w) and not w.lower().startswith('0x'):
                    return f'0x{w}'
                return w
            s = re.sub(r'\b[0-9a-fA-F]+\b', _replace_hex, s)
        else:
            # Mathematical constants pi and e (only in non-programmer modes)
            # 36-digit constants: exact literal parsing keeps every digit (math.pi/math.e carry only 16)
            s = re.sub(r'(\b\d+(?:\.\d+)?)\s*(?:pi|π)', rf'\1*({PI_36})', s, flags=re.IGNORECASE)
            s = re.sub(r'(?<![a-zA-Z_])(?:pi|π)(?![a-zA-Z_])', f'({PI_36})', s, flags=re.IGNORECASE)
            s = re.sub(r'(\b\d+(?:\.\d+)?)\s*e(?![a-zA-Z0-9_\+\-])', rf'\1*({E_36})', s)
            s = re.sub(r'(?<![a-zA-Z0-9_])e(?![a-zA-Z0-9_\+\-])', f'({E_36})', s)

        # Handle percentages (contextual: only when attached as a percentage suffix like 10% or (5+5)%,
        # NOT binary modulo like 10 % 3). Each suffix becomes a pct(...) marker that the evaluator
        # resolves against the whole left-hand side: in 'A op B%' with op + or -, B% means B% of A
        # (so '2*3 + 10%' is 6 + 0.6); everywhere else B% is simply B / 100.
        pct_guard = r'(?!\s*[\da-zA-Z_\(\.])'
        s = re.sub(r'(\([^\(\)]+\))\s*%' + pct_guard, r'pct\1', s)
        s = re.sub(r'(?<![\w\.])(\d+(?:\.\d+)?(?:[eE][\+\-]?\d+)?)\s*%' + pct_guard, r'pct(\1)', s)

        # Replace programmer & scientific mod operator after percentage handling
        s = re.sub(r'\bmod\b', '%', s, flags=re.IGNORECASE)

        # Handle incomplete expressions like "5 +" or "5 *" (Windows Calc behavior on '=': repeat operand)
        # Note: trailing '%' is NOT an incomplete operator when it's a percentage (already replaced above)
        trailing_op_match = re.search(r'([\+\-\*/&|\^]|<<|>>|\bmod\b)\s*$', s, flags=re.IGNORECASE)
        if trailing_op_match:
            if not allow_incomplete:
                return ""  # Incomplete, cannot evaluate in preview
            op = trailing_op_match.group(1)
            # Find the last valid number preceding the operator
            preceding_num = re.findall(r'\b\d+(?:\.\d+)?\b', s)
            if preceding_num:
                s = f"{s} {preceding_num[-1]}"
            else:
                s = s[:-len(op)].strip() or "0"

        # Auto-expand standalone rand to rand()
        s = re.sub(r'\brand\b(?!\s*\()', 'rand()', s, flags=re.IGNORECASE)

        # Remove standalone empty parentheses e.g. "5 + ()" (protect function calls like rand())
        s = re.sub(r'(?<![a-zA-Z0-9_])\(\s*\)', '', s)

        # Handle implicit multiplication: 2(3) -> 2*(3), (2)(3) -> (2)*(3), 2pi -> 2*pi, 2sqrt(4) -> 2*sqrt(4)
        if mode != "Programmer":
            fns = 'sqrt|cbrt|sin|cos|tan|sec|csc|cot|log|log2|ln|abs|fact|recip'
            s = re.sub(rf'(\b\d+(?:\.\d+)?|\))\s*({fns})\b', r'\1*\2', s)
        # Never treat the pct marker's own parenthesis as implicit multiplication
        s = re.sub(r'\bpct\s*\*\s*\(', 'pct(', s)
        s = re.sub(r'\b(\d+)\s*\(', r'\1*(', s)
        s = re.sub(r'\)\s*\(', r')*(', s)
        s = re.sub(r'\)\s*(\d)', r')*\1', s)

        # Balance unclosed parentheses: e.g. "(5 + 2 * (3 + 1" -> append "))"
        open_count = s.count("(")
        close_count = s.count(")")
        if open_count > close_count:
            s += ")" * (open_count - close_count)

        # Final check if empty
        if not s.strip():
            return "0"

        return s

    def evaluate(self, expr: str, mode: str = "Standard", allow_incomplete: bool = True,
                 radix: Optional[str] = None) -> Tuple[bool, str, Optional[Decimal]]:
        """
        Safely evaluates an algebraic expression with exhaustive edge case protection.
        radix (Programmer mode only): when given, literals are read in that radix, arithmetic is
        signed 64-bit integer math (truncating division) and the result is formatted in that radix.
        Returns: (success: bool, formatted_result_or_error: str, raw_decimal: Optional[Decimal])
        """
        if not expr or not expr.strip():
            return True, "0", Decimal("0")

        if not allow_incomplete and is_expression_incomplete(expr):
            return False, "", None

        int_mode = mode == "Programmer" and bool(radix)
        try:
            sanitized = self.sanitize_expression(expr, mode=mode, allow_incomplete=allow_incomplete, radix=radix)
        except ValueError:
            return False, "Invalid input", None
        if not sanitized:
            return False, "", None

        prev_src, prev_int = getattr(self, "_src", None), getattr(self, "_int_mode", False)
        self._src = sanitized
        self._int_mode = int_mode
        try:
            tree = ast.parse(sanitized, mode='eval')
            result_val = self._eval_ast_node(tree.body)

            if int_mode:
                value = wrap_qword(int(result_val))
                dec_val = Decimal(value)
                return True, format_int_in_radix(value, radix), dec_val

            if isinstance(result_val, bool):
                return False, "Invalid input", None
            if isinstance(result_val, int):
                result_val = Decimal(result_val)
            elif isinstance(result_val, float):
                if math.isinf(result_val):
                    return False, "Overflow", None
                if math.isnan(result_val):
                    return False, "Invalid input", None
                result_val = Decimal(str(result_val))

            if isinstance(result_val, Decimal):
                if result_val.is_nan():
                    return False, "Invalid input", None
                if result_val.is_infinite() or (result_val != 0 and result_val.adjusted() > MAX_DECIMAL_EXPONENT):
                    return False, "Overflow", None
                formatted = self.format_number(result_val, mode=mode)
                return True, formatted, result_val
            return False, "Invalid input", None

        except ZeroDivisionError:
            return False, "Cannot divide by zero", None
        except (ValueError, InvalidOperation):
            return False, "Invalid input", None
        except (OverflowError, Overflow):
            return False, "Overflow", None
        except Exception:
            return False, "Invalid input", None
        finally:
            self._src, self._int_mode = prev_src, prev_int

    def _literal_to_decimal(self, node: ast.Constant):
        """
        Builds a Decimal from the literal's exact source text ('0.1' -> Decimal('0.1')) instead
        of Python's float value, so long carried-over results keep all 36 digits of precision.
        """
        value = node.value
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("Unsupported literal")
        if isinstance(value, int):
            return Decimal(value)
        src = getattr(self, "_src", None)
        if src:
            try:
                seg = ast.get_source_segment(src, node)
                if seg:
                    return Decimal(seg.replace("_", ""))
            except (InvalidOperation, ValueError, TypeError):
                pass
        return Decimal(str(value))

    def _eval_ast_node(self, node: ast.AST):
        int_mode = getattr(self, "_int_mode", False)
        if isinstance(node, ast.Constant):
            if int_mode:
                if isinstance(node.value, bool) or not isinstance(node.value, int):
                    raise ValueError("Programmer mode supports integers only")
                return node.value
            return self._literal_to_decimal(node)

        elif isinstance(node, ast.BinOp):
            left = self._eval_ast_node(node.left)
            # 'A + B%' / 'A - B%': the percentage is taken of the entire left operand A
            if isinstance(node.op, (ast.Add, ast.Sub)) and self._is_pct_call(node.right):
                pct_arg = self._eval_ast_node(node.right.args[0])
                right = left * (pct_arg / Decimal(100))
            else:
                right = self._eval_ast_node(node.right)

            if int_mode:
                return self._int_binop(node.op, int(left), int(right))

            if isinstance(node.op, ast.Add):
                return left + right
            elif isinstance(node.op, ast.Sub):
                return left - right
            elif isinstance(node.op, ast.Mult):
                return left * right
            elif isinstance(node.op, ast.Div):
                if right == 0:
                    raise ZeroDivisionError()
                return left / right
            elif isinstance(node.op, ast.Mod):
                if right == 0:
                    raise ZeroDivisionError()
                return left % right
            elif isinstance(node.op, ast.Pow):
                if left == 0 and right == 0:
                    return Decimal("1")
                # Protect against gigantic powers that hang CPU
                if abs(right) > 10000:
                    raise OverflowError()
                return left ** right
            elif isinstance(node.op, ast.LShift):
                if int(right) < 0 or int(right) > 4096:
                    raise ValueError("Shift count out of range")
                return int(left) << int(right)
            elif isinstance(node.op, ast.RShift):
                return int(left) >> int(right)
            elif isinstance(node.op, ast.BitAnd):
                return int(left) & int(right)
            elif isinstance(node.op, ast.BitOr):
                return int(left) | int(right)
            elif isinstance(node.op, ast.BitXor):
                return int(left) ^ int(right)
            else:
                raise TypeError(f"Unsupported binary operator: {type(node.op)}")

        elif isinstance(node, ast.UnaryOp):
            operand = self._eval_ast_node(node.operand)
            if int_mode:
                if isinstance(node.op, ast.UAdd):
                    return int(operand)
                if isinstance(node.op, ast.USub):
                    return wrap_qword(-int(operand))
                if isinstance(node.op, ast.Invert):
                    return wrap_qword(~int(operand))
                raise TypeError(f"Unsupported unary operator: {type(node.op)}")
            if isinstance(node.op, ast.UAdd):
                return +operand
            elif isinstance(node.op, ast.USub):
                return -operand
            elif isinstance(node.op, ast.Invert):
                return ~int(operand)
            else:
                raise TypeError(f"Unsupported unary operator: {type(node.op)}")

        elif isinstance(node, ast.Call):
            func_name = node.func.id.lower() if isinstance(node.func, ast.Name) else ""
            if node.keywords:
                raise TypeError("Keyword arguments are not supported")
            args = [self._eval_ast_node(arg) for arg in node.args]
            if func_name == "pct":
                if len(args) != 1:
                    raise ValueError("Percentage takes one value")
                return Decimal(args[0]) / Decimal(100)
            if int_mode:
                if func_name == "negate" and len(args) == 1:
                    return wrap_qword(-int(args[0]))
                raise ValueError(f"Function {func_name} is not available in Programmer mode")
            return self._call_math_func(func_name, args)

        else:
            raise TypeError(f"Unsupported AST node: {type(node)}")

    @staticmethod
    def _is_pct_call(node: ast.AST) -> bool:
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id.lower() == "pct"
            and len(node.args) == 1
        )

    @staticmethod
    def _int_binop(op: ast.operator, a: int, b: int) -> int:
        """Signed 64-bit integer arithmetic used by Programmer mode (Windows semantics)."""
        if isinstance(op, ast.Add):
            return wrap_qword(a + b)
        if isinstance(op, ast.Sub):
            return wrap_qword(a - b)
        if isinstance(op, ast.Mult):
            return wrap_qword(a * b)
        if isinstance(op, (ast.Div, ast.FloorDiv)):
            if b == 0:
                raise ZeroDivisionError()
            q = abs(a) // abs(b)
            return wrap_qword(q if (a >= 0) == (b >= 0) else -q)  # truncates toward zero
        if isinstance(op, ast.Mod):
            if b == 0:
                raise ZeroDivisionError()
            r = abs(a) % abs(b)
            return wrap_qword(r if a >= 0 else -r)  # remainder takes the dividend's sign
        if isinstance(op, ast.LShift):
            if b < 0:
                raise ValueError("Negative shift count")
            return 0 if b >= 64 else wrap_qword(a << b)
        if isinstance(op, ast.RShift):
            if b < 0:
                raise ValueError("Negative shift count")
            return (-1 if a < 0 else 0) if b >= 64 else a >> b
        if isinstance(op, ast.BitAnd):
            return wrap_qword(a & b)
        if isinstance(op, ast.BitOr):
            return wrap_qword(a | b)
        if isinstance(op, ast.BitXor):
            return wrap_qword(a ^ b)
        raise TypeError(f"Unsupported binary operator: {type(op)}")

    @classmethod
    def _f2d(cls, x: float) -> Decimal:
        """
        Converts a float-math result to Decimal, rounded to the 15 significant digits a double
        can guarantee. This removes binary noise such as acos(0.5) in degrees = 60.00000000000001.
        """
        if math.isinf(x):
            raise OverflowError()
        if math.isnan(x):
            raise ValueError("Invalid input")
        if abs(x) < 1e-12 and x != 0:
            return Decimal(0)
        return cls.round_significant(Decimal(repr(x)), 15)

    def _call_math_func(self, name: str, args: list):
        if not args:
            if name == "rand":
                return Decimal(str(round(random.random(), 9)))
            raise ValueError(f"Function {name} requires arguments")
        if len(args) != 1:
            raise ValueError(f"Function {name} takes exactly one argument")

        dec = args[0] if isinstance(args[0], Decimal) else Decimal(str(args[0]))
        val = float(dec)
        f2d = self._f2d

        # ─── Exact Decimal implementations (36-digit precision) ─────────────
        if name in ("sqrt", "²√x"):
            if dec < 0:
                raise ValueError("Square root of negative number")
            return dec.sqrt()
        elif name == "sqr":
            return dec * dec
        elif name == "cube":
            return dec * dec * dec
        elif name == "recip":
            if dec == 0:
                raise ZeroDivisionError("Cannot divide by zero")
            return Decimal(1) / dec
        elif name == "pow10":
            if abs(dec) > MAX_DECIMAL_EXPONENT:
                raise OverflowError()
            return Decimal(10) ** dec
        elif name == "pow2":
            if abs(dec) > MAX_DECIMAL_EXPONENT * 4:
                raise OverflowError()
            return Decimal(2) ** dec
        elif name == "exp_e":
            if dec > MAX_DECIMAL_EXPONENT * 3:
                raise OverflowError()
            return dec.exp()
        elif name == "ln":
            if dec <= 0:
                raise ValueError("Log of non-positive number")
            return dec.ln()
        elif name == "log":
            if dec <= 0:
                raise ValueError("Log of non-positive number")
            return dec.log10()
        elif name == "log2":
            if dec <= 0:
                raise ValueError("Log of non-positive number")
            return dec.ln() / Decimal(2).ln()
        elif name == "abs":
            return abs(dec)
        elif name == "floor":
            return dec.to_integral_value(rounding=decimal.ROUND_FLOOR)
        elif name == "ceil":
            return dec.to_integral_value(rounding=decimal.ROUND_CEILING)
        elif name == "negate":
            return -dec
        elif name == "fact":
            if dec != dec.to_integral_value() or dec < 0:
                raise ValueError("Factorial requires non-negative integer")
            int_val = int(dec)
            if int_val > 1000:
                raise OverflowError("Factorial too large")
            return Decimal(math.factorial(int_val))
        elif name == "rand":
            return Decimal(str(round(random.random(), 9)))

        # ─── Float implementations (rounded to 15 significant digits) ───────
        rad = self._to_radians(val)
        if name == "sin":
            return f2d(math.sin(rad))
        elif name == "cos":
            return f2d(math.cos(rad))
        elif name == "tan":
            if abs(math.cos(rad)) < 1e-12:
                raise ValueError("Invalid input (tan is undefined)")
            return f2d(math.tan(rad))
        elif name == "sec":
            cos_val = math.cos(rad)
            if abs(cos_val) < 1e-12:
                raise ValueError("Invalid input (sec is undefined)")
            return f2d(1.0 / cos_val)
        elif name == "csc":
            sin_val = math.sin(rad)
            if abs(sin_val) < 1e-12:
                raise ValueError("Invalid input (csc is undefined)")
            return f2d(1.0 / sin_val)
        elif name == "cot":
            sin_val, cos_val = math.sin(rad), math.cos(rad)
            if abs(sin_val) < 1e-12:
                raise ValueError("Invalid input (cot is undefined)")
            return f2d(cos_val / sin_val)

        elif name == "asin":
            if val < -1.0 or val > 1.0:
                raise ValueError("Domain error for asin")
            return f2d(self._from_radians(math.asin(val)))
        elif name == "acos":
            if val < -1.0 or val > 1.0:
                raise ValueError("Domain error for acos")
            return f2d(self._from_radians(math.acos(val)))
        elif name == "atan":
            return f2d(self._from_radians(math.atan(val)))
        elif name == "asec":
            if abs(val) < 1.0:
                raise ValueError("Domain error for asec")
            return f2d(self._from_radians(math.acos(1.0 / val)))
        elif name == "acsc":
            if abs(val) < 1.0:
                raise ValueError("Domain error for acsc")
            return f2d(self._from_radians(math.asin(1.0 / val)))
        elif name == "acot":
            if val == 0:
                return f2d(self._from_radians(math.pi / 2))
            return f2d(self._from_radians(math.atan(1.0 / val)))

        elif name == "sinh":
            return f2d(math.sinh(val))
        elif name == "cosh":
            return f2d(math.cosh(val))
        elif name == "tanh":
            return f2d(math.tanh(val))
        elif name == "sech":
            return f2d(1.0 / math.cosh(val))
        elif name == "csch":
            if val == 0:
                raise ZeroDivisionError("Cannot divide by zero")
            return f2d(1.0 / math.sinh(val))
        elif name == "coth":
            if val == 0:
                raise ZeroDivisionError("Cannot divide by zero")
            return f2d(1.0 / math.tanh(val))

        elif name == "asinh":
            return f2d(math.asinh(val))
        elif name == "acosh":
            if val < 1.0:
                raise ValueError("Domain error for acosh")
            return f2d(math.acosh(val))
        elif name == "atanh":
            if val <= -1.0 or val >= 1.0:
                raise ValueError("Domain error for atanh")
            return f2d(math.atanh(val))
        elif name == "asech":
            if val <= 0 or val > 1.0:
                raise ValueError("Domain error for asech")
            return f2d(math.acosh(1.0 / val))
        elif name == "acsch":
            if val == 0:
                raise ZeroDivisionError("Cannot divide by zero")
            return f2d(math.asinh(1.0 / val))
        elif name == "acoth":
            if abs(val) <= 1.0:
                raise ValueError("Domain error for acoth")
            return f2d(math.atanh(1.0 / val))

        elif name in ("cbrt", "³√x"):
            res = math.cbrt(val) if hasattr(math, 'cbrt') else (val ** (1.0/3.0) if val >= 0 else -((-val) ** (1.0/3.0)))
            return f2d(res)
        elif name == "dms":
            d = int(val)
            rem = abs(val - d) * 60.0
            m = int(rem)
            s = round((rem - m) * 60.0, 4)
            return f2d(d + (m / 100.0 + s / 10000.0) * (1 if val >= 0 else -1))
        elif name in ("deg", "degrees"):
            d = int(val)
            rem = round((abs(val) - abs(d)) * 100.0, 6)
            m = int(rem)
            s = (rem - m) * 100.0
            sign = 1 if val >= 0 else -1
            return f2d(sign * (abs(d) + m / 60.0 + s / 3600.0))
        else:
            raise NameError(f"Unknown function: {name}")

    @staticmethod
    def round_significant(val: Decimal, digits: int = DISPLAY_SIGNIFICANT_DIGITS) -> Decimal:
        """Rounds (not truncates) a Decimal to the given number of significant digits."""
        if not val or not val.is_finite():
            return val
        exp = val.adjusted() - (digits - 1)
        try:
            return val.quantize(Decimal(1).scaleb(exp), rounding=ROUND_HALF_EVEN)
        except InvalidOperation:
            return val

    @staticmethod
    def _format_scientific(abs_val: Decimal) -> str:
        res = f"{abs_val:.{DISPLAY_SIGNIFICANT_DIGITS - 1}e}"
        mantissa, exp = res.split("e")
        if "." in mantissa:
            mantissa = mantissa.rstrip("0").rstrip(".")
        sign = exp[0] if exp[0] in "+-" else "+"
        digits = exp.lstrip("+-").lstrip("0") or "0"
        return f"{mantissa}e{sign}{digits}"

    def format_number(self, val: Decimal, mode: str = "Standard", radix: Optional[str] = None) -> str:
        """
        Formats a Decimal into a clean, human-readable string with proper digit grouping.
        Results are ROUNDED to 16 significant digits (Windows Calculator precision), so
        1/3*3 shows 1 and 2/3 shows 0.6666666666666667 instead of a truncated 0.6666666666.
        Preserves signs correctly for negative fractional decimals (e.g. -0.95).
        Automatically switches to clean scientific notation for numbers exceeding display
        width (>= 1e16 or 0 < |x| < 1e-7) in non-Programmer modes.
        Programmer mode with an explicit radix formats the signed QWORD value in that radix.
        """
        if not isinstance(val, Decimal):
            val = Decimal(str(val))
        if mode == "Programmer" and radix:
            return format_int_in_radix(int(val), radix)

        abs_val = self.round_significant(abs(val))
        is_negative = val < 0 and abs_val != 0

        def _signed(res: str) -> str:
            return f"-{res}" if is_negative and res != "0" else res

        if self.scientific_notation and abs_val != 0:
            return _signed(self._format_scientific(abs_val))

        # Cap for text-field width in Standard and Scientific modes:
        # Numbers >= 1e16 or tiny decimals < 1e-7 format in scientific notation
        if mode != "Programmer":
            if abs_val >= Decimal("1e16") or (abs_val > 0 and abs_val < Decimal("1e-7")):
                return _signed(self._format_scientific(abs_val))

        if abs_val == abs_val.to_integral():
            return _signed(f"{int(abs_val):,}")

        s = f"{abs_val.normalize():f}"
        whole, _, frac = s.partition(".")
        frac = frac.rstrip("0")
        res = f"{int(whole):,}.{frac}" if frac else f"{int(whole):,}"
        return _signed(res)
