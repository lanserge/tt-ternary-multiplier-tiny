"""
Tiny Tapeout balanced-ternary multiplier — tt_um_ttmul.

Binary-serial in → balanced-ternary serial multiply → binary-serial out.
Reuses the proven Setun-HDL building blocks:

    StreamingBinaryToTernary   binary bits → balanced ternary (Horner, on the fly)
    TernarySerialMultiplier    full 2*width-trit product (radix=width → no truncation)
    SerialTernaryToBinary      balanced ternary → binary (Horner, MST→LST)

The whole datapath runs on the Tiny Tapeout `clk`; the host (RP2040 on the TT
demo board, or cocotb) steps the clock and toggles the control pins one bit at
a time. The two operands have their own serial data pins and are shifted in
together under one strobe.

Pin map (active high control, sampled on the rising edge while asserted):

    ui_in[0]  sdi_a serial data in, operand A (MSB first, two's complement)
    ui_in[1]  sdi_b serial data in, operand B (MSB first, two's complement)
    ui_in[2]  wr    shift-in strobe (shifts one bit of A and B per asserted clk)
    ui_in[3]  go    start multiply (pulse after both operands are loaded)
    ui_in[4]  rd    shift-out strobe (advance to next result bit)

    uo_out[0] sdo   serial data out (result bit, MSB first, two's complement)
    uo_out[1] busy  computing (convert/multiply/convert in progress)
    uo_out[2] ready result available, drive rd to read it out
    uo_out[3] done  pulses high in the cycle the last result bit is shifted out

Shift TOTAL_BITS bits of A and B in together (sdi_a/sdi_b + wr), pulse `go`,
wait for `ready`, then clock `rd` BIN_OUT times to read the product.
"""

from amaranth import (
    Module, Signal, ClockDomain, ClockSignal, ResetSignal, Cat, Elaboratable,
)

from ternary.converter import (
    StreamingBinaryToTernary, SerialTernaryToBinary, binary_width_for_trits,
)
from ternary.multiplier import TernarySerialMultiplier
from ternary.trit import TritWord


class TTMul(Elaboratable):
    """Tiny Tapeout top-level for the serial ternary multiplier.

    Parameters:
        width: operand size in trits (default 9 = Setun word).
    """

    def __init__(self, width: int = 6, op_bits: int = 8, out_bits: int = 16):
        self.width = width            # trits per operand (6 covers 8-bit signed)
        self.op_bits = op_bits        # binary bits per operand (two's complement)
        self.out_bits = out_bits      # binary bits of the product output
        self.total_bits = op_bits     # operand serial-load length (no padding)
        self.prod_trits = 2 * width   # full product
        self.bin_out = out_bits       # result bits

        # Tiny Tapeout standard port set.
        self.ui_in = Signal(8)
        self.uo_out = Signal(8)
        self.uio_in = Signal(8)
        self.uio_out = Signal(8)
        self.uio_oe = Signal(8)
        self.ena = Signal()
        self.clk = Signal()
        self.rst_n = Signal()

    @property
    def ports(self):
        return [
            self.clk, self.rst_n, self.ena,
            self.ui_in, self.uo_out,
            self.uio_in, self.uio_out, self.uio_oe,
        ]

    def elaborate(self, platform):
        m = Module()

        # Drive the sync domain from the TT clk / active-low reset.
        m.domains += ClockDomain("sync")
        m.d.comb += [
            ClockSignal("sync").eq(self.clk),
            ResetSignal("sync").eq(~self.rst_n),
        ]

        width = self.width
        total_bits = self.total_bits
        bin_out = self.bin_out

        # --- Control / data pins ---
        sdi_a = self.ui_in[0]
        sdi_b = self.ui_in[1]
        wr = self.ui_in[2]
        go = self.ui_in[3]
        rd = self.ui_in[4]

        sdo = Signal()
        busy = Signal()
        ready = Signal()
        done = Signal()
        m.d.comb += self.uo_out.eq(Cat(sdo, busy, ready, done))

        # uio unused (all inputs / hi-Z).
        m.d.comb += [self.uio_out.eq(0), self.uio_oe.eq(0)]

        # --- Datapath submodules ---
        convA = StreamingBinaryToTernary(
            ternary_width=width, binary_width=self.op_bits, total_bits=total_bits)
        convB = StreamingBinaryToTernary(
            ternary_width=width, binary_width=self.op_bits, total_bits=total_bits)

        # Full product: radix=width makes trunc=0 → out = acc[0:2*width].
        m.submodules.mul = mul = TernarySerialMultiplier(width=width, radix=width)
        m.submodules.t2b = t2b = SerialTernaryToBinary(
            ternary_width=self.prod_trits, binary_width=self.out_bits)

        # Latched product (mul.out is stable after DONE, but latch for safety).
        product = TritWord(self.prod_trits, name="product")

        # Result shift register, MSB-first out.
        result = Signal(bin_out)
        out_cnt = Signal(range(bin_out + 1))

        # Both operands shift in together on their own data pins. `wr` is only
        # pulsed during the LOAD phase, and the converters are re-armed in ARM.
        m.d.comb += [convA.inp.eq(sdi_a), convB.inp.eq(sdi_b)]
        convA.step(m, bit_valid=wr)
        convB.step(m, bit_valid=wr)

        # Multiplier operands (latched inside mul on start).
        m.d.comb += [
            mul.a.eq(convA.out),
            mul.b.eq(convB.out),
            mul.c.eq(0),
        ]
        m.d.comb += t2b.inp.eq(product)

        bit_cnt = Signal(range(total_bits + 1))

        with m.FSM(name="ctrl"):
            with m.State("LOAD"):
                with m.If(wr):
                    m.d.sync += bit_cnt.eq(bit_cnt + 1)
                    with m.If(bit_cnt == total_bits - 1):
                        m.d.sync += bit_cnt.eq(0)
                        m.next = "WAIT_GO"

            with m.State("WAIT_GO"):
                m.d.comb += busy.eq(1)
                with m.If(go):
                    m.next = "MUL_START"

            with m.State("MUL_START"):
                m.d.comb += [busy.eq(1), mul.start.eq(1)]
                m.next = "MUL_WAIT"

            with m.State("MUL_WAIT"):
                m.d.comb += busy.eq(1)
                with m.If(mul.done):
                    m.d.sync += product.eq(mul.out)
                    m.next = "T2B"

            with m.State("T2B"):
                m.d.comb += busy.eq(1)
                t2b.step(m)
                with m.If(t2b.is_done()):
                    m.d.sync += [result.eq(t2b.out), out_cnt.eq(0)]
                    m.next = "READY"

            with m.State("READY"):
                m.d.comb += [ready.eq(1), sdo.eq(result[bin_out - 1])]
                with m.If(rd):
                    m.d.sync += [
                        result.eq(result << 1),
                        out_cnt.eq(out_cnt + 1),
                    ]
                    with m.If(out_cnt == bin_out - 1):
                        m.d.comb += done.eq(1)
                        m.next = "ARM"

            with m.State("ARM"):
                # Reset the converters before the next operation. Without this
                # the StreamingBinaryToTernary stages keep done=1 and ignore
                # new input, replaying the previous operands.
                convA.ack(m)
                convB.ack(m)
                t2b.ack(m)
                m.d.sync += bit_cnt.eq(0)
                m.next = "LOAD"

        return m


def build_verilog(width: int = 6, op_bits: int = 8, out_bits: int = 16,
                  name: str = "tt_um_ttmul") -> str:
    """Return synthesizable Verilog for the TT top module."""
    from amaranth.back import verilog
    top = TTMul(width=width, op_bits=op_bits, out_bits=out_bits)
    # emit_src=False keeps absolute source paths out of the committed Verilog.
    return verilog.convert(top, name=name, ports=top.ports, emit_src=False)


if __name__ == "__main__":
    import sys
    width = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    sys.stdout.write(build_verilog(width=width))
