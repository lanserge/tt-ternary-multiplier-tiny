# Vendored from Serge Rabyking's Amaranth HDL implementation of the Setun-1958
# computer (the Setun-HDL project). One-off snapshot for the ttmul Tiny Tapeout
# design — not synced with upstream; see gen/ternary/__init__.py.
"""
Binary ↔ Balanced Ternary Converters (serial, step/done/ack protocol).

StreamingBinaryToTernary — Horner's method, one bit per cycle.
    Two's complement signed in, MSB first; the same on-the-fly converter that
    fed the Tang Nano SPI-flash boot loader.

SerialTernaryToBinary — Horner's method, one trit per cycle.
    Processes trits MST→LST: acc = acc*3 + trit_value. Exactly n cycles.

binary_width_for_trits — minimum binary bits to hold an n-trit value.

(The upstream Setun-HDL module also has combinational BinaryToTernary /
TernaryToBinary and an octal-division SerialBinaryToTernary; those are unused
here and have been trimmed.)
"""

from amaranth import Module, Signal, signed
from amaranth.lib.wiring import Component, In, Out

from .trit import TritArrayLayout, TritWord, Trit


def binary_width_for_trits(n: int) -> int:
    """Minimum binary bits to represent all n-trit balanced ternary values."""
    return (3**n).bit_length()  # ceil(log2(3^n + 1))


class StreamingBinaryToTernary:
    """
    Bit-streaming signed binary→balanced ternary via Horner's method.

    Helper class (not a Component). Receives one bit per cycle (MSB first).
    Two's complement signed: MSB has negative weight (adds N when 1),
    remaining bits add P when 1. After total_bits bits, the ternary
    output is ready on `out`.

    Driven by caller via step/done/ack protocol:
        step(m): process one bit from inp
        is_done(): high when all bits consumed
        ack(m): reset for next conversion

    The first `skip` bits (MSB padding for byte alignment) are
    consumed but produce no output — acc stays zero.

    Parameters:
        ternary_width: Output width in trits
        binary_width: Input width in bits (default: auto from ternary_width)
        total_bits: Total bits per word including padding (default: byte-aligned)
    """

    def __init__(self, ternary_width: int, binary_width: int | None = None,
                 total_bits: int | None = None):
        self._ternary_width = ternary_width
        if binary_width is None:
            binary_width = binary_width_for_trits(ternary_width)
        self._binary_width = binary_width
        if total_bits is None:
            total_bits = ((binary_width + 7) // 8) * 8  # byte-aligned
        self._total_bits = total_bits
        self._skip = total_bits - binary_width

        self._acc = TritWord(ternary_width, name="sbt_acc")
        self._bit_count = Signal(range(total_bits + 1), name="sbt_count")
        self._done = Signal(name="sbt_done")

        # Plain signals (not Component ports)
        self.inp = Signal(name="sbt_inp")
        self.out = self._acc  # direct access to accumulator

    def is_done(self):
        return self._done

    def step(self, m, bit_valid=None):
        """Process one bit from inp when bit_valid is asserted.

        If bit_valid is None (default), processes every cycle —
        only correct when caller provides exactly one bit per clock.
        For slower sources (SPI with clk_div > 1), pass a signal
        that pulses once per valid bit.
        """
        from .adder import trit_add3

        tw = self._ternary_width
        skip = self._skip

        # acc = 2 * acc + bit via trit_add3 ripple: add(acc[i], acc[i], carry)
        # Named intermediate signals keep the ripple chain efficient in
        # simulation — same pattern as TernaryAdder.elaborate().
        #
        # Two's complement signed: MSB (first active bit) has negative
        # weight, so add N when 1. Remaining bits add P when 1.
        is_msb = self._bit_count == skip
        carry = Trit(name="sbt_carry_in")
        m.d.comb += [
            carry.p.eq(self.inp & ~is_msb),  # P for non-MSB bits
            carry.n.eq(self.inp & is_msb),    # N for MSB (sign bit)
        ]

        enable = bit_valid if bit_valid is not None else ~self._done

        # Reset signal (set by ack() calls from FSM states)
        if not hasattr(self, '_reset'):
            self._reset = Signal(name="sbt_reset")
        reset = self._reset

        for i in range(tw):
            s, c = trit_add3(self._acc[i], self._acc[i], carry)
            sum_sig = Trit(name=f"sbt_sum_{i}")
            carry_sig = Trit(name=f"sbt_carry_{i}")
            m.d.comb += [sum_sig.eq(s), carry_sig.eq(c)]
            with m.If(reset):
                m.d.sync += self._acc[i].as_value().eq(0)
            with m.Elif(enable & ~self._done & (self._bit_count >= skip)):
                m.d.sync += self._acc[i].eq(sum_sig)
            carry = carry_sig

        with m.If(reset):
            m.d.sync += [
                self._bit_count.eq(0),
                self._done.eq(0),
            ]
        with m.Elif(enable & ~self._done):
            m.d.sync += self._bit_count.eq(self._bit_count + 1)
            with m.If(self._bit_count == self._total_bits - 1):
                m.d.sync += self._done.eq(1)

    def ack(self, m):
        """Reset for next conversion.

        Safe to call from multiple FSM states — uses a single
        reset signal to avoid multiple-driver conflicts with step().
        The reset is checked inside step() to override its updates.
        """
        if not hasattr(self, '_reset'):
            self._reset = Signal(name="sbt_reset")
        m.d.comb += self._reset.eq(1)


class SerialTernaryToBinary(Component):
    """
    Serial balanced ternary→binary using Horner's method.

    Processes trits from MST to LST: acc = acc * 3 + trit_value.
    One cycle per trit: exactly n cycles for n trits.

    No internal FSM — driven by caller via step/done/ack protocol:
        step(m): acc = acc * 3 + next_trit
        is_done(): high when all trits processed
        ack(m): reset for next conversion

    Parameters:
        ternary_width: Input width in trits
        binary_width: Output width in bits (default: auto from ternary_width)
    """

    def __init__(self, ternary_width: int, binary_width: int | None = None):
        self._ternary_width = ternary_width
        if binary_width is None:
            binary_width = binary_width_for_trits(ternary_width)
        self._binary_width = binary_width

        # Internal state
        self._acc = Signal(signed(binary_width), name="ht_acc")
        self._trit_idx = Signal(range(ternary_width + 1), name="ht_trit_idx")
        self._active = Signal(name="ht_active")
        self._done = Signal(name="ht_done")
        self._inp_reg = TritWord(ternary_width, name="ht_inp")

        super().__init__({
            "inp": In(TritArrayLayout(ternary_width)),
            "out": Out(binary_width),
        })

    def is_done(self):
        return self._done

    def step(self, m):
        """One clock: latch input or acc = acc * 3 + trit_value."""
        width = self._ternary_width

        with m.If(~self._active):
            # First step: latch input, initialize acc with MST value
            m.d.sync += [
                self._inp_reg.eq(self.inp),
                self._active.eq(1),
                self._trit_idx.eq(width - 1),
                self._acc.eq(0),
            ]
        with m.Else():
            # Read current trit
            trit_val = Signal(signed(2), name="ht_trit_val")
            with m.Switch(self._trit_idx):
                for k in range(width):
                    with m.Case(k):
                        with m.If(self._inp_reg[k].p):
                            m.d.comb += trit_val.eq(1)
                        with m.Elif(self._inp_reg[k].n):
                            m.d.comb += trit_val.eq(-1)

            # acc = acc * 3 + trit_val
            acc_times_3 = Signal(signed(self._binary_width), name="ht_acc3")
            m.d.comb += acc_times_3.eq((self._acc << 1) + self._acc)

            m.d.sync += self._acc.eq(acc_times_3 + trit_val)

            with m.If(self._trit_idx == 0):
                m.d.sync += self._done.eq(1)
            with m.Else():
                m.d.sync += self._trit_idx.eq(self._trit_idx - 1)

    def ack(self, m):
        """Reset internal state for next conversion."""
        m.d.sync += [
            self._active.eq(0),
            self._done.eq(0),
        ]

    def elaborate(self, platform):
        m = Module()
        m.d.comb += self.out.eq(self._acc)
        return m
