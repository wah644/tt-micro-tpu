"""cocotb host driver for the Micro-TPU byte protocol.

Models what the Tiny Tapeout demo-board RP2040 does: it changes the inputs
on the falling clock edge (so they are stable at the rising edge the chip
samples on) and reads the outputs just before the next rising edge.

A background monitor checks bus ownership every cycle: the host may only
drive uio while uio_oe == 0, and the chip's outputs must always be legal.
"""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

from tpu_model import OP_NOP, OP_CFG, OP_LDW, OP_EXE, OP_RD, OP_CLR, OP_DIAG, Params

ST_READY, ST_BUSY, ST_DONE, ST_ERR, ST_RDV, ST_OVF, ST_MIX, ST_DRV = (1 << i for i in range(8))


def val(sig):
    v = sig.value
    try:
        return int(v)
    except ValueError:
        raise AssertionError(f"{sig._name} has X/Z bits: {v}")


class TPUHost:
    def __init__(self, dut, period_ns=40):
        self.dut = dut
        self.period_ns = period_ns
        self.host_drive = False          # host is driving the uio pins
        self.contention = 0              # cycles where host and chip both drove uio
        self.allow_contention = False    # set by tests that provoke it on purpose
        self.cycle = 0
        self.p = None

    # ------------------------------------------------------------ basics
    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, self.period_ns, unit="ns").start())
        cocotb.start_soon(self._monitor())
        await self.reset()

    async def reset(self, cycles=5):
        d = self.dut
        d.ena.value = 1
        d.ui_in.value = 0
        d.uio_in.value = 0
        self.host_drive = False
        d.rst_n.value = 0
        await ClockCycles(d.clk, cycles)
        await FallingEdge(d.clk)
        d.rst_n.value = 1
        await self.idle(4)

    async def _monitor(self):
        d = self.dut
        while True:
            await FallingEdge(d.clk)
            self.cycle += 1
            if int(d.rst_n.value) == 0:
                continue
            oe, st = val(d.uio_oe), val(d.uo_out)
            assert oe in (0x00, 0xFF), f"uio_oe must be all-in or all-out, got {oe:#04x}"
            assert not (st & ST_READY and st & ST_BUSY), "ready and busy both set"
            assert bool(st & ST_DRV) == (oe == 0xFF), "drive flag disagrees with uio_oe"
            assert not (st & ST_RDV) or oe == 0xFF, "rd_valid without driving the bus"
            if oe == 0:
                assert val(d.uio_out) == 0, "uio_out must be 0 when not driving"
            if self.host_drive and oe:
                self.contention += 1
                assert self.allow_contention, f"bus contention at cycle {self.cycle}"

    async def idle(self, n=1):
        for _ in range(n):
            await FallingEdge(self.dut.clk)

    def status(self):
        return val(self.dut.uo_out)

    def _ui(self, op, prec=0, start=0, last=0, valid=0):
        return (op << 5) | ((prec & 3) << 3) | (start << 2) | (last << 1) | valid

    async def wait_ready(self, timeout=200):
        await self.idle(2)
        for _ in range(timeout):
            st = self.status()
            if st & ST_READY and not st & ST_BUSY:
                return st
            await self.idle()
        raise AssertionError(f"timeout waiting for ready, status={self.status():#04x}")

    async def wait_bus_free(self, timeout=20):
        for _ in range(timeout):
            if val(self.dut.uio_oe) == 0:
                return
            await self.idle()
        raise AssertionError("chip never released the bus")

    # ------------------------------------------------------------ writes
    async def send(self, op, data, prec=0, gaps=None, start=True, last=True, nop_after=True):
        """send a packet: data is a list of bytes, gaps[i] idle cycles after byte i"""
        d = self.dut
        await self.wait_bus_free()
        self.host_drive = True
        n = len(data)
        for i, b in enumerate(data):
            d.ui_in.value = self._ui(op, prec, int(start and i == 0), int(last and i == n - 1), 1)
            d.uio_in.value = b & 0xFF
            await self.idle()
            g = gaps[i] if gaps else 0
            for _ in range(g):
                d.ui_in.value = self._ui(op, prec)
                await self.idle()
        if nop_after:
            d.ui_in.value = self._ui(OP_NOP)
        d.uio_in.value = 0

    async def config(self, m, zskip=1, sat=1):
        await self.send(OP_CFG, [((sat & 1) << 3) | ((zskip & 1) << 2) | ((m - 1) & 3)])

    async def load_w(self, tile, w4, mask=0, prec=0):
        w4 = [x & 0xF for x in w4]
        await self.send(OP_LDW, [((tile & 0xF) << 4) | (mask & 0xF),
                                 (w4[1] << 4) | w4[0], (w4[3] << 4) | w4[2]], prec=prec)

    async def execute(self, t0, T, acts, acc=0, gaps=None, wait=True):
        hdr = ((t0 & 0xF) << 4) | (((T - 1) & 3) << 2) | (acc & 1)
        g = [0] + list(gaps) if gaps else None
        await self.send(OP_EXE, [hdr] + list(acts), gaps=g)
        if wait:
            return await self.wait_ready()

    async def clear(self, bank=1, flags=1, cnt=1, inval=0, abort=0):
        await self.send(OP_CLR, [(abort << 4) | (inval << 3) | (cnt << 2) | (flags << 1) | bank])

    # ------------------------------------------------------------ reads
    async def read_session(self, op, n, extra_pops=0):
        """start READ/DIAG, return n bytes (LSB first). Also checks turnaround."""
        d = self.dut
        self.host_drive = False                 # release the bus in the same cycle
        d.uio_in.value = 0
        d.ui_in.value = self._ui(op, start=1, valid=1)
        await self.idle()
        d.ui_in.value = self._ui(op)
        # turnaround: the chip must leave at least one dead cycle
        assert val(d.uio_oe) == 0, "chip drove the bus before the turnaround cycle"
        for _ in range(10):
            if val(d.uio_oe) == 0xFF:
                break
            await self.idle()
        else:
            raise AssertionError("chip never drove the bus for a read")
        out = []
        for i in range(n + extra_pops):
            await self.idle()                   # let the byte settle
            if i < n:
                assert self.status() & ST_RDV, f"rd_valid low at byte {i}"
            out.append(val(d.uio_out))
            last = int(i == n + extra_pops - 1)
            d.ui_in.value = self._ui(op, last=last, valid=1)
            await self.idle()
            d.ui_in.value = self._ui(op)
        d.ui_in.value = self._ui(OP_NOP)
        await self.wait_bus_free()
        await self.idle()
        return out[:n] if not extra_pops else out

    async def read_bank(self, M, accw):
        nb = (accw + 7) // 8
        raw = await self.read_session(OP_RD, 2 * M * nb)
        words = []
        for k in range(2 * M):
            v = sum(raw[k * nb + i] << (8 * i) for i in range(nb))
            if v >> (8 * nb - 1):
                v -= 1 << (8 * nb)
            words.append(v)
        return [[words[2 * m], words[2 * m + 1]] for m in range(M)]

    async def diag(self, n=None):
        if n is None:
            n = 7 if (self.p and self.p.cntw) else 5
        return await self.read_session(OP_DIAG, n)

    async def detect_params(self):
        d = await self.read_session(OP_DIAG, 3)
        assert d[0] == 0x54, f"bad signature {d[0]:#x}"
        self.p = Params.from_diag(d[1], d[2])
        return self.p
