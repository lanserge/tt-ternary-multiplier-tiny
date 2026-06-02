# Vendored from Serge Rabyking's Amaranth HDL implementation of the Setun-1958
# computer (the Setun-HDL project). One-off snapshot for the ttmul Tiny Tapeout
# design — not synced with upstream; see gen/ternary/__init__.py.
"""
Single trit (ternary digit) representation and operations.

A trit in balanced ternary can have three values:
- N (Negative): -1
- Z (Zero):      0
- P (Positive): +1

Encoding (2 bits per trit):
- Z: p=0, n=0 (Zero)
- P: p=1, n=0 (Positive)
- N: p=0, n=1 (Negative)

This encoding allows negation via simple p/n swap.
"""

from __future__ import annotations

from typing import overload

from amaranth import Const, Cat, Mux, Signal, Value
from amaranth.lib.data import ArrayLayout, StructLayout, Const as DataConst, View


# Layout for a single trit with named bit access
class TritLayout(StructLayout):
    def __init__(self):
        super().__init__({"p": 1, "n": 1})

    def __call__(self, target):
        return Trit(target)

TritLayout = TritLayout()


class TritArrayLayout(ArrayLayout):
    """
    Layout for an array of trits.

    Example:
        # Define a 9-trit signal
        signal = Signal(TritArrayLayout(9))
        signal[0].p      # p bit of trit 0
        signal[3].n      # n bit of trit 3
        signal[5]        # entire trit 5 (2 bits)
    """

    def __init__(self, width: int):
        super().__init__(TritLayout, width)

    def __call__(self, target):
        return TritWord(self.length, target)


class TritConst(DataConst):
    """
    Trit constant as Amaranth Const - single trit or multi-trit array.

    Width=1 uses TritLayout, width>1 uses TritArrayLayout.
    Use directly for Signal init (no .value needed):

        Signal(TritLayout, init=P)
        Signal(TritArrayLayout(3), init=P << 2 | N)

    Examples:
        P              # Single trit (width=1, TritLayout)
        P << 2         # Multi-trit (width=3, TritArrayLayout)
        P << 2 | N     # Combine patterns
    """

    def __init__(self, raw, width: int | None = None):
        # Extract raw int from various types
        if hasattr(raw, '_raw'):
            raw = raw._raw
        elif hasattr(raw, 'as_value'):
            raw = raw.as_value().value
        # Auto-detect width from raw bits if not specified
        if width is None:
            width = max(1, (raw.bit_length() + 1) // 2)
        layout = TritLayout if width == 1 else TritArrayLayout(width)
        super().__init__(layout, raw)
        self.__width = width

    @property
    def _width(self):
        """Get width in trits."""
        return self.__width

    @property
    def _raw(self):
        """Get raw bit pattern."""
        return self.as_value().value

    def nonzero(self):
        """Check if non-zero."""
        return self.as_value().any()

    def __getitem__(self, key) -> 'TritConst':
        """Index or slice trits, returning TritConst."""
        if isinstance(key, int) and self._width == 1:
            if key == 0:
                return self
            raise IndexError(key)
        result = super().__getitem__(key)
        if isinstance(key, slice):
            start, stop, _ = key.indices(self._width)
            return TritConst(result, stop - start)
        elif isinstance(key, int):
            return TritConst(result, 1)
        return result  # type: ignore[return-value]  # string keys (struct field access)

    def __lshift__(self, trit_pos: int) -> TritConst:
        """
        Shift trit pattern by trit_pos positions.

        Returns TritConst with all trits shifted up by trit_pos.
        Width increases by trit_pos to accommodate the shift.

        Examples:
            P << 0          # width=1: P (no change)
            P << 2          # width=3: PZZ (P at position 2)
            P << 2 | N      # width=3: PZN
            (P << 2) << 1   # width=4: PZZZ (P at position 3)
        """
        return TritConst(self._raw << (trit_pos * 2), self._width + trit_pos)

    def __or__(self, other: 'TritConst') -> 'TritConst':
        """Combine trit patterns: P | (N << 1)."""
        if not isinstance(other, TritConst):
            return NotImplemented
        return TritConst(self._raw | other._raw, max(self._width, other._width))

    def __repr__(self) -> str:
        """Return ternary string representation (e.g., 'P0N')."""
        trits = [self] if self._width == 1 else reversed(self)
        trits = map(lambda t: 'P' if t == P else 'N' if t == N else '0', trits)
        return ''.join(trits)

    def to_nonary(self) -> str:
        """Convert to nonary string (digits K L M N 0 1 2 3 4).

        Processes 2 trits at a time from LSB. Pads to even width.
        Returns minimal nonary string (e.g. "0", "1K", "4L").

        Examples:
            >>> Z.to_nonary()
            '0'
            >>> P.to_nonary()
            '1'
            >>> TritConst.from_binary(8).to_nonary()
            '1N'
        """
        raw = self._raw
        digits = []
        while raw:
            n = {0b1010: 'K',
                 0b1000: 'L',
                 0b1001: 'M',
                 0b0010: 'N',
                 0b0000: '0',
                 0b0001: '1',
                 0b0110: '2',
                 0b0100: '3',
                 0b0101: '4'}[raw & 0xF]
            raw >>= 4
            digits.append(n)
        if digits:
            # digits are LSB-first, reverse for MSB-first
            return ''.join(reversed(digits))
        return '0'

    def to_binary(self) -> int:
        """Convert to Python integer."""
        raw = self._raw
        result = 0
        power = 1
        for _ in range(self._width):
            p_bit = raw & 1
            n_bit = (raw >> 1) & 1
            result += power * (p_bit - n_bit)
            raw >>= 2
            power *= 3
        return result

    def sign(self) -> 'TritConst':
        """Sign: most significant non-zero trit (P, N, or Z)."""
        for t in reversed(self):
            if t == P:
                return P
            if t == N:
                return N
        return Z

    def __neg__(self) -> 'TritConst':
        """Negate: swap p and n bits for each trit."""
        return TritConst.from_binary(-self.to_binary(), self._width)

    def __add__(self, other: 'TritConst | int') -> 'TritConst':
        """Add TritConst or int."""
        if isinstance(other, int):
            other = TritConst.from_binary(other)
        if not isinstance(other, TritConst):
            return NotImplemented
        result = self.to_binary() + other.to_binary()
        width = max(self._width, other._width, self._min_width(result))
        return TritConst.from_binary(result, width)

    def __radd__(self, other: int) -> 'TritConst':
        return self.__add__(other)

    def __sub__(self, other: 'TritConst | int') -> 'TritConst':
        """Subtract TritConst or int."""
        if isinstance(other, int):
            other = TritConst.from_binary(other)
        if not isinstance(other, TritConst):
            return NotImplemented
        result = self.to_binary() - other.to_binary()
        width = max(self._width, other._width, self._min_width(result))
        return TritConst.from_binary(result, width)

    def __mul__(self, other) -> 'TritConst':
        """Multiply: TritConst * TritConst = arithmetic, TritConst * int = repeat.

        Examples:
            P * 3           # PPP (repeat P three times)
            (P | N << 1) * 2  # PNPN (repeat PN pattern twice)
            P * N           # N (arithmetic: 1 * -1 = -1)
        """
        if isinstance(other, int):
            if other <= 0:
                return TritConst(0, 1)
            raw = self._raw
            result_raw = 0
            for i in range(other):
                result_raw |= raw << (self._width * 2 * i)
            return TritConst(result_raw, self._width * other)
        if not isinstance(other, TritConst):
            return NotImplemented
        result = self.to_binary() * other.to_binary()
        width = max(self._width, other._width, self._min_width(result))
        return TritConst.from_binary(result, width)

    def __rmul__(self, other) -> 'TritConst':
        """Support int * TritConst (e.g., 3 * P)."""
        if isinstance(other, int):
            return self.__mul__(other)
        return NotImplemented

    @overload
    def __eq__(self, other: TritConst) -> bool: ...
    @overload
    def __eq__(self, other: object) -> Value: ...

    def __eq__(self, other: object) -> bool | Value:
        """
        Compare for equality (numeric).

        For TritConst: returns bool (Python comparison).
        For signals: returns Amaranth expression. Widths may differ;
        extra trits must be Z for equality (e.g., P == PZZ since both = 1).
        """
        if isinstance(other, TritConst):
            return self.to_binary() == other.to_binary()
        # Signal comparison - build Amaranth expression
        if not hasattr(other, 'as_value'):
            raise TypeError(f"Cannot compare TritConst with {type(other).__name__}")

        def match_trit(self_trit, other_trit):
            """Build condition for single trit match."""
            if self_trit.p:
                return other_trit.p
            elif self_trit.n:
                return other_trit.n
            else:  # Z
                return ~other_trit.as_value().any()

        # Get widths
        other_shape = other.shape()
        other_width = getattr(other_shape, 'length', 1)
        min_width = min(self._width, other_width)

        conditions = []

        # Match overlapping trits
        # For width=1: TritWord(1) uses array layout (index by [0]),
        # Trit uses struct layout (has .p/.n directly). Detect by layout.
        self_trits = [self] if self._width == 1 else list(self)
        is_array = isinstance(getattr(other, 'shape', lambda: None)(),
                              TritArrayLayout)
        for i in range(min_width):
            if other_width > 1 or is_array:
                other_trit = other[i]
            else:
                other_trit = other
            conditions.append(match_trit(self_trits[i], other_trit))

            # Extra trits in self must be Z
            if min_width < self._width and self[min_width:].nonzero():
                # Self has non-zero trit beyond other's width - can't be equal
                return Const(0)

            # Extra trits in other must be Z
            if min_width < other_width:
                conditions.append(~other[min_width:].as_value().any())

        return Cat(*conditions).all()

    @overload
    def __ne__(self, other: TritConst) -> bool: ...
    @overload
    def __ne__(self, other: object) -> Value: ...

    def __ne__(self, other: object) -> bool | Value:
        """
        Compare for inequality.

        For TritConst: returns bool (Python comparison).
        For signals: returns ~(self == other) Amaranth expression.
        """
        if isinstance(other, TritConst):
            return self.to_binary() != other.to_binary()
        return ~self.__eq__(other)

    def __lt__(self, other: 'TritConst') -> bool:
        """Less than comparison (TritConst only)."""
        if not isinstance(other, TritConst):
            return NotImplemented
        return self.to_binary() < other.to_binary()

    def __le__(self, other: 'TritConst') -> bool:
        """Less than or equal comparison (TritConst only)."""
        if not isinstance(other, TritConst):
            return NotImplemented
        return self.to_binary() <= other.to_binary()

    def __gt__(self, other: 'TritConst') -> bool:
        """Greater than comparison (TritConst only)."""
        if not isinstance(other, TritConst):
            return NotImplemented
        return self.to_binary() > other.to_binary()

    def __ge__(self, other: 'TritConst') -> bool:
        """Greater than or equal comparison (TritConst only)."""
        if not isinstance(other, TritConst):
            return NotImplemented
        return self.to_binary() >= other.to_binary()

    def __hash__(self) -> int:
        """Hash based on raw bits and width."""
        return hash(self._raw)

    @classmethod
    def _min_width(cls, value: int) -> int:
        """
        Calculate minimum width needed to store value in balanced ternary.

        Args:
            value: Integer value

        Returns:
            Minimum number of trits needed

        Examples:
            >>> TritConst._min_width(0)
            1
            >>> TritConst._min_width(13)
            3
            >>> TritConst._min_width(14)
            4
        """
        width = 1
        v = abs(value)
        while v > (3**width - 1) // 2:
            width += 1
        return width

    @classmethod
    def from_binary(cls, value: int, width: int | None = None) -> 'TritConst':
        """
        Create TritConst from a Python integer.

        Args:
            value: Integer to convert to balanced ternary
            width: Number of trits (auto-calculated if None)

        Examples:
            >>> TritConst.from_binary(8)
            PZN
            >>> TritConst.from_binary(1, width=3)
            ZZP
        """
        if width is None:
            width = cls._min_width(value)

        # Convert to balanced ternary encoding using Z, P, N
        result = cls(0, width)  # Start with all zeros
        v = value
        for i in range(width):
            remainder = v % 3
            if remainder == 1:
                result = result | (P << i)
                v -= 1
            elif remainder == 2:  # -1 in balanced ternary
                result = result | (N << i)
                v += 1
            v //= 3

        return result

    @classmethod
    def from_string(cls, s: str) -> 'TritConst':
        """
        Create TritConst from a literal string.

        Accepts formats:
            "0tP0N"  - ternary with 0t prefix (MST first)
            "P0Nt"   - ternary with t suffix
            "42#"    - decimal with # suffix
            "-13#"   - negative decimal with # suffix

        Ternary trit characters:
            P, 1  -> +1
            0, O  ->  0
            N     -> -1

        For nonary, use from_nonary() directly.

        Examples:
            >>> TritConst.from_string("0tP0N")
            P0N
            >>> TritConst.from_string("42#")
            PNNN0
        """
        # Decimal suffix: trailing #
        if s.endswith("#"):
            body = s[:-1].strip()
            return cls.from_binary(int(body))

        # Suffix format: trailing T/t = ternary
        if len(s) > 1 and s[-1] in "tT" and not s.startswith("0"):
            return cls.from_string("0t" + s[:-1])

        # Strip ternary prefix if present
        if s.startswith("0t") or s.startswith("0T"):
            s = s[2:]

        s = s.upper()

        if not s:
            return cls(0, 1)

        # Build from MST to LST (left to right in string)
        result = cls(0, len(s))
        for i, char in enumerate(reversed(s)):
            if char in "P1":
                result = result | (P << i)
            elif char == "N":
                result = result | (N << i)
            elif char not in "0O":
                raise ValueError(f"Invalid trit character: {char!r}")

        return result

    @classmethod
    def from_nonary(cls, s: str, width: int | None = None) -> 'TritConst':
        """
        Create TritConst from a nonary string.

        Accepts digits K L M N 0 1 2 3 4 (primary),
        W X Y Z (legacy aliases), P (alias for 1), O (alias for 0).
        Each nonary digit is a 2-trit TritConst.
        Digits are shifted and OR'd together, MSB first.
        Width is 2 trits per digit, or `width` if specified.

        Examples:
            >>> TritConst.from_nonary("L0")
            NZZZ
            >>> TritConst.from_nonary("00").to_binary()
            0
            >>> TritConst.from_nonary("L0", width=9)._width
            9
        """
        if not s:
            return cls(0, width or 1)
        result = None
        for c in s:
            d = _NONARY_MAP.get(c) or _NONARY_MAP.get(c.lower())
            if d is None:
                raise ValueError(f"Invalid nonary digit: {c!r}")
            if result is None:
                result = d
            else:
                result = result << 2 | d
        if width is not None:
            result = cls(result, width)
        return result

    @classmethod
    def from_addr(cls, addr, width: int | None = None) -> 'TritConst':
        """
        Parse address from int, decimal string, or trit literal.

        Accepts int, decimal string, or ternary ("0tPZN"/"PZN").
        Width is auto-calculated if not given; if given, the result is
        zero-extended or truncated to that width.

        Examples:
            >>> TritConst.from_addr(42, 5)
            PNNNZ
            >>> TritConst.from_addr("0tP0N", 5)
            00P0N
        """
        if isinstance(addr, int):
            return cls.from_binary(addr, width or cls._min_width(addr))
        if isinstance(addr, str):
            s = addr.strip()
            try:
                v = int(s)
                return cls.from_binary(v, width or cls._min_width(v))
            except ValueError:
                tc = cls.from_string(s)
                if width is not None and tc._width != width:
                    tc = cls(tc._raw, width)
                return tc
        raise ValueError(f"Invalid address type: {type(addr)}")


# Module-level trit constants
Z = TritConst(0b00)  # Zero
P = TritConst(0b01)  # Positive
N = TritConst(0b10)  # Negative

# Nonary digits (2 trits each, values -4 to +4)
NONARY_K = N << 1 | N   # NN = -4
NONARY_L = N << 1 | Z   # N0 = -3
NONARY_M = N << 1 | P   # NP = -2
NONARY_N = Z << 1 | N   # 0N = -1
NONARY_0 = Z << 1 | Z   # 00 =  0
NONARY_1 = Z << 1 | P   # 0P = +1
NONARY_2 = P << 1 | N   # PN = +2
NONARY_3 = P << 1 | Z   # P0 = +3
NONARY_4 = P << 1 | P   # PP = +4

# Legacy aliases
NONARY_W = NONARY_K
NONARY_X = NONARY_L
NONARY_Y = NONARY_M
NONARY_Z = NONARY_N

_NONARY_MAP = {
    # Primary: KLMN (output set)
    'k': NONARY_K, 'l': NONARY_L, 'm': NONARY_M, 'n': NONARY_N,
    '0': NONARY_0, '1': NONARY_1, '2': NONARY_2, '3': NONARY_3,
    '4': NONARY_4,
    # Legacy aliases: WXYZ (input only)
    'w': NONARY_K, 'x': NONARY_L, 'y': NONARY_M, 'z': NONARY_N,
    # Aliases: P = 1, O = 0 (visual similarity)
    'p': NONARY_1, 'o': NONARY_0,
}

_NONARY_CHARS = "KLMN01234"  # indexed by (digit_value + 4)


class Trit(View):
    """
    Single-trit signal with .p and .n field access.

    Use for individual trit signals (sign bits, carries, flags).
    For multi-trit arrays, use TritWord instead.

    Examples:
        t = Trit(name="sign")
        t.p              # positive bit
        t.n              # negative bit
        neg = -t         # negate (swap p/n)
        nz = t.nonzero() # check if non-zero
    """

    def __init__(self, raw_bits=None, name=None):
        if raw_bits is None or isinstance(raw_bits, (Const, int)):
            raw_bits = Signal(TritLayout, init=raw_bits, name=name or "trit")
        super().__init__(TritLayout, raw_bits)

    def __neg__(self):
        """Negate trit (swap p and n bits)."""
        return Trit(Cat(self.n, self.p))

    def nonzero(self):
        """Check if non-zero. Returns 1-bit expression."""
        return self.as_value().any()

    def __eq__(self, other):
        if hasattr(other, 'as_value'):
            other = other.as_value()
        return self.as_value() == other

    def eq(self, other):
        """Assign to this Trit (like Signal.eq)."""
        if hasattr(other, 'as_value'):
            other = other.as_value()
        return self.as_value().eq(other)


class TritWord(View):
    """
    Multi-trit signal array with native trit operations.

    Always uses TritArrayLayout — indexable with [i] for any width,
    including width=1. For a single trit with .p/.n field access,
    use Trit instead.

    Examples:
        word = TritWord(9)              # 9-trit signal
        word = TritWord(9, P << 8)      # with initial value
        word = TritWord(9, name="acc")  # named signal

        neg = -word             # negate all trits
        nz = word.nonzero()     # check if any non-zero
        s = word.sign()         # sign (highest non-zero trit)
        word[i]                 # access trit i
        word[i].p, word[i].n    # access trit bits
    """

    def __init__(self, width, raw_bits=None, name=None):
        """
        Create TritWord with given width.

        Args:
            width: Number of trits (always creates an array)
            raw_bits: Initial value (Const, int, TritConst) or expression to wrap
            name: Optional signal name (only used when creating new signal)
        """
        layout = TritArrayLayout(width)
        if raw_bits is None or isinstance(raw_bits, (Const, int, DataConst)):
            raw_bits = Signal(layout, init=raw_bits, name=name or "trit_word")
        super().__init__(layout, raw_bits)

    @property
    def width(self):
        """Number of trits in this word."""
        return self.shape().length

    def __neg__(self):
        """Negate all trits (swap p and n bits): -word"""
        return TritWord(self.width, Cat(Cat(trit.n, trit.p) for trit in self))

    def nonzero(self):
        """
        Check if any trit is non-zero.

        Returns 1-bit expression: 1 if any trit is P or N, 0 if all Z.
        """
        return self.as_value().any()

    def sign(self):
        """
        Sign of balanced ternary value (highest non-zero trit).

        Returns Trit: P if positive, N if negative, Z if zero.
        Uses divide-and-conquer for O(log n) depth.
        """
        if self.width == 1:
            return Trit(Cat(self[0].p, self[0].n))
        mid = self.width // 2
        lower = TritWord(mid, self[:mid]).sign()
        upper = TritWord(self.width - mid, self[mid:]).sign()
        # Upper if nonzero, else lower
        sel = upper.nonzero()
        return Trit(Cat(
            Mux(sel, upper.p, lower.p),
            Mux(sel, upper.n, lower.n),
        ))

    def __eq__(self, other):
        """
        Compare this TritWord with another value.

        Returns 1-bit expression: 1 if equal, 0 if not.
        """
        if hasattr(other, 'as_value'):
            other = other.as_value()
        return self.as_value() == other

    def eq(self, other):
        """
        Assign to this TritWord (like Signal.eq).

        Returns an Assign statement for use in m.d.comb/sync.
        """
        if hasattr(other, 'as_value'):
            other = other.as_value()
        return self.as_value().eq(other)

    def to_binary(self):
        """Convert to signed binary using balanced tree reduction.

        Returns an Amaranth expression computing the integer value
        of this TritWord: sum((trit.p - trit.n) * 3^i).
        Uses O(log n) depth adder tree for timing.
        """
        terms = []
        power_of_3 = 1
        for trit in self:
            terms.append((trit.p - trit.n) * power_of_3)
            power_of_3 *= 3

        def tree_add(ts):
            if len(ts) == 1:
                return ts[0]
            mid = len(ts) // 2
            return tree_add(ts[:mid]) + tree_add(ts[mid:])

        return tree_add(terms) if terms else 0
