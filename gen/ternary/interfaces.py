# Vendored from Serge Rabyking's Amaranth HDL implementation of the Setun-1958
# computer (the Setun-HDL project). One-off snapshot for the ttmul Tiny Tapeout
# design — hand-trimmed; not synced with upstream; see gen/ternary/__init__.py.
"""
Component signatures needed by the ttmul design.

Trimmed vendored subset of Setun-HDL's interfaces.py — only the
TransactionSignature base and the MultiplierSignature used by
TernarySerialMultiplier. The full upstream file also defines ALU / shifter /
normalizer / memory / IO signatures (and IOPortSignature pulls in
setun1958.constants); none of those are needed here, so they are omitted to
keep this package self-contained.
"""

from amaranth.lib.wiring import Signature, In, Out

from .trit import TritArrayLayout


class TransactionSignature(Signature):
    """Signature with start/done handshake for multi-cycle operations.

    Adds start (Out, 1-bit) and done (In, 1-bit) to any member dict.
    CPU pulses start=1 for one cycle; component self-steps and asserts
    done=1 when result is valid.
    """

    def __init__(self, members=None):
        if members is None:
            members = {}
        super().__init__({**members, "start": Out(1), "done": In(1)})


class MultiplierSignature(TransactionSignature):
    """
    Interface for ternary multiplier with truncation at radix.

    Computes: truncate(a × b) + c

    The product a×b is truncated at (width - radix) trits from the bottom,
    then c is added. Output is (width + radix) trits: the width-trit result
    plus radix overflow trits for halt detection.

    Ports:
        a, b: Operands (width trits each)
        c: Addend (width trits, same radix as result)
        out: Result (width + radix trits): out[:width] = result, out[width:] = overflow
    """

    def __init__(self, width=9, radix=2):
        self.radix = radix
        super().__init__({
            "a": Out(TritArrayLayout(width)),
            "b": Out(TritArrayLayout(width)),
            "c": Out(TritArrayLayout(width)),
            "out": In(TritArrayLayout(width + radix)),
        })
