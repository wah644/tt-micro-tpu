#!/usr/bin/env python3
"""Explanatory diagrams for the report (matplotlib only).
usage: ~/ccen621/tt-env/bin/python labs/figures/make_diagrams.py"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = os.path.dirname(os.path.abspath(__file__))
INK, MUTED, LINE = "#1f2933", "#52606d", "#9aa5b1"
C = dict(host="#e8f0fe", ctrl="#e6f4ea", array="#fef7e0", bank="#fce8e6", pe="#f3e8fd", io="#eceff1")


def box(ax, x, y, w, h, text, fc, fs=10, bold=False, ec=INK, lw=1.2):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fc, ec=ec, lw=lw))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=INK,
            fontweight="bold" if bold else "normal", wrap=True)


def arrow(ax, x1, y1, x2, y2, text=None, color=INK, fs=8, off=(0, 0.12), style="-|>", lw=1.3):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=12,
                                 color=color, lw=lw, shrinkA=2, shrinkB=2))
    if text:
        ax.text((x1 + x2) / 2 + off[0], (y1 + y2) / 2 + off[1], text, ha="center", va="bottom",
                fontsize=fs, color=MUTED)


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h), dpi=200)
    ax.set_xlim(0, w); ax.set_ylim(0, h); ax.axis("off")
    return fig, ax


def save(fig, name):
    fig.savefig(os.path.join(OUT, name), bbox_inches="tight", facecolor="white")
    plt.close(fig)


# 1. the ASIC flow mapped onto the 15 labs ---------------------------------
def flow():
    fig, ax = canvas(11, 3.0)
    steps = [("RTL design\n(Verilog)", "Lab 2", C["host"]), ("Simulation\n& tests", "Lab 3", C["host"]),
             ("Synthesis\n(Yosys)", "Lab 4", C["ctrl"]), ("Timing\nconstraints", "Lab 5", C["ctrl"]),
             ("Floorplan\n& power", "Lab 6-7", C["array"]), ("Placement", "Lab 8", C["array"]),
             ("Clock tree", "Lab 9", C["array"]), ("Routing", "Lab 10-11", C["bank"]),
             ("Timing\nsign-off", "Lab 12", C["bank"]), ("DRC / LVS", "Lab 13", C["bank"]),
             ("TT wrapper\n& GDS", "Lab 14-15", C["pe"])]
    w, gap, y = 0.86, 0.12, 1.1
    for i, (t, lab, fc) in enumerate(steps):
        x = 0.15 + i * (w + gap)
        box(ax, x, y, w, 1.0, t, fc, fs=8.2)
        ax.text(x + w / 2, y - 0.22, lab, ha="center", fontsize=8, color=MUTED)
        if i:
            arrow(ax, x - gap, y + 0.5, x, y + 0.5)
    ax.text(0.15, 2.55, "Lab 1: install tools, check the GF180 PDK  ->  then every later lab moves the "
            "design one step closer to a manufacturable layout (GDSII)", fontsize=9, color=INK)
    ax.text(0.15, 0.25, "front-end (what the chip does)", fontsize=8.5, color=MUTED)
    ax.text(4.1, 0.25, "back-end / physical design (where every transistor and wire goes)", fontsize=8.5, color=MUTED)
    save(fig, "fig_flow.png")


# 2. chip architecture -------------------------------------------------------
def architecture():
    fig, ax = canvas(11, 5.8)
    box(ax, 0.2, 2.0, 1.6, 1.6, "Tiny Tapeout\nhost\n(RP2040)", C["io"], fs=9, bold=True)
    box(ax, 2.4, 3.6, 2.3, 1.5, "tpu_host_if\npacket decoder,\nerror checks,\nbus turnaround", C["host"], fs=8.5)
    box(ax, 2.4, 0.6, 2.3, 1.5, "tpu_exec\nwavefront sequencer:\ntile tags, row skew,\nresult routing", C["ctrl"], fs=8.5)
    # array
    ax.add_patch(FancyBboxPatch((5.4, 0.5), 3.1, 4.6, boxstyle="round,pad=0.02,rounding_size=0.1",
                                fc=C["array"], ec=INK, lw=1.2))
    ax.text(6.95, 4.85, "tpu_array (2x2 systolic)", ha="center", fontsize=9, fontweight="bold", color=INK)
    pos = {"PE00": (5.7, 3.1), "PE01": (7.2, 3.1), "PE10": (5.7, 1.2), "PE11": (7.2, 1.2)}
    for k, (x, y) in pos.items():
        box(ax, x, y, 1.1, 1.1, f"{k}\nW+prec\n2 tiles", C["pe"], fs=8)
    arrow(ax, 6.8, 3.65, 7.2, 3.65, "act", fs=7, off=(0, 0.05))
    arrow(ax, 6.8, 1.75, 7.2, 1.75, "act", fs=7, off=(0, 0.05))
    arrow(ax, 6.25, 3.1, 6.25, 2.3, "psum", fs=7, off=(0.3, -0.05))
    arrow(ax, 7.75, 3.1, 7.75, 2.3, "psum", fs=7, off=(0.3, -0.05))
    box(ax, 9.0, 1.0, 1.8, 2.2, "tpu_psum_bank\n12-bit saturating\naccumulators\nC[0], C[1]", C["bank"], fs=8.5)
    arrow(ax, 6.25, 1.2, 6.25, 0.75, style="-"); arrow(ax, 6.25, 0.75, 9.0, 1.4, "col 0", fs=7)
    arrow(ax, 7.75, 1.2, 7.75, 0.95, style="-"); arrow(ax, 7.75, 0.95, 9.0, 1.9, "col 1", fs=7)
    # host connections (one arrow each way, labels kept clear of the boxes)
    arrow(ax, 1.8, 3.2, 2.4, 4.0)
    ax.text(1.0, 4.35, "ui_in: opcode + flags\nuio: data bytes in", fontsize=7.5, color=MUTED, ha="center")
    arrow(ax, 2.4, 3.75, 1.8, 2.95, color="#1967d2")
    ax.text(1.0, 1.45, "uo_out: status\nuio_out: data bytes out", fontsize=7.5, color="#1967d2", ha="center")
    arrow(ax, 3.55, 3.6, 3.55, 2.1, "start, feed", fs=7, off=(0.45, 0))
    arrow(ax, 4.7, 4.5, 5.7, 4.2, "weights +\nprecision tags", fs=7, off=(0, 0.02))
    arrow(ax, 4.7, 1.6, 5.7, 3.4, "row 0 feed\n(act, tile tag)", fs=7, off=(-0.25, 0.1))
    arrow(ax, 4.7, 1.0, 5.7, 1.5, "row 1 feed\n(1 cycle later)", fs=7, off=(0, -0.35))
    # READ path routed above the array
    arrow(ax, 9.9, 3.2, 9.9, 5.35, style="-")
    arrow(ax, 9.9, 5.35, 3.55, 5.35, style="-")
    arrow(ax, 3.55, 5.35, 3.55, 5.1)
    ax.text(6.7, 5.42, "results read back by READ", fontsize=7.5, color=MUTED, ha="center")
    save(fig, "fig_architecture.png")


# 3. inside one PE -------------------------------------------------------------
def pe():
    fig, ax = canvas(11, 3.8)
    box(ax, 0.2, 2.2, 1.6, 1.2, "activation\nnibble +\ntile tag", C["io"], fs=8.5)
    box(ax, 0.2, 0.4, 1.6, 1.2, "weight memory\n2 tiles x\n(4-bit W + 1 prec)", C["pe"], fs=8)
    box(ax, 2.4, 0.4, 1.5, 1.2, "select tile\nby tag", C["ctrl"], fs=8.5)
    box(ax, 4.4, 1.3, 1.7, 1.3, "precision\nINT4: as is\nINT2: sign-extend\nlow 2 bits", C["host"], fs=8)
    box(ax, 6.6, 2.4, 1.6, 1.0, "zero detect\n(a=0 or w=0)", C["bank"], fs=8.5)
    box(ax, 6.6, 0.6, 1.6, 1.2, "operand\nisolation\n(force a=0)", C["bank"], fs=8.5)
    box(ax, 8.7, 0.6, 1.0, 1.2, "4x4\nsigned\nmult", C["array"], fs=8.5)
    box(ax, 9.95, 0.6, 0.9, 1.2, "+ psum\nfrom\nnorth", C["array"], fs=8)
    arrow(ax, 1.8, 1.0, 2.4, 1.0)
    arrow(ax, 1.8, 2.6, 3.15, 1.6, "tag", fs=7.5)
    arrow(ax, 3.9, 1.0, 4.4, 1.6, "W, prec", fs=7.5, off=(0, 0.05))
    arrow(ax, 1.8, 2.9, 4.4, 2.3, "act", fs=7.5)
    arrow(ax, 6.1, 2.2, 6.6, 2.9)
    arrow(ax, 6.1, 1.6, 6.6, 1.2)
    arrow(ax, 7.4, 2.4, 7.4, 1.8, "enable", fs=7.5, off=(0.4, -0.05))
    arrow(ax, 8.2, 1.2, 8.7, 1.2)
    arrow(ax, 9.7, 1.2, 9.95, 1.2)
    ax.text(5.5, 3.55, "every activation carries its tile tag, so a PE changes weight AND precision exactly "
            "when the new tile's data arrives", ha="center", fontsize=8.5, color=INK)
    save(fig, "fig_pe.png")


# 4. systolic wavefront with a mid-stream precision change --------------------
def wavefront():
    fig, ax = plt.subplots(figsize=(10, 3.6), dpi=200)
    pes = ["PE00", "PE01", "PE10", "PE11"]
    lag = {"PE00": 0, "PE01": 1, "PE10": 1, "PE11": 2}
    elems = [("e0", "element 0 -> tile 0 (all PEs INT4)", "#8ab4f8"),
             ("e1", "element 1 -> tile 1 (row 0 PEs switch to INT2)", "#f6aea9")]
    for r, p in enumerate(pes):
        for e, (name, lbl, col) in enumerate(elems):
            c = e + lag[p]
            ax.add_patch(plt.Rectangle((c, 3 - r), 0.95, 0.8, fc=col, ec=INK, lw=0.8))
            ax.text(c + 0.47, 3 - r + 0.4, name, ha="center", va="center", fontsize=8)
    for c in range(0, 5):
        ax.text(c + 0.47, 4.0, f"array cycle {c + 1}", ha="center", fontsize=7.5, color=MUTED)
    ax.set_yticks([3.4, 2.4, 1.4, 0.4]); ax.set_yticklabels(pes)
    ax.set_xlim(-0.2, 7.6); ax.set_ylim(-0.9, 4.3); ax.set_xticks([])
    for s_ in ("top", "right", "bottom"):
        ax.spines[s_].set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, fc=col, ec=INK) for _, _, col in elems]
    ax.legend(handles, [l for _, l, _ in elems], loc="center left", bbox_to_anchor=(0.66, 0.62),
              fontsize=8, frameon=False)
    ax.text(0.0, -0.25, "Each element moves one PE per clock (east for activations, south for partial sums). "
            "Because the tile tag travels with the data,\nPE00 already computes e1 with tile 1 while PE11 still "
            "finishes e0 with tile 0: no drain between tiles. Measured: 6 busy cycles chained vs 10 drained.",
            fontsize=7.5, color=INK, va="top")
    save(fig, "fig_wavefront.png")


if __name__ == "__main__":
    flow(); architecture(); pe(); wavefront()
    print("diagrams written to", OUT)
