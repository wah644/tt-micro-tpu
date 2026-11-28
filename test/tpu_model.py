"""Golden (reference) model of the Mixed-Precision 2x2 Micro-TPU.

Pure Python, no simulator needed. It models the chip at the *transaction*
level: given the same packets as the hardware it predicts the result bank,
the sticky status flags, the error register and the activity counters.
The cocotb testbench compares the RTL (or gate-level netlist) against it.
"""

ERR_BUSY, ERR_PREC, ERR_TILE, ERR_ACT, ERR_LEN, ERR_PROTO, ERR_RD, ERR_BUS = (1 << i for i in range(8))
ERR_NAMES = ["BUSY", "PREC", "TILE", "ACT", "LEN", "PROTO", "RD", "BUS"]

OP_NOP, OP_CFG, OP_LDW, OP_RSV, OP_EXE, OP_RD, OP_CLR, OP_DIAG = range(8)
PF_MASK, PF_INT2, PF_INT4, PF_INT8 = range(4)

# PE index: 0=PE00 (row0,col0) 1=PE01 (row0,col1) 2=PE10 (row1,col0) 3=PE11


def sx(v, bits):
    """sign-extend the low `bits` bits of v"""
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def err_str(e):
    return "|".join(n for i, n in enumerate(ERR_NAMES) if e >> i & 1) or "none"


class Params:
    def __init__(self, mixed=1, packed=0, zskip=1, wdepth=2, accw=12, mrows=2, cntw=0, inreg=0):
        self.mixed, self.packed, self.zskip = mixed, packed, zskip
        self.wdepth, self.accw, self.mrows, self.cntw, self.inreg = wdepth, accw, mrows, cntw, inreg

    @classmethod
    def from_diag(cls, b1, b2):
        """decode DIAG bytes 1 and 2 (build parameters)"""
        return cls(mixed=b1 >> 7 & 1, packed=b1 >> 6 & 1, zskip=b1 >> 5 & 1, inreg=b1 >> 4 & 1,
                   cntw=8 if b1 >> 3 & 1 else 0, wdepth=1 << (b2 >> 4 & 7),
                   mrows=1 << (b2 >> 2 & 3), accw=[12, 16, 20, 20][b2 & 3])

    def diag_bytes(self):
        b1 = (self.mixed << 7) | (self.packed << 6) | (self.zskip << 5) | (self.inreg << 4) | ((self.cntw > 0) << 3)
        b2 = ({1: 0, 2: 1, 4: 2, 8: 3, 16: 4}[self.wdepth] << 4) | ({1: 0, 2: 1, 4: 2}[self.mrows] << 2) | \
             {12: 0, 16: 1, 20: 2}[self.accw]
        return [b1, b2]

    def __repr__(self):
        return (f"Params(mixed={self.mixed}, packed={self.packed}, zskip={self.zskip}, wdepth={self.wdepth}, "
                f"accw={self.accw}, mrows={self.mrows}, cntw={self.cntw}, inreg={self.inreg})")


def pe_product(p, a_nib, w_nib, int2):
    """(product, multiplier_active_if_zero_skip_enabled, useful_macs)"""
    if not p.mixed:
        int2 = 0
    if int2 and p.packed:
        a1, a0 = sx(a_nib >> 2, 2), sx(a_nib, 2)
        w1, w0 = sx(w_nib >> 2, 2), sx(w_nib, 2)
        prod = a1 * w1 + a0 * w0
        nzh, nzl = (a_nib >> 2 & 3) and (w_nib >> 2 & 3), (a_nib & 3) and (w_nib & 3)
        return prod, bool(nzh or nzl), int(bool(nzh)) + int(bool(nzl))
    if int2:
        a, w = sx(a_nib, 2), sx(w_nib, 2)
    else:
        a, w = sx(a_nib, 4), sx(w_nib, 4)
    nz = a != 0 and w != 0
    return a * w, nz, int(nz)


class TPUModel:
    def __init__(self, p=None):
        self.p = p or Params()
        self.reset()

    # ------------------------------------------------------------------ state
    def reset(self):
        p = self.p
        self.w = [[0] * 4 for _ in range(p.wdepth)]
        self.prec = [[0] * 4 for _ in range(p.wdepth)]
        self.tile_valid = [False] * p.wdepth
        self.mm1 = 1 if p.mrows >= 2 else 0
        self.zskip_en, self.sat_en = 1, 1
        self.bank = [[0, 0] for _ in range(p.mrows)]
        self.err = 0
        self.done = self.mix = self.ovf = False
        self.cyc = self.act = 0
        self.macs = 0                      # not on chip: for evaluation only

    @property
    def M(self):
        return self.mm1 + 1

    def diag(self):
        p = self.p
        tv = sum(1 << i for i, v in enumerate(self.tile_valid) if v) & 0xF
        d = [0x54] + p.diag_bytes() + [self.err,
             (tv << 4) | (self.sat_en << 3) | (self.zskip_en << 2) | self.mm1]
        if p.cntw > 0:
            d += [self.cyc & 0xFF, self.act & 0xFF]
        return d

    def bank_bytes(self):
        nb = (self.p.accw + 7) // 8
        out = []
        for m in range(self.M):
            for c in range(2):
                v = self.bank[m][c] & ((1 << (8 * nb)) - 1)      # sign-extended to NB bytes
                out += [(v >> (8 * k)) & 0xFF for k in range(nb)]
        return out

    # ------------------------------------------------------------- commands
    def config(self, m, zskip=1, sat=1, byte=None):
        b = byte if byte is not None else ((sat & 1) << 3) | ((zskip & 1) << 2) | ((m - 1) & 3)
        if (b & 3) >= self.p.mrows:
            self.err |= ERR_ACT
            return
        self.mm1, self.zskip_en, self.sat_en = b & 3, b >> 2 & 1, b >> 3 & 1

    def load_w(self, tile, w4, mask=0, pf=PF_MASK):
        """w4 = [w00, w01, w10, w11] nibbles; mask bit i = PE i is INT2"""
        if pf == PF_INT8 or (not self.p.mixed and self._mask(mask, pf)):
            self.err |= ERR_PREC
            return
        if tile >= self.p.wdepth:
            self.err |= ERR_TILE
            return
        m = self._mask(mask, pf)
        self.w[tile] = [x & 0xF for x in w4]
        self.prec[tile] = [m >> i & 1 for i in range(4)] if self.p.mixed else [0] * 4
        self.tile_valid[tile] = True

    @staticmethod
    def _mask(mask, pf):
        return {PF_MASK: mask & 0xF, PF_INT2: 0xF, PF_INT4: 0x0}.get(pf, 0)

    def tiles_ok(self, t0, T):
        return t0 + T - 1 < self.p.wdepth and all(self.tile_valid[t] for t in range(t0, t0 + T))

    def execute(self, t0, T, acts, acc=0, cycles=None):
        """acts: list of activation bytes {x1,x0}; returns False if rejected"""
        if not self.tiles_ok(t0, T):
            self.err |= ERR_TILE
            return False
        M = self.M
        N = M * T
        if len(acts) < N:
            self.err |= ERR_ACT
        if len(acts) > N:
            self.err |= ERR_LEN
        acts = acts[:N]
        self.done, self.mix = False, False
        p = self.p
        for e, byte in enumerate(acts):
            m, j = e % M, e // M
            t = t0 + j
            x = [byte & 0xF, byte >> 4 & 0xF]           # x0 feeds row 0, x1 row 1
            col = [0, 0]
            for r in range(2):
                for c in range(2):
                    pe = 2 * r + c
                    prod, nz, macs = pe_product(p, x[r], self.w[t][pe], self.prec[t][pe])
                    col[c] += prod
                    active = nz if (p.zskip and self.zskip_en) else True
                    self.act += int(active)
                    self.macs += macs
            for r in range(2):
                if self.prec[t][2 * r] != self.prec[t][2 * r + 1]:
                    self.mix = True
            for c in range(2):
                add = acc or j > 0
                self.bank[m][c] = self._acc(self.bank[m][c] if add else 0, col[c])
        self.cyc += cycles if cycles is not None else N + 4      # header..drain
        self.done = True
        return True

    def _acc(self, old, d):
        bits = self.p.accw
        lo, hi = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
        s = old + d
        if s < lo or s > hi:
            self.ovf = True
            if self.sat_en:
                return lo if s < lo else hi
            return sx(s, bits)
        return s

    def clear(self, bank=0, flags=0, cnt=0, inval=0):
        if bank:
            self.bank = [[0, 0] for _ in range(self.p.mrows)]
        if flags:
            self.err = 0
            self.done = self.mix = self.ovf = False
        if cnt:
            self.cyc = self.act = 0
        if inval:
            self.tile_valid = [False] * self.p.wdepth

    # ------------------------------------------------------ pure reference
    @staticmethod
    def gemm_reference(A, W):
        """exact integer GEMM C = A @ W for lists of lists"""
        return [[sum(A[i][k] * W[k][j] for k in range(len(W))) for j in range(len(W[0]))]
                for i in range(len(A))]
