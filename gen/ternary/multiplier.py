# Vendored from Serge Rabyking's Amaranth HDL implementation of the Setun-1958
# computer (the Setun-HDL project). One-off snapshot for the ttmul Tiny Tapeout
# design — not synced with upstream; see gen/ternary/__init__.py.
"""
Balanced Ternary Multiplier with Fused Multiply-Accumulate.

TernarySerialMultiplier (fully serial):
  Schoolbook shift-and-add — single trit_add3 + sign gate.
  O(width²) cycles, ~30-40 LUTs.

start/done Transaction handshaking:
- Caller pulses start=1; component latches inputs and self-steps to completion
- Component asserts done=1 when result is ready; returns to IDLE next cycle

(The upstream Setun-HDL module also has an adder-tree TernaryMultiplier and its
helpers TritwiseMultiplier / TritAdderTree; those are unused here and trimmed.)
"""

from amaranth import Module, Signal
from amaranth.lib.wiring import Component

from .trit import Trit, TritWord
from .adder import trit_add3
from .interfaces import MultiplierSignature


class TernarySerialMultiplier(Component):
    """
    Fully serial balanced ternary multiplier with fused multiply-accumulate.

    Computes a × b + c using minimal hardware: single trit_add3 + sign gate.
    Schoolbook shift-and-add: processes one (multiplier_trit × multiplicand_trit)
    pair per clock cycle.

    Architecture:
    - Accumulator initialized to addend c (2×width trits)
    - For each multiplier trit b[i] (width passes):
      - Serially add b[i] × a[j] to accumulator[i+j] with carry propagation
    - Single trit_add3: acc_trit + partial_product + carry → sum, carry_out
    - Sign gate: b[i] × a[j] (pass/zero/negate, 4 gates)

    Trade-off vs TernaryMultiplier (adder tree):
    - LUTs: ~30-40 vs ~200+ (eliminates TritAdderTree + TritwiseMultiplier)
    - Cycles: O(width²) vs 2×width (each of width passes takes up to 2×width cycles)
    - Same start/done Transaction interface — drop-in replacement

    Parameters:
        width: Number of trits per operand (default: 9)

    Transaction Interface (start/done):
        start: Pulse high to start; component latches a, b, c and self-steps
        done: High for one cycle when result is ready in lo, hi
        a, b: Operands (width trits each)
        c: Addend for MAC (2×width trits, 0 for plain multiply)
        lo: Low width trits of a×b+c
        hi: High width trits of a×b+c
    """

    def __init__(self, width: int = 9, radix: int = 2):
        self._width = width
        self._radix = radix
        super().__init__(MultiplierSignature(width, radix))

    def elaborate(self, platform):
        m = Module()

        width = self._width
        radix = self._radix
        dw = width * 2
        trunc = width - radix  # truncation point

        # --- Registers ---
        acc = TritWord(dw, name="acc")
        mcand = TritWord(width, name="mcand")
        mplier = TritWord(width, name="mplier")
        carry = Trit(name="carry")

        # Loop counters
        i_cnt = Signal(range(width))       # multiplier trit index (outer)
        j_cnt = Signal(range(dw))          # position within pass (inner)

        # Position in accumulator: i_cnt + j_cnt (never exceeds dw-1)
        pos = Signal(range(dw))
        m.d.comb += pos.eq(i_cnt + j_cnt)

        # --- Accumulator read mux ---
        acc_rd = Trit(name="acc_rd")
        with m.Switch(pos):
            for k in range(dw):
                with m.Case(k):
                    m.d.comb += acc_rd.eq(acc[k])

        # --- Multiplicand read mux ---
        mcand_rd = Trit(name="mcand_rd")
        with m.Switch(j_cnt):
            for k in range(width):
                with m.Case(k):
                    m.d.comb += mcand_rd.eq(mcand[k])
            # j_cnt >= width → no match → mcand_rd stays Z (carry propagation)

        # --- Sign gate: mplier[0] × mcand_rd ---
        pp = Trit(name="pp")
        m.d.comb += [
            pp.p.eq((mplier[0].p & mcand_rd.p) | (mplier[0].n & mcand_rd.n)),
            pp.n.eq((mplier[0].p & mcand_rd.n) | (mplier[0].n & mcand_rd.p)),
        ]

        # --- Adder: acc[pos] + pp + carry ---
        adder_sum, adder_carry = trit_add3(acc_rd, pp, carry)

        # --- Control signals ---
        is_past_pp = Signal()
        m.d.comb += is_past_pp.eq(j_cnt >= width)
        is_carry_z = Signal()
        m.d.comb += is_carry_z.eq(~carry.as_value().any())
        at_end = Signal()
        m.d.comb += at_end.eq(pos == dw - 1)
        last_pass = Signal()
        m.d.comb += last_pass.eq(i_cnt == width - 1)

        # --- FSM ---
        with m.FSM(init="IDLE", name="mul"):
            with m.State("IDLE"):
                with m.If(self.start):
                    # Load c shifted to truncation point
                    m.d.sync += [
                        acc[:trunc].eq(0),
                        acc[trunc:trunc + width].eq(self.c),
                        acc[trunc + width:].eq(0),
                        mcand.eq(self.a),
                        mplier.eq(self.b),
                        carry.eq(0),
                        i_cnt.eq(0),
                        j_cnt.eq(0),
                    ]
                    m.next = "COMPUTE"

            with m.State("COMPUTE"):
                with m.Switch(pos):
                    for k in range(dw):
                        with m.Case(k):
                            m.d.sync += acc[k].eq(adder_sum)

                with m.If(at_end | (is_past_pp & is_carry_z)):
                    with m.If(last_pass):
                        m.next = "DONE"
                    with m.Else():
                        m.d.sync += [
                            mplier[:-1].eq(mplier[1:]),
                            mplier[-1:].eq(0),
                            j_cnt.eq(0),
                            carry.eq(0),
                            i_cnt.eq(i_cnt + 1),
                        ]
                with m.Else():
                    m.d.sync += [
                        j_cnt.eq(j_cnt + 1),
                        carry.eq(adder_carry),
                    ]

            with m.State("DONE"):
                m.d.comb += self.done.eq(1)
                m.next = "IDLE"

        # Output: truncated result + overflow
        m.d.comb += self.out.eq(acc[trunc:trunc + width + radix])

        return m

