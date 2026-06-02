# Vendored from Serge Rabyking's Amaranth HDL implementation of the Setun-1958
# computer (the Setun-HDL project). One-off snapshot for the ttmul Tiny Tapeout
# design — not synced with upstream; see gen/ternary/__init__.py.
"""
Ternary arithmetic and conversion utilities.

Provides the balanced-ternary full adder used by the ttmul datapath. The
upstream Setun-HDL module also defines half/4-input adders and a ripple
TernaryAdder; those are unused here and have been trimmed.
"""

from amaranth import Cat

from .trit import Trit

def trit_add3(a, b, c):
    """
    Full adder: 3 trits → (sum, carry). Karnaugh-optimized.

    Takes inputs with .p and .n fields, returns (Trit, Trit).
    Pure combinational — no Module needed. ~22 gates, depth ~4.
    """
    ap, an = a.p, a.n
    bp, bn = b.p, b.n
    cp, cn = c.p, c.n

    p_in_bc = bp | cp
    p_bc = bp & cp
    n_in_bc = bn | cn
    n_bc = bn & cn

    p_any = ap | p_in_bc
    n_any = an | n_in_bc
    p2 = (ap & p_in_bc) | p_bc
    n2 = (an & n_in_bc) | n_bc
    p3 = ap & p_bc
    n3 = an & n_bc

    carry_p = p2 & ~n_any
    carry_n = n2 & ~p_any

    sum_p = (p_any & ~p2 & ~n_any) | (p2 & n_any) | (~p_any & n2 & ~n3)
    sum_n = (n_any & ~n2 & ~p_any) | (n2 & p_any) | (~n_any & p2 & ~p3)

    return Trit(Cat(sum_p, sum_n)), Trit(Cat(carry_p, carry_n))


