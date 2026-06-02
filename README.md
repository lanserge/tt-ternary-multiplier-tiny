![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# ttmul — Balanced Ternary Multiplier (Tiny Tapeout)

A serial **balanced-ternary integer multiplier** for Tiny Tapeout. Binary in,
binary out — but the multiply happens in balanced ternary (digits −1, 0, +1),
the way the Soviet **Setun-1958** computer did arithmetic.

```
 binary serial in                                                  binary serial out
 ui_in[0] sdi_a ─► StreamingBinaryToTernary A ─┐
                                                ├─► TernarySerialMultiplier ─► SerialTernaryToBinary ─► uo_out[0] sdo
 ui_in[1] sdi_b ─► StreamingBinaryToTernary B ─┘     (full 2·w-trit product)
```

Operands are two 8-bit signed numbers (−128..+127), each converted to 6 trits;
the 16-bit signed product is shifted out. See [docs/info.md](docs/info.md) for
the full datasheet and the pin-level protocol.

## Source

The RTL in [`src/project.v`](src/project.v) is **generated from Amaranth HDL**
under [`gen/`](gen/), which is **self-contained**: the proven balanced-ternary
blocks (`StreamingBinaryToTernary`, `TernarySerialMultiplier`,
`SerialTernaryToBinary`) are vendored in `gen/ternary/`, so regeneration needs
nothing outside this repo. Those blocks come from **Serge Rabyking's Amaranth
HDL implementation of the Setun-1958 computer** (the Setun-HDL project).

To regenerate the Verilog, see [`gen/README.md`](gen/README.md). The Tiny
Tapeout flow only consumes the committed `src/project.v`, so the Amaranth
toolchain is not needed to build or test the chip.

## Test

```bash
cd test
pip install -r requirements.txt   # cocotb 2.0.1 (use Python 3.12)
make                              # Icarus + cocotb RTL simulation
```

The cocotb test in [`test/test.py`](test/test.py) drives the serial protocol
with fixed and random operands, including `9841 × 9841 = 96 845 281` and
back-to-back multiplies.

## What is Tiny Tapeout?

Tiny Tapeout is an educational project that makes it easier and cheaper than
ever to get your digital and analog designs manufactured on a real chip. See
https://tinytapeout.com.

## Resources

- [FAQ](https://tinytapeout.com/faq/)
- [Digital design lessons](https://tinytapeout.com/digital_design/)
- [Join the community](https://tinytapeout.com/discord)
- [Submit your design to the next shuttle](https://app.tinytapeout.com/)
