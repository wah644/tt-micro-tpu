#!/usr/bin/env python3
"""Annotated waveform of the worked example (test/wave.py, VCD in test/tb.fst).
usage: (cd test && make -B COCOTB_TEST_MODULES=wave FST=) then
       ~/ccen621/tt-env/bin/python labs/figures/make_waveform.py"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
VCD = os.path.join(HERE, "..", "..", "test", "tb.fst")   # VCD text despite the name (FST= build)
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
S1, S2, S3 = "#2a78d6", "#eb6834", "#1baf7a"


def parse(path, wanted):
    ids, scope, data, t = {}, [], {w: [] for w in wanted}, 0
    with open(path) as f:
        for line in f:
            tok = line.split()
            if not tok:
                continue
            if tok[0] == "$scope":
                scope.append(tok[2])
            elif tok[0] == "$upscope":
                scope.pop()
            elif tok[0] == "$var":
                full = ".".join(scope + [tok[4]])
                if full in wanted:
                    ids.setdefault(tok[3], []).append(full)
            elif tok[0].startswith("#"):
                t = int(tok[0][1:])
            elif tok[0][0] in "01xz" and len(tok) == 1 and tok[0][1:] in ids:
                for n in ids[tok[0][1:]]:
                    data[n].append((t, tok[0][0]))
            elif tok[0][0] == "b" and len(tok) == 2 and tok[1] in ids:
                for n in ids[tok[1]]:
                    data[n].append((t, tok[0][1:]))
    return data


def value_at(ch, t):
    v = "x"
    for tt, vv in ch:
        if tt > t:
            break
        v = vv
    return v


def main():
    sig = [("tb.clk", "clk", "bit"), ("tb.ui_in", "ui_in (opcode|flags)", "hex"),
           ("tb.uio_in", "uio_in (host data)", "hex"), ("tb.uio_oe", "uio_oe (bus direction)", "hex"),
           ("tb.uio_out", "uio_out (chip data)", "hex"),
           ("tb.user_project.busy", "busy", "bit"),
           ("tb.user_project.u_exec.f0_vld", "row-0 feed valid", "bit"),
           ("tb.user_project.u_array.pe00.st_prec", "PE00 precision (1=INT2)", "bit"),
           ("tb.user_project.col0_vld", "column-0 result valid", "bit"),
           ("tb.user_project.col1_vld", "column-1 result valid", "bit"),
           ("tb.user_project.done", "done", "bit")]
    data = parse(VCD, [s for s, _, _ in sig])
    # window: from the second LOAD_W to the end of READ (time in ps)
    t_end = max(c[-1][0] for c in data.values() if c)
    ui = data["tb.ui_in"]
    t_exec = next(t for t, v in ui if v != "x" and int(v, 2) >> 5 == 4)
    t0, t1 = t_exec - 3 * 40000, min(t_end, t_exec + 22 * 40000)
    fig, ax = plt.subplots(figsize=(11, 5.6), dpi=200)
    n = len(sig)
    for i, (name, label, kind) in enumerate(sig):
        y = (n - 1 - i) * 1.0
        ax.text(t0 - 0.5 * 40000, y + 0.3, label, ha="right", va="center", fontsize=8, color=INK)
        ch = [(t, v) for t, v in data[name]]
        pts = [(t0, value_at(ch, t0))] + [(t, v) for t, v in ch if t0 < t < t1] + [(t1, None)]
        for (ta, va), (tb_, _) in zip(pts[:-1], pts[1:]):
            if kind == "bit":
                lvl = 0.6 if va == "1" else 0.0
                col = S2 if "precision" in label else S1
                ax.plot([ta, tb_], [y + lvl, y + lvl], color=col, lw=1.4)
                ax.plot([tb_, tb_], [y, y + 0.6], color=col, lw=0.6, alpha=0.5)
            else:
                ax.add_patch(plt.Polygon([(ta, y + 0.3), (ta + 2500, y), (tb_ - 2500, y), (tb_, y + 0.3),
                                          (tb_ - 2500, y + 0.6), (ta + 2500, y + 0.6)],
                                         closed=True, fc="#eef3fb", ec=S1, lw=0.8))
                try:
                    txt = f"{int(va, 2):02X}"
                except (ValueError, TypeError):
                    txt = "x"
                if tb_ - ta > 30000:
                    ax.text((ta + tb_) / 2, y + 0.3, txt, ha="center", va="center", fontsize=6.5, color=INK)
    prec = data["tb.user_project.u_array.pe00.st_prec"]
    t_sw = next(t for t, v in prec if t > t_exec and v == "1")
    t_rd = next(t for t, v in ui if t > t_exec and v != "x" and int(v, 2) >> 5 == 5)
    t_done = next(t for t, v in data["tb.user_project.done"] if t > t_exec and v == "1")
    notes = [(t_exec, "EXEC header 0x04 arrives (t0=0, T=2 tiles)"),
             (t_exec + 40000, "activation bytes 0x12 (tile 0) and 0x21 (tile 1) stream in"),
             (t_sw, "PE00 computes the tile-1 element in INT2: precision changed mid-stream"),
             (t_done, "both columns written, job done (6 busy cycles)"),
             (t_rd, "READ: one turnaround cycle, then the chip drives 02 00 13 00 = C[0]=2, C[1]=19")]
    for k, (t, txt) in enumerate(notes, 1):
        ax.axvline(t, color=GRID, lw=0.8, zorder=0)
        ax.text(t, n + 0.25, str(k), ha="center", va="center", fontsize=7, color="white", zorder=4,
                fontweight="bold", bbox=dict(boxstyle="circle,pad=0.25", fc=S2, ec="none"))
    fig.text(0.02, 0.06, "\n".join(f"({k}) {txt}" for k, (_, txt) in enumerate(notes, 1)),
             fontsize=7.8, color=INK, va="top", ha="left")
    ax.set_xlim(t0 - 6.5 * 40000, t1); ax.set_ylim(-0.4, n + 1.2)
    ax.axis("off")
    ax.set_title("Simulated waveform: mixed-precision job with a mid-stream precision change, then READ",
                 loc="left", fontsize=10, fontweight="bold")
    fig.savefig(os.path.join(HERE, "fig_waveform.png"), bbox_inches="tight", facecolor="white")
    print("waveform written")


if __name__ == "__main__":
    main()
