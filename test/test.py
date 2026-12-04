# SPDX-FileCopyrightText: © 2026 Wahaj Ahmed
# SPDX-License-Identifier: Apache-2.0
"""Self-checking cocotb regression for the Mixed-Precision 2x2 Micro-TPU.

Every test drives only the official Tiny Tapeout pins, so the same file runs
on the RTL (make) and on the gate-level netlist (make GATES=yes). Each
result, status flag and error code is compared with the Python golden model
in tpu_model.py. The bus monitor in tpu_host.py checks protocol invariants
(uio_oe all-in/all-out, no host/chip contention, ready/busy exclusive, ...)
on every clock cycle.
"""
import random

import cocotb
from cocotb.triggers import FallingEdge

from tpu_host import TPUHost, ST_READY, ST_BUSY, ST_DONE, ST_ERR, ST_RDV, ST_OVF, ST_MIX, ST_DRV, val
from tpu_model import (TPUModel, OP_NOP, OP_CFG, OP_LDW, OP_RSV, OP_EXE, OP_RD, OP_CLR, OP_DIAG,
                       PF_MASK, PF_INT2, PF_INT4, PF_INT8, ERR_BUSY, ERR_PREC, ERR_TILE, ERR_ACT,
                       ERR_LEN, ERR_PROTO, ERR_RD, ERR_BUS, err_str, sx)


# ----------------------------------------------------------------- helpers
async def setup(dut):
    h = TPUHost(dut)
    await h.start()
    p = await h.detect_params()
    dut._log.info(f"design parameters from DIAG: {p}")
    return h, TPUModel(p)


def ab(x0, x1):
    """activation byte: x0 -> array row 0, x1 -> array row 1"""
    return ((x1 & 0xF) << 4) | (x0 & 0xF)


async def check(h, m, label=""):
    """compare bank, DIAG registers and sticky status flags with the model"""
    got = await h.read_bank(m.M, m.p.accw)
    exp = [row[:] for row in m.bank[:m.M]]
    assert got == exp, f"{label}: bank {got} != model {exp}"
    d, e = await h.diag(), m.diag()
    if m.p.cntw:            # busy-cycle counter depends on host timing (pauses, gaps): not modelled
        d[5] = e[5]
    assert d == e, (f"{label}: DIAG {[hex(x) for x in d]} != model {[hex(x) for x in e]} "
                    f"(err {err_str(d[3])} vs {err_str(m.err)})")
    st = h.status()
    assert bool(st & ST_OVF) == m.ovf, f"{label}: ovf flag {bool(st & ST_OVF)} != {m.ovf}"
    assert bool(st & ST_MIX) == m.mix, f"{label}: mix flag {bool(st & ST_MIX)} != {m.mix}"
    assert bool(st & ST_DONE) == m.done, f"{label}: done flag {bool(st & ST_DONE)} != {m.done}"
    assert bool(st & ST_ERR) == (m.err != 0), f"{label}: err flag"
    assert st & ST_READY and not st & ST_BUSY, f"{label}: not idle ({st:#04x})"


async def load(h, m, tile, w4, mask=0, pf=PF_MASK):
    await h.load_w(tile, w4, mask, prec=pf)
    m.load_w(tile, w4, mask, pf)


async def run(h, m, t0, T, acts, acc=0, gaps=None):
    await h.execute(t0, T, acts, acc=acc, gaps=gaps)
    m.execute(t0, T, acts, acc=acc, cycles=None if not gaps else m.M * T + 4 + sum(gaps))


def two_element_job(m):
    """(M, T) of a job that streams exactly 2 activation bytes"""
    return (2, 1) if m.p.mrows >= 2 else (1, 2)


async def clear_all(h, m):
    await h.clear(bank=1, flags=1, cnt=1)
    m.clear(bank=1, flags=1, cnt=1)
    await h.wait_ready()


async def busy_cycles(h, coro):
    """run a coroutine that streams a job and count cycles with busy=1"""
    count = {"n": 0}

    async def watch():
        while True:
            await FallingEdge(h.dut.clk)
            if h.status() & ST_BUSY:
                count["n"] += 1
    w = cocotb.start_soon(watch())
    await coro
    await h.wait_ready()
    w.cancel()
    return count["n"]


# =================================================================== tests
@cocotb.test()
async def test_01_reset_and_idle(dut):
    """after reset: ready, bus released, defaults; NOP/idle garbage is ignored"""
    h, m = await setup(dut)
    assert h.status() == ST_READY, f"status after reset {h.status():#04x}"
    assert val(dut.uio_oe) == 0 and val(dut.uio_out) == 0
    await check(h, m, "after reset")
    # idle traffic: NOP opcode with random flags and random data bus values
    h.host_drive = True
    rnd = random.Random(1)
    for _ in range(40):
        dut.ui_in.value = rnd.randrange(0, 32)          # opcode 0 = NOP, any flags
        dut.uio_in.value = rnd.randrange(256)
        await h.idle()
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    h.host_drive = False
    await h.idle(2)
    assert h.status() == ST_READY
    await check(h, m, "after NOP traffic")


@cocotb.test()
async def test_02_gemm_2x2_golden(dut):
    """2x2 GEMM golden checks C = A x W (signed INT4), incl. negative weights"""
    h, m = await setup(dut)
    M = min(2, m.p.mrows)
    await h.config(M); m.config(M)
    cases = [
        ([[1, 2], [3, 4]], [[5, 6], [7, -8]]),
        ([[-8, -8], [-8, -8]], [[-8, -8], [-8, -8]]),      # largest positive sums (+128)
        ([[7, -8], [-1, 0]], [[-8, 7], [7, -8]]),          # mixed signs
        ([[0, 0], [0, 0]], [[3, -3], [5, 1]]),             # zero activations
        ([[1, 0], [0, 1]], [[-5, 4], [-2, 7]]),            # identity A
        ([[7, 7], [-8, -8]], [[7, -8], [7, -8]]),          # extremes
    ]
    rnd = random.Random(2)
    for _ in range(12):
        cases.append(([[rnd.randint(-8, 7) for _ in range(2)] for _ in range(2)],
                      [[rnd.randint(-8, 7) for _ in range(2)] for _ in range(2)]))
    for i, (A, W) in enumerate(cases):
        await load(h, m, 0, [W[0][0], W[0][1], W[1][0], W[1][1]])
        C = []
        for r0 in range(0, 2, M):           # one job for 2 rows, or one job per row
            await run(h, m, 0, 1, [ab(A[r][0], A[r][1]) for r in range(r0, r0 + M)])
            await check(h, m, f"GEMM case {i} A={A} W={W}")
            C += [row[:] for row in m.bank[:M]]
        assert C == TPUModel.gemm_reference(A, W), f"C={C} differs from the plain GEMM"
    dut._log.info(f"{len(cases)} GEMM cases match the golden model")


@cocotb.test()
async def test_03_exhaustive_products(dut):
    """every INT4 x INT4 and INT2 x INT2 product in every PE"""
    h, m = await setup(dut)
    M = min(2, m.p.mrows)
    await h.config(M); m.config(M)
    # ab(a,0) exercises array row 0 (PE00, PE01), ab(0,a) array row 1 (PE10, PE11)
    for w in range(16):
        await load(h, m, 0, [w, w, w, w], mask=0)
        for a in range(16):
            for elems in ([ab(a, 0), ab(0, a)],) if M == 2 else ([ab(a, 0)], [ab(0, a)]):
                await run(h, m, 0, 1, elems)
                want = sx(a, 4) * sx(w, 4)
                assert all(row == [want, want] for row in m.bank[:M])
                got = await h.read_bank(M, m.p.accw)
                assert got == m.bank[:M], f"INT4 {sx(a, 4)}*{sx(w, 4)}: got {got}"
    if m.p.mixed and m.p.wdepth > 1:
        for w in range(4):
            await load(h, m, 1, [w, w, w, w], mask=0xF)
            for a in range(4):
                for elems in ([ab(a, 0), ab(0, a)],) if M == 2 else ([ab(a, 0)], [ab(0, a)]):
                    await run(h, m, 1, 1, elems)
                    got = await h.read_bank(M, m.p.accw)
                    assert got == m.bank[:M], f"INT2 {sx(a, 2)}*{sx(w, 2)}: got {got}"
    await check(h, m, "exhaustive")


@cocotb.test()
async def test_04_per_pe_precision(dut):
    """all 16 per-PE precision masks + precision-field overrides; row mismatch flag"""
    h, m = await setup(dut)
    if not m.p.mixed:
        dut._log.info("baseline build: INT2 requests must be rejected")
        await h.load_w(0, [1, 2, 3, 4], mask=0x5)
        m.load_w(0, [1, 2, 3, 4], 0x5)
        await check(h, m, "baseline rejects INT2")
        return
    M = min(2, m.p.mrows)
    await h.config(M); m.config(M)
    rnd = random.Random(4)
    for mask in range(16):
        w4 = [rnd.randrange(16) for _ in range(4)]
        acts = [rnd.randrange(256) for _ in range(M)]
        await load(h, m, 0, w4, mask=mask)
        await run(h, m, 0, 1, acts)
        row_mismatch = ((mask ^ (mask >> 1)) & 1) or (((mask >> 2) ^ (mask >> 3)) & 1)
        assert m.mix == bool(row_mismatch)
        await check(h, m, f"mask {mask:04b}")
    for pf in (PF_INT2, PF_INT4):          # precision field overrides the header mask
        t = m.p.wdepth - 1
        await load(h, m, t, [rnd.randrange(16) for _ in range(4)], mask=0x6, pf=pf)
        await run(h, m, t, 1, [rnd.randrange(256) for _ in range(M)])
        await check(h, m, f"precision field {pf}")


@cocotb.test()
async def test_05_tile_chaining_wavefront(dut):
    """K-chaining over 2 tiles with different precisions: the PEs switch weight
    and precision mid-stream (no drain) and the result equals the drained version"""
    h, m = await setup(dut)
    if m.p.wdepth < 2:
        return
    M = m.p.mrows
    await h.config(M); m.config(M)
    rnd = random.Random(5)
    for trial in range(6):
        masks = [0x0, 0xF] if trial == 0 else [rnd.randrange(16) if m.p.mixed else 0 for _ in range(2)]
        if not m.p.mixed:
            masks = [0, 0]
        for t in range(2):
            await load(h, m, t, [rnd.randrange(16) for _ in range(4)], mask=masks[t])
        acts = [rnd.randrange(256) for _ in range(2 * M)]
        # chained: one job, T=2
        n = await busy_cycles(h, h.execute(0, 2, acts, wait=False))
        m.execute(0, 2, acts)
        chained = [r[:] for r in m.bank[:M]]
        assert n == 2 * M + 4, f"chained job busy {n} cycles, expected {2 * M + 4}"
        await check(h, m, f"chained trial {trial} masks {masks}")
        # drained reference: two jobs, the second accumulates
        n1 = await busy_cycles(h, h.execute(0, 1, acts[:M], wait=False))
        n2 = await busy_cycles(h, h.execute(1, 1, acts[M:], acc=1, wait=False))
        m.execute(0, 1, acts[:M]); m.execute(1, 1, acts[M:], acc=1)
        assert m.bank[:M] == chained, "chained result differs from drained accumulation"
        await check(h, m, f"drained trial {trial}")
        if trial == 0:
            dut._log.info(f"M={M}, K-chain of 2 tiles: {n} busy cycles chained vs {n1 + n2} drained")


@cocotb.test()
async def test_06_partial_sum_overflow(dut):
    """accumulator overflow: saturation to +/-2^(ACCW-1) with sat_en, wrap without; sticky ovf"""
    h, m = await setup(dut)
    lim = 1 << (m.p.accw - 1)
    for sat in (1, 0):
        for sign in (+1, -1):
            await clear_all(h, m)
            M = min(2, m.p.mrows)
            await h.config(M, sat=sat); m.config(M, sat=sat)
            a = -8 if sign > 0 else 7                       # (-8)(-8)=+64 ; (7)(-8)=-56
            await load(h, m, 0, [-8, -8, -8, -8])
            per_job = 2 * a * -8
            jobs = min(lim // abs(per_job) + 3, 40)
            for j in range(jobs):
                await run(h, m, 0, 1, [ab(a, a)] * M, acc=int(j > 0))
            if m.p.accw == 12:
                assert m.ovf, "test should have overflowed"
            await check(h, m, f"overflow sat={sat} sign={sign}")
    await clear_all(h, m)
    assert not h.status() & ST_OVF, "CLEAR must reset the overflow flag"


@cocotb.test()
async def test_07_zero_skip_equivalence(dut):
    """zero-operand isolation never changes the numbers"""
    h, m = await setup(dut)
    rnd = random.Random(7)
    await load(h, m, 0, [0, 5, -3, 0], mask=0)
    await load(h, m, 1, [0, 2, 0, 1], mask=0xF if m.p.mixed else 0)
    M = min(2, m.p.mrows)
    T = min(2, m.p.wdepth)
    for z in (1, 0):
        await h.config(M, zskip=z); m.config(M, zskip=z)
        for _ in range(8):
            acts = [rnd.choice([0x00, 0x0F, 0xF0, rnd.randrange(256)]) for _ in range(M * T)]
            await run(h, m, 0, T, acts)
            await check(h, m, f"zskip={z}")


@cocotb.test()
async def test_08_load_execute_interlocks(dut):
    """commands that would disturb a running job are refused with ERR_BUSY"""
    h, m = await setup(dut)
    M, T = two_element_job(m)
    await h.config(M); m.config(M)
    await load(h, m, 0, [1, -2, 3, -4])
    if T > 1:
        await load(h, m, 1, [-6, 5, 0, 7], mask=0x3 if m.p.mixed else 0)
    acts = [ab(3, -5), ab(-7, 2)]
    hdr = (T - 1) << 2                         # t0=0, acc=0
    # header + first activation byte, packet left open -> job is busy, waiting
    await h.send(OP_EXE, [hdr, acts[0]], last=False)
    await h.idle(2)
    assert h.status() & ST_BUSY, "job should be busy while its stream is open"
    await h.load_w(0, [7, 7, 7, 7])            # must not overwrite weights in use
    await h.config(1)                          # must not change M mid-job
    # a second EXEC header (start=1) is refused; note that bytes WITHOUT start
    # would legitimately continue the open stream, so only the header is sent
    await h.send(OP_EXE, [hdr])
    # READ while busy: refused, and the chip must not turn the bus around
    h.host_drive = False
    dut.ui_in.value = h._ui(OP_RD, start=1, valid=1)
    await h.idle()
    dut.ui_in.value = h._ui(OP_NOP)
    for _ in range(4):
        assert val(dut.uio_oe) == 0, "READ while busy must not drive the bus"
        await h.idle()
    m.err |= ERR_BUSY
    # finish the original stream
    await h.send(OP_EXE, [acts[1]], start=False, last=True)
    await h.wait_ready()
    m.execute(0, T, acts)
    await check(h, m, "interlocks")
    assert m.err == ERR_BUSY
    # EXEC on a tile that is not loaded
    await clear_all(h, m)
    await h.clear(bank=0, flags=0, cnt=0, inval=1); m.clear(inval=1)
    await h.execute(0, T, acts)
    m.execute(0, T, acts)
    await check(h, m, "exec on unloaded tile")
    assert m.err == ERR_TILE


@cocotb.test()
async def test_09_malformed_commands(dut):
    """every malformed packet sets the documented error bit and has no side effect"""
    h, m = await setup(dut)
    D = m.p.wdepth

    async def case(label, expect):
        await h.wait_ready()
        await check(h, m, label)
        assert m.err == expect, f"{label}: model err {err_str(m.err)} expected {err_str(expect)}"
        await clear_all(h, m)

    M, T = two_element_job(m)
    await h.config(M); m.config(M)
    await load(h, m, 0, [1, 2, 3, 4])
    await h.send(OP_RSV, [0x12]); m.err |= ERR_PROTO
    await case("reserved opcode", ERR_PROTO)
    await h.load_w(1, [1, 1, 1, 1], prec=PF_INT8); m.load_w(1, [1, 1, 1, 1], 0, PF_INT8)
    await case("INT8 precision request", ERR_PREC)
    await h.load_w(D, [1, 1, 1, 1]); m.load_w(D, [1, 1, 1, 1])
    await case("tile index out of range", ERR_TILE)
    await h.send(OP_LDW, [0x10, 0x11]); m.err |= ERR_PROTO; m.tile_valid[1] = False
    await case("short LOAD_W", ERR_PROTO)
    await h.execute(1, 1, [1, 2]); m.execute(1, 1, [1, 2])
    await case("EXEC on half-loaded tile", ERR_TILE)
    await h.send(OP_LDW, [0x10, 0x21, 0x43, 0x99]); m.load_w(1, [1, 2, 3, 4]); m.err |= ERR_LEN
    await case("long LOAD_W", ERR_LEN)
    await h.send(OP_CFG, [0x05], start=False); m.err |= ERR_PROTO
    await case("byte without start (orphan)", ERR_PROTO)
    await h.send(OP_CFG, [0x0E]); m.config(None, byte=0x0E)
    await case("CONFIG with M=3 > MROWS", ERR_ACT if m.p.mrows < 3 else 0)
    await h.send(OP_CFG, [0x0C, 0x0D]); m.config(None, byte=0x0C); m.err |= ERR_LEN
    await case("CONFIG two bytes", ERR_LEN)
    await h.config(M); m.config(M)
    await h.execute(0, T, [ab(1, 1)]); m.execute(0, T, [ab(1, 1)])
    await case("short EXEC stream", ERR_ACT)
    await h.execute(0, T, [ab(2, 3), ab(4, 5), 0x77]); m.execute(0, T, [ab(2, 3), ab(4, 5), 0x77])
    await case("long EXEC stream", ERR_LEN)
    await h.execute(D - 1, 2, [1, 2, 3, 4]); m.execute(D - 1, 2, [1, 2, 3, 4])
    await case("EXEC tiles beyond WDEPTH", ERR_TILE)
    raw = await h.read_session(OP_RD, 2 * m.M * ((m.p.accw + 7) // 8), extra_pops=2)
    assert raw[-1] == 0, "bytes past the end read as 0"
    m.err |= ERR_RD
    await case("READ past the end", ERR_RD)
    await h.send(OP_LDW, [0x00, 0x55], last=False)      # interrupted by CONFIG
    await h.config(1); m.config(1); m.err |= ERR_PROTO; m.tile_valid[0] = False
    await case("LOAD_W interrupted by another packet", ERR_PROTO)
    await h.send(OP_CLR, [0x00, 0x00]); m.err |= ERR_LEN
    await case("CLEAR two bytes", ERR_LEN)


@cocotb.test()
async def test_10_bus_turnaround_and_contention(dut):
    """turnaround timing, bus release, and a deliberately colliding host"""
    h, m = await setup(dut)
    # read_session() itself asserts the dead turnaround cycle; release timing:
    h.host_drive = False
    dut.ui_in.value = h._ui(OP_DIAG, start=1, valid=1)
    await h.idle()
    dut.ui_in.value = h._ui(OP_DIAG)
    while val(dut.uio_oe) != 0xFF:
        await h.idle()
    assert h.status() & ST_DRV and h.status() & ST_RDV
    assert val(dut.uio_out) == 0x54, "first DIAG byte is the signature"
    dut.ui_in.value = h._ui(OP_NOP)              # opcode change releases the bus
    await h.idle(1 + m.p.inreg)                  # +1 cycle when inputs are registered
    assert val(dut.uio_oe) == 0, "chip must release uio right after the opcode changes"
    await h.idle()
    # a misbehaving host writes while the chip drives: byte refused, ERR_BUS
    dut.ui_in.value = h._ui(OP_DIAG, start=1, valid=1)
    await h.idle()
    dut.ui_in.value = h._ui(OP_DIAG)
    while val(dut.uio_oe) != 0xFF:
        await h.idle()
    h.allow_contention = True
    h.host_drive = True
    dut.ui_in.value = h._ui(OP_CFG, start=1, last=1, valid=1)
    dut.uio_in.value = 0x00                      # would set M=1, zskip=0, sat=0
    assert val(dut.uio_oe) == 0xFF, "the host is now colliding with the chip"
    await h.idle()
    dut.ui_in.value = h._ui(OP_NOP)
    h.host_drive = False
    dut.uio_in.value = 0
    await h.idle(2)
    h.allow_contention = False
    m.err |= ERR_BUS                             # the chip must have detected it
    await check(h, m, "contention")              # CONFIG must not have been applied
    # a read session aborts an open write packet
    await clear_all(h, m)
    await h.send(OP_LDW, [0x00, 0x11], last=False)
    await h.diag()
    m.err |= ERR_PROTO
    await check(h, m, "read aborts open packet")


@cocotb.test()
async def test_11_random_regression(dut):
    """150 randomised legal transactions with functional coverage"""
    h, m = await setup(dut)
    rnd = random.Random(0xC0FFEE)
    D, MR = m.p.wdepth, m.p.mrows
    cov = {k: set() for k in ("mask", "M", "T", "acc", "zskip", "sat", "pf")}
    events = dict(ovf=0, mix=0, neg=0, zero_act=0, extreme=0, gaps=0, jobs=0)

    def rand_nib():
        r = rnd.random()
        return 0 if r < 0.25 else rnd.choice([7, 8]) if r < 0.4 else rnd.randrange(16)

    for t in range(D):
        await load(h, m, t, [rand_nib() for _ in range(4)], mask=rnd.randrange(16) if m.p.mixed else 0)
    while events["jobs"] < 150:
        r = rnd.random()
        if r < 0.25:
            t = rnd.randrange(D)
            pf = rnd.choice([PF_MASK, PF_MASK, PF_INT2, PF_INT4]) if m.p.mixed else PF_MASK
            mask = rnd.randrange(16) if m.p.mixed else 0
            await load(h, m, t, [rand_nib() for _ in range(4)], mask=mask, pf=pf)
            cov["pf"].add(pf)
            cov["mask"].add(m._mask(mask, pf))
        elif r < 0.37:
            M, z, s = rnd.randint(1, MR), rnd.randint(0, 1), rnd.randint(0, 1)
            await h.config(M, zskip=z, sat=s); m.config(M, zskip=z, sat=s)
            cov["zskip"].add(z)
            cov["sat"].add(s)
        elif r < 0.42:
            b = rnd.randint(0, 1)
            await h.clear(bank=b, flags=1, cnt=1)
            m.clear(bank=b, flags=1, cnt=1)
            await h.wait_ready()
        else:
            T = rnd.randint(1, min(D, 4))
            t0 = rnd.randint(0, D - T)
            acts = [(rand_nib() << 4) | rand_nib() for _ in range(m.M * T)]
            acc = rnd.randint(0, 1)
            gaps = [rnd.choice([0, 0, 0, 1, 2]) for _ in acts]
            events["gaps"] += sum(gaps)
            await run(h, m, t0, T, acts, acc=acc, gaps=gaps)
            events["jobs"] += 1
            cov["M"].add(m.M)
            cov["T"].add(T)
            cov["acc"].add(acc)
            events["ovf"] += m.ovf
            events["mix"] += m.mix
            events["neg"] += any(v < 0 for row in m.bank for v in row)
            events["zero_act"] += any((a & 0xF) == 0 or (a >> 4) == 0 for a in acts)
            events["extreme"] += any((a & 0xF) in (7, 8) for a in acts)
            await check(h, m, f"random job {events['jobs']}")
            if m.ovf:
                await clear_all(h, m)
    dut._log.info("functional coverage: " + ", ".join(f"{k}={sorted(v)}" for k, v in cov.items()))
    dut._log.info("events: " + ", ".join(f"{k}={v}" for k, v in events.items()))
    assert cov["T"] >= set(range(1, min(D, 4) + 1)) and cov["M"] >= set(range(1, MR + 1))
    assert events["neg"] and events["zero_act"]
    if m.p.mixed:
        assert events["mix"]


@cocotb.test()
async def test_12_abort_and_reset(dut):
    """CLEAR-abort mid-stream drains safely; reset mid-job returns to defaults"""
    h, m = await setup(dut)
    M, T = two_element_job(m)
    await h.config(M); m.config(M)
    for t in range(T):
        await load(h, m, t, [3, 3, 3, 3])
    hdr = (T - 1) << 2
    await h.send(OP_EXE, [hdr, ab(5, 5)], last=False)
    await h.idle(2)
    assert h.status() & ST_BUSY
    await h.clear(bank=1, flags=1, cnt=1, abort=1)
    m.clear(bank=1, flags=1, cnt=1)
    m.err |= ERR_PROTO                          # the CLEAR interrupted the EXEC packet
    for _ in range(8):
        if not h.status() & ST_BUSY:
            break
        await h.idle()
    assert not h.status() & ST_BUSY, "abort must end the job"
    m.done = False
    await check(h, m, "after abort")
    await clear_all(h, m)
    await run(h, m, 0, T, [ab(1, 2), ab(3, 4)])
    await check(h, m, "job after abort")
    # reset in the middle of a stream
    await h.send(OP_EXE, [hdr, ab(7, 7)], last=False)
    await h.idle(2)
    await h.reset(cycles=3)
    m.reset()
    assert h.status() == ST_READY
    await check(h, m, "after mid-job reset")
    # deselecting the design (ena=0) holds it in reset, like rst_n
    for t in range(T):
        await load(h, m, t, [2, 2, 2, 2])
    await h.send(OP_EXE, [hdr, ab(6, 6)], last=False)
    await h.idle(2)
    assert h.status() & ST_BUSY
    dut.ena.value = 0
    await h.idle(3)
    dut.ena.value = 1
    dut.ui_in.value = 0
    await h.idle(4)
    m.reset()
    assert h.status() == ST_READY, f"ena=0 must reset the design, status {h.status():#04x}"
    await check(h, m, "after ena=0")


@cocotb.test()
async def test_13_walking_bits(dut):
    """walking-one / walking-zero on every data bit: no bit is masked (incl. bit 7)"""
    h, m = await setup(dut)
    await h.config(1); m.config(1)
    for wpat in (0x1, 0x2, 0x4, 0x8, 0xE, 0xD, 0xB, 0x7):
        await load(h, m, 0, [wpat, (wpat * 3) & 0xF, wpat ^ 0xF, 0x8])
        for k in range(8):
            for byte in (1 << k, 0xFF ^ (1 << k)):
                await run(h, m, 0, 1, [byte])
                got = await h.read_bank(1, m.p.accw)
                assert got == m.bank[:1], f"w={wpat:#x} act={byte:#04x}: {got} != {m.bank[:1]}"
    await check(h, m, "walking bits")
