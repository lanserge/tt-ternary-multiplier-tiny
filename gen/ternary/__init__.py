"""Vendored balanced-ternary Amaranth primitives for the ttmul Tiny Tapeout build.

These blocks come from Serge Rabyking's Amaranth HDL implementation of the
Setun-1958 computer (the Setun-HDL project).

ONE-OFF SNAPSHOT — not a synced/maintained vendor. These files were copied
once to make this Tiny Tapeout repo self-contained; they are NOT kept in sync
with upstream. Re-copy by hand only if the tapeout RTL needs to change.

trit.py, adder.py, converter.py, multiplier.py are verbatim copies.
interfaces.py is a hand-trimmed subset (TransactionSignature + MultiplierSignature
only) to drop the upstream setun1958.constants dependency.
"""
