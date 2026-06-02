# Verilog generator (Amaranth → src/project.v)

`src/project.v` is generated from the Amaranth wrapper here. The Tiny Tapeout
flow only uses the committed Verilog — you do **not** need this to build/test
the chip — but this is how to reproduce or modify the RTL.

This folder is **self-contained**: the balanced-ternary primitives are vendored
under `ternary/`, so regeneration does not depend on the Setun-HDL repo.

## Files

- `ttmul.py` — the `TTMul` Amaranth `Elaboratable` (top module `tt_um_ttmul`)
  plus `build_verilog()`. Composes three vendored blocks:
  `StreamingBinaryToTernary` ×2 → `TernarySerialMultiplier` → `SerialTernaryToBinary`.
- `sim_ttmul.py` — quick `amaranth.sim` smoke test of the composed datapath.
- `ternary/` — vendored Amaranth primitives (from Setun-HDL):
  `trit.py`, `adder.py`, `converter.py`, `multiplier.py`, `interfaces.py`
  (trimmed to the `TransactionSignature` / `MultiplierSignature` actually used).
- `pyproject.toml` / `uv.lock` — pin Amaranth so regenerated Verilog is reproducible.

## Regenerate

Everything runs from this folder with its own uv environment:

```bash
cd gen
uv sync                                  # one-time: install pinned Amaranth
uv run python ttmul.py > ../src/project.v   # default: width=6, 8-bit signed in, 16-bit out
uv run python sim_ttmul.py               # amaranth.sim smoke test (no Verilog toolchain)
```

## Notes

- The TT clock/reset are wired into the `sync` domain: `clk` drives the domain
  clock and the active-low `rst_n` drives the (active-high) domain reset.
- `radix=width` makes the multiplier emit the **full** `2·width`-trit product
  (no Setun fixed-point truncation); the MAC addend `c` is tied to 0.
