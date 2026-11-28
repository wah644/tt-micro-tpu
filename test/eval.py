# SPDX-FileCopyrightText: © 2026 Wahaj Ahmed
# SPDX-License-Identifier: Apache-2.0
"""Quantitative evaluation (RTL only): matrix cycles, PE active fraction and
multiplier switching activity with zero-skip on/off.

    make -B COCOTB_TEST_MODULES=eval            # novel design (default build)
    make -B COCOTB_TEST_MODULES=eval P_MIXED=0 P_ZSKIP=0   # INT4 baseline

Results are written to eval_results.json next to this file.
"""
import json
import os
import random

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge

from tpu_host import TPUHost, ST_BUSY
from tpu_model import TPUModel

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eval_results.json")


def pe_handles(dut):
    arr = dut.user_project.u_array
    pes = [arr.pe00, arr.pe01, arr.pe10, arr.pe11]
    out = []
    for pe in pes:
        for blk in ("g_mask", "g_base", "g_bricks"):
            try:
                g = getattr(pe, blk)
                out.append((pe, g))
                break
            except AttributeError:
                continue
    return out


class Activity:
    """counts PE-active cycles and bit toggles on every PE's multiplier inputs"""

    def __init__(self, dut):
        self.dut = dut
        self.pes = pe_handles(dut)
        self.reset()

    def reset(self):
        self.active = 0
        self.valid = 0
        self.toggles = 0
        self.prev = None

    def _mult_inputs(self):
        vals = []
        for pe, g in self.pes:
            for name in ("a_iso", "in_hh", "in_hl", "in_lh", "in_ll"):
                try:
                    vals.append(int(getattr(g, name).value))
                except (AttributeError, ValueError):
                    pass
        return vals

    async def run(self):
        while True:
            await RisingEdge(self.dut.clk)
            for pe, g in self.pes:
                try:
                    self.active += int(pe.st_active.value)
                    self.valid += int(pe.vld_in.value)
                except ValueError:
                    pass
            cur = self._mult_inputs()
            if self.prev is not None:
                self.toggles += sum(bin(a ^ b).count("1") for a, b in zip(cur, self.prev))
            self.prev = cur


@cocotb.test()
async def eval_activity_and_cycles(dut):
    h = TPUHost(dut)
    await h.start()
    p = await h.detect_params()
    m = TPUModel(p)
    act = Activity(dut)
    cocotb.start_soon(act.run())
    rnd = random.Random(2026)
    M = 1 if p.mrows == 1 else 2
    results = {"params": repr(p), "sparsity": {}}

    await h.config(M)
    m.config(M)
    T = min(2, p.wdepth)

    # --- PE active fraction and multiplier switching vs sparsity ---
    # The SAME weights and activation stream are replayed with zero-skip on
    # and off, so the difference is caused only by the operand isolation.
    for wzero in (0.0, 0.5):                        # fraction of pruned (zero) weights
        for zfrac in (0.0, 0.25, 0.5, 0.75):        # fraction of zero activation nibbles
            key = f"w{int(wzero * 100)}_a{int(zfrac * 100)}"
            results["sparsity"][key] = {}
            weights = [[0 if rnd.random() < wzero else rnd.randrange(1, 16) for _ in range(4)] for _ in range(T)]
            stream = []
            for _ in range(60):
                nib = [0 if rnd.random() < zfrac else rnd.randrange(1, 16) for _ in range(2)]
                stream.append((nib[1] << 4) | nib[0])
            for t in range(T):
                await h.load_w(t, weights[t], mask=(0x3 if t and p.mixed else 0))
            for zskip in ((1, 0) if p.zskip else (0,)):
                await h.config(M, zskip=zskip)
                act.reset()
                for i in range(0, len(stream) - M * T + 1, M * T):
                    await h.execute(0, T, stream[i:i + M * T])
                results["sparsity"][key][f"zskip{zskip}"] = dict(
                    pe_active=act.active, pe_valid=act.valid,
                    active_fraction=round(act.active / max(act.valid, 1), 3),
                    mult_input_toggles=act.toggles)
                dut._log.info(f"weights {wzero:.0%} zero, activations {zfrac:.0%} zero, zskip={zskip}: "
                              f"active {act.active}/{act.valid} ({act.active / max(act.valid, 1):.0%}), "
                              f"multiplier-input toggles {act.toggles}")

    # --- matrix cycles: K-chaining of T tiles vs drained jobs ---
    async def busy_count(coro):
        n = {"c": 0}

        async def w():
            while True:
                await FallingEdge(dut.clk)
                if h.status() & ST_BUSY:
                    n["c"] += 1
        task = cocotb.start_soon(w())
        await coro
        await h.wait_ready()
        task.cancel()
        return n["c"]

    acts = [rnd.randrange(256) for _ in range(M * T)]
    chained = await busy_count(h.execute(0, T, acts, wait=False))
    drained = 0
    for t in range(T):
        drained += await busy_count(h.execute(t, 1, acts[t * M:(t + 1) * M], acc=int(t > 0), wait=False))
    results["cycles"] = dict(M=M, T=T, chained_busy=chained, drained_busy=drained)
    dut._log.info(f"matrix cycles (M={M}, T={T}): chained {chained} busy cycles, drained {drained}")
    with open(OUT, "w") as f:
        json.dump(results, f, indent=2)
