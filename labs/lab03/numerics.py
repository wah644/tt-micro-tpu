#!/usr/bin/env python3
"""Numerical error of INT4 / INT2 / mixed-precision GEMM on the Micro-TPU.

Random real-valued matrices are quantised the way a host would before
sending them to the chip (symmetric per-tensor scaling, round-to-nearest),
multiplied with the bit-exact golden model (test/tpu_model.py, verified
against the RTL by the cocotb suite) and compared with float64 GEMM.

usage: python3 labs/lab03/numerics.py   -> prints a table, writes numerics.json
"""
import json, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "test"))
from tpu_model import TPUModel, Params  # noqa: E402


def quant(x, bits, scale):
    q = round(x / scale)
    lo, hi = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    return max(lo, min(hi, q))


def run(prec_rows, trials=400, seed=1):
    """prec_rows[r] = bits used by weight/activation row r of the 2x2 tile (4 or 2)"""
    rnd = random.Random(seed)
    m = TPUModel(Params(mrows=1))
    m.config(1, zskip=1, sat=1)
    abs_err = rel_num = rel_den = 0.0
    for _ in range(trials):
        A = [rnd.gauss(0, 1) for _ in range(2)]                  # one activation row (K=2)
        W = [[rnd.gauss(0, 1) for _ in range(2)] for _ in range(2)]
        ref = [sum(A[k] * W[k][c] for k in range(2)) for c in range(2)]
        # per-row scales (activation and weight row r share row r's precision)
        qa, qw, sa, sw = [], [], [], []
        for r in range(2):
            b = prec_rows[r]
            qmax = (1 << (b - 1)) - 1
            s_a = max(abs(A[r]), 1e-9) / qmax
            s_w = max(abs(W[r][0]), abs(W[r][1]), 1e-9) / qmax
            sa.append(s_a); sw.append(s_w)
            qa.append(quant(A[r], b, s_a))
            qw.append([quant(W[r][c], b, s_w) for c in range(2)])
        # the chip computes sum_r qa[r]*qw[r][c]; each row has its own scale, so a host
        # would issue one row per job (or share scales). Here: per-row jobs, rescaled.
        out = [0.0, 0.0]
        for r in range(2):
            w4 = [0, 0, 0, 0]
            w4[0], w4[1] = qw[r][0], qw[r][1]                    # put row r into PE row 0
            mask = 0x3 if prec_rows[r] == 2 else 0x0
            m.load_w(0, w4, mask)
            m.execute(0, 1, [qa[r] & 0xF])
            for c in range(2):
                out[c] += m.bank[0][c] * sa[r] * sw[r]
        for c in range(2):
            abs_err += abs(out[c] - ref[c])
            rel_num += (out[c] - ref[c]) ** 2
            rel_den += ref[c] ** 2
    n = trials * 2
    return dict(mae=abs_err / n, rel_rms=(rel_num / rel_den) ** 0.5)


def main():
    rows = {"INT4/INT4 (baseline precision)": (4, 4),
            "INT4/INT2 (mixed: row 1 at INT2)": (4, 2),
            "INT2/INT2 (all INT2)": (2, 2)}
    res = {}
    print(f"{'configuration':36s} {'MAE':>8s} {'rel. RMS error':>15s}")
    for name, pr in rows.items():
        r = run(pr)
        res[name] = r
        print(f"{name:36s} {r['mae']:8.4f} {r['rel_rms']:14.1%}")
    with open(os.path.join(HERE, "numerics.json"), "w") as f:
        json.dump(res, f, indent=2)


if __name__ == "__main__":
    main()
