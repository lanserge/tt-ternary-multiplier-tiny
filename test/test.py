# SPDX-FileCopyrightText: © 2026 Serge Rabyking
# SPDX-License-Identifier: Apache-2.0
"""
Cocotb test for tt_um_ttmul — serial balanced-ternary integer multiplier.

Protocol (one bit per clk while the strobe is asserted):
  - shift TOTAL_BITS bits of operand A in (sdi + wr), MSB first, two's complement
  - shift TOTAL_BITS bits of operand B in
  - pulse go
  - wait for ready
  - shift BIN_OUT bits of the result out (rd), MSB first, two's complement
"""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

WIDTH = 6                                   # operand trits (covers 8-bit signed)
TOTAL_BITS = 8                              # operand load bits (8-bit two's complement)
PROD_TRITS = 2 * WIDTH                       # 12
BIN_OUT = 16                               # 8x8 signed product fits 16-bit signed

# Pin bit positions within ui_in / uo_out.
SDI_A, SDI_B, WR, GO, RD = 0, 1, 2, 3, 4
SDO, BUSY, READY, DONE = 0, 1, 2, 3

# Settle delay after a clock edge before sampling combinational outputs.
SETTLE_NS = 1


async def uo(dut):
    await Timer(SETTLE_NS, unit="ns")
    return int(dut.uo_out.value)


def to_twos(value, nbits):
    return value & ((1 << nbits) - 1)


def from_twos(value, nbits):
    if value & (1 << (nbits - 1)):
        value -= 1 << nbits
    return value


async def shift_in(dut, a, b):
    aw = to_twos(a, TOTAL_BITS)
    bw = to_twos(b, TOTAL_BITS)
    for i in range(TOTAL_BITS - 1, -1, -1):       # MSB first, both at once
        va = (aw >> i) & 1
        vb = (bw >> i) & 1
        dut.ui_in.value = (va << SDI_A) | (vb << SDI_B) | (1 << WR)
        await ClockCycles(dut.clk, 1)
    dut.ui_in.value = 0
    await ClockCycles(dut.clk, 1)


async def multiply(dut, a, b):
    await shift_in(dut, a, b)

    dut.ui_in.value = 1 << GO
    await ClockCycles(dut.clk, 1)
    dut.ui_in.value = 0

    for _ in range(4000):
        if (await uo(dut)) & (1 << READY):
            break
        await ClockCycles(dut.clk, 1)
    else:
        raise AssertionError("design never asserted ready")

    out = 0
    for _ in range(BIN_OUT):
        bit = ((await uo(dut)) >> SDO) & 1     # sample sdo (MSB first), settled
        out = (out << 1) | bit
        dut.ui_in.value = 1 << RD              # then advance to the next bit
        await ClockCycles(dut.clk, 1)
    dut.ui_in.value = 0
    await ClockCycles(dut.clk, 1)
    return from_twos(out, BIN_OUT)


@cocotb.test()
async def test_multiplier(dut):
    dut._log.info(f"WIDTH={WIDTH} TOTAL_BITS={TOTAL_BITS} BIN_OUT={BIN_OUT}")
    cocotb.start_soon(Clock(dut.clk, 10, unit="us").start())

    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)

    cases = [
        (3, 4), (-5, 7), (0, 123), (-12, -11), (50, 50),
        (97, -97), (127, 127), (-128, -128), (-128, 127), (127, -1), (1, -1),
    ]
    rng = random.Random(0x5E70)
    cases += [(rng.randint(-128, 127), rng.randint(-128, 127)) for _ in range(20)]

    for a, b in cases:
        got = await multiply(dut, a, b)
        assert got == a * b, f"{a} * {b}: got {got}, expected {a * b}"
        dut._log.info(f"OK  {a} * {b} = {got}")
