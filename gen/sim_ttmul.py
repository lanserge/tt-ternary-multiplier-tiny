"""amaranth.sim check of the composed TTMul datapath.

The TT top has an external clk port driven combinationally onto the sync
domain, so we step `dut.clk` by hand (as the RP2040 / TT harness does) rather
than using Simulator.add_clock.
"""

import sys
from amaranth.sim import Simulator

from ttmul import TTMul


def run_cases(width, cases):
    """Run every (a, b) case back-to-back in a single reset session."""
    dut = TTMul(width=width)
    total_bits = dut.total_bits
    bin_out = dut.bin_out
    results = []

    async def tb(ctx):
        async def tick():
            ctx.set(dut.clk, 1)
            await ctx.delay(0.5e-6)
            ctx.set(dut.clk, 0)
            await ctx.delay(0.5e-6)

        def bit(value, i):
            return (value >> i) & 1  # value already two's complement masked

        async def shift_in(a, b):
            am = a & ((1 << total_bits) - 1)
            bm = b & ((1 << total_bits) - 1)
            for i in range(total_bits - 1, -1, -1):       # MSB first
                ctx.set(dut.ui_in, bit(am, i) | (bit(bm, i) << 1) | (1 << 2))
                await tick()                              # sdi_a, sdi_b, wr
            ctx.set(dut.ui_in, 0)
            await tick()

        # single reset, then many multiplies (exercises converter re-arm)
        ctx.set(dut.rst_n, 0)
        await tick()
        ctx.set(dut.rst_n, 1)
        await tick()

        for a, b in cases:
            await shift_in(a, b)
            ctx.set(dut.ui_in, 1 << 3)  # go
            await tick()
            ctx.set(dut.ui_in, 0)
            for _ in range(3000):
                if ctx.get(dut.uo_out[2]):  # ready
                    break
                await tick()
            else:
                raise AssertionError("never became ready")
            out = 0
            for _ in range(bin_out):
                out = (out << 1) | ctx.get(dut.uo_out[0])  # sdo, MSB first
                ctx.set(dut.ui_in, 1 << 4)  # rd
                await tick()
            ctx.set(dut.ui_in, 0)
            await tick()
            if out & (1 << (bin_out - 1)):
                out -= 1 << bin_out
            results.append(out)

    sim = Simulator(dut)
    sim.add_testbench(tb)
    sim.run()
    return results


if __name__ == "__main__":
    width = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    cases = [(3, 4), (-5, 7), (0, 123), (-12, -11), (50, 50), (97, -97),
             (127, 127), (-128, -128), (-128, 127), (127, -1), (1, -1)]
    fails = 0
    for (a, b), got in zip(cases, run_cases(width, cases)):
        exp = a * b
        ok = got == exp
        fails += not ok
        print(f"[{'OK ' if ok else 'FAIL'}] {a} * {b} = {got} (expected {exp})")
    print("ALL PASS" if not fails else f"{fails} FAILURES")
    sys.exit(1 if fails else 0)
