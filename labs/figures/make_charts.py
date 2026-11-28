#!/usr/bin/env python3
"""Data charts for the report, drawn from the real result files.
usage: ~/ccen621/tt-env/bin/python labs/figures/make_charts.py"""
import csv, json, os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "labs"))
from run_metrics import summarise  # noqa: E402

S1, S2, S3 = "#2a78d6", "#eb6834", "#1baf7a"      # validated categorical slots 1-3
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
TILE = 346.64 * 160.72
EXP = "/Volumes/Shuttle/ccen621/exp"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.titlecolor": INK,
                     "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlelocation": "left"})


def style(ax, grid_axis="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis=grid_axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def save(fig, name):
    fig.savefig(os.path.join(HERE, name), dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def ref_line(ax, y, text, horizontal=True):
    if horizontal:
        ax.axhline(y, color=INK2, lw=1, ls=(0, (4, 3)))
        ax.text(ax.get_xlim()[1], y, " " + text, va="center", ha="left", fontsize=8, color=INK2)
    else:
        ax.axvline(y, color=INK2, lw=1, ls=(0, (4, 3)))
        ax.text(y, ax.get_ylim()[1], text, va="bottom", ha="center", fontsize=8, color=INK2)


# 1. how the design was made to fit -------------------------------------------
def area_journey():
    steps = [("v1 full feature\n(8 tiles, 2 rows,\n16-bit, counters)", 83942),
             ("v2 activations\nstreamed,\nno act. buffer", 44789),
             ("v3 lean control,\nrow-0 feed reg", 42989),
             ("v4 no counters,\nshort DIAG", 36399),
             ("final RTL\n1 result row,\ninput regs", 33525)]
    fig, ax = plt.subplots(figsize=(8.6, 3.6))
    x = range(len(steps))
    ax.bar(x, [v / 1000 for _, v in steps], width=0.55, color=S1)
    for i, (_, v) in enumerate(steps):
        ax.text(i, v / 1000 + 1.5, f"{v / 1000:.1f}k", ha="center", fontsize=8.5, color=INK)
    ax.set_xticks(list(x)); ax.set_xticklabels([s for s, _ in steps], fontsize=7.6)
    ax.set_ylabel("synthesised cell area (thousand um^2)")
    ax.set_xlim(-0.6, len(steps) - 0.4); ax.set_ylim(0, 95)
    style(ax)
    ref_line(ax, TILE / 1000, "whole 1x1 tile (55.7k)")
    ref_line(ax, 0.6 * TILE / 1000, "60% target (33.4k)")
    ax.set_title("Synthesis area of each design version (GF180 cells, Yosys)")
    save(fig, "chart_area_journey.png")


# 2. Lab 4 parameter sweep --------------------------------------------------------
def sweep():
    rows = list(csv.DictReader(open(os.path.join(REPO, "labs", "lab04", "sweep", "sweep.csv"))))
    label = {"TAPEOUT (default)": "TAPEOUT configuration", "wdepth1": "1 weight tile (4-bit store)",
             "wdepth4": "4 tiles (16-bit store)", "wdepth8": "8 tiles", "wdepth16": "16 tiles",
             "accw16": "16-bit accumulator", "accw20": "20-bit accumulator",
             "packed1": "packed INT2 (Bit-Fusion)", "zskip0": "no zero-skip hardware",
             "mrows2": "2 result rows", "mrows4": "4 result rows", "inreg0": "no input registers",
             "counters8": "on-chip counters", "baseline_int4": "INT4-only BASELINE",
             "v1_full_feature": "v1 full feature set"}
    rows.sort(key=lambda r: float(r["area_um2"]))
    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    y = range(len(rows))
    vals = [float(r["area_um2"]) / 1000 for r in rows]
    colors = [S2 if r["name"] == "TAPEOUT (default)" else S1 for r in rows]
    ax.barh(y, vals, height=0.6, color=colors)
    for i, v in enumerate(vals):
        ax.text(v + 0.8, i, f"{v:.1f}k  ({v * 1000 / TILE:.0%})", va="center", fontsize=7.5, color=INK,
                bbox=dict(boxstyle="square,pad=0.1", fc="white", ec="none"))
    ax.set_yticks(list(y)); ax.set_yticklabels([label.get(r["name"], r["name"]) for r in rows], fontsize=8)
    ax.set_xlabel("synthesised cell area (thousand um^2); % = share of the 1x1 tile")
    ax.set_xlim(0, 95)
    style(ax, "x")
    ref_line(ax, TILE / 1000, "tile", horizontal=False)
    ref_line(ax, 0.6 * TILE / 1000, "60%", horizontal=False)
    ax.set_title("Lab 4 sweep: one change at a time from the tapeout configuration (orange)")
    save(fig, "chart_sweep.png")


# 3. clock period sensitivity (Lab 5 / 12) ----------------------------------------
def clock():
    runs = [(20, f"{EXP}/sens_c20/runs/wokwi"), (30, f"{EXP}/sens_c30/runs/wokwi"),
            (40, f"{REPO}/runs/wokwi")]
    corners = [("nom_tt_025C_3v30", "typical 25 C, 3.3 V", S1),
               ("nom_ss_125C_3v00", "slow 125 C, 3.0 V", S2),
               ("max_ss_125C_3v00", "slow + max wire RC", S3)]
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    for key, name, col in corners:
        xs, ys = [], []
        for p, r in runs:
            m = summarise(r)["corners"].get(key, {})
            xs.append(p); ys.append(m.get("setup"))
        ax.plot(xs, ys, color=col, lw=2, marker="o", ms=6, mec="white", mew=1.5, label=name)
        dy = {"nom_ss_125C_3v00": 1.1, "max_ss_125C_3v00": -1.1}.get(key, 0)
        ax.text(xs[-1] + 0.6, ys[-1] + dy, f"{name}: {ys[-1]:+.1f} ns", va="center", fontsize=7.8, color=INK)
    ax.axhline(0, color=INK2, lw=1)
    ax.text(19.6, 0.6, "fails below this line", fontsize=7.5, color=INK2)
    ax.set_xticks([20, 30, 40]); ax.set_xticklabels(["20 ns\n50 MHz", "30 ns\n33 MHz", "40 ns\n25 MHz (chosen)"])
    ax.set_xlim(18, 52)
    ax.set_ylabel("worst setup slack (ns)")
    style(ax)
    ax.legend(loc="lower right", fontsize=7.5, frameon=False)
    ax.set_title("Timing margin vs clock period (final layout, extracted parasitics)")
    save(fig, "chart_clock.png")


# 4. zero-skip: activity and switching (Project 2 quantitative evaluation) ---------
def activity():
    d = json.load(open(os.path.join(REPO, "labs", "lab03", "eval_novel.json")))["sparsity"]
    acts = [0, 25, 50, 75]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.2, 3.4))
    for w, col, name in ((0, S1, "dense weights"), (50, S2, "50% zero (pruned) weights")):
        frac = [d[f"w{w}_a{a}"]["zskip1"]["active_fraction"] * 100 for a in acts]
        a1.plot(acts, frac, color=col, lw=2, marker="o", ms=6, mec="white", mew=1.5, label=name)
        a1.text(acts[-1] + 2, frac[-1], name, va="center", fontsize=7.8, color=INK)
    a1.axhline(100, color=INK2, lw=1, ls=(0, (4, 3)))
    a1.text(0, 102, "without zero-skip: always 100%", fontsize=7.5, color=INK2)
    a1.set_xticks(acts); a1.set_xticklabels([f"{a}%" for a in acts])
    a1.set_xlabel("share of zero activations"); a1.set_ylabel("PE active fraction (%)")
    a1.set_ylim(0, 112); a1.set_xlim(-5, 110)
    style(a1); a1.legend(loc="lower left", fontsize=7.5, frameon=False)
    a1.set_title("PE active fraction (zero-skip on)")
    on = [d[f"w50_a{a}"]["zskip1"]["mult_input_toggles"] for a in acts]
    off = [d[f"w50_a{a}"]["zskip0"]["mult_input_toggles"] for a in acts]
    xs = range(len(acts))
    a2.bar([i - 0.19 for i in xs], off, width=0.36, color=S1, label="zero-skip off")
    a2.bar([i + 0.19 for i in xs], on, width=0.36, color=S2, label="zero-skip on")
    for i in xs:
        a2.text(i + 0.19, on[i] + 10, f"-{1 - on[i] / off[i]:.0%}", ha="center", fontsize=7.8, color=INK)
    a2.set_xticks(list(xs)); a2.set_xticklabels([f"{a}%" for a in acts])
    a2.set_xlabel("share of zero activations (weights 50% pruned)")
    a2.set_ylabel("multiplier-input bit toggles")
    style(a2); a2.legend(loc="upper right", fontsize=7.5, frameon=False)
    a2.set_title("Switching activity (same data replayed)")
    fig.tight_layout()
    save(fig, "chart_activity.png")


# 5. numerical error -----------------------------------------------------------------
def numerics():
    d = json.load(open(os.path.join(REPO, "labs", "lab03", "numerics.json")))
    names = list(d)
    vals = [d[n]["rel_rms"] * 100 for n in names]
    short = ["INT4 everywhere", "mixed: one row INT2", "INT2 everywhere"]
    fig, ax = plt.subplots(figsize=(6.4, 2.6))
    ax.barh(range(3), vals, height=0.5, color=S1)
    for i, v in enumerate(vals):
        ax.text(v + 0.5, i, f"{v:.1f}%", va="center", fontsize=8, color=INK)
    ax.set_yticks(range(3)); ax.set_yticklabels(short)
    ax.invert_yaxis(); ax.set_xlim(0, 32)
    ax.set_xlabel("relative RMS error vs exact floating-point GEMM")
    style(ax, "x")
    ax.set_title("Numerical cost of lower precision (400 random 1x2 x 2x2 products)")
    save(fig, "chart_numerics.png")


# 6. detailed routing convergence -------------------------------------------------------
def drt():
    final = [258, 65, 38, 1, 1, 0]
    two_row = [int(x) for x in open("/Volumes/Shuttle/ccen621/archive/e1_m2_drt_violations.txt").read().split()]
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    ax.plot(range(1, len(two_row) + 1), two_row, color=S2, lw=2, label="2 result rows (90% full): never converges")
    ax.plot(range(1, len(final) + 1), [max(v, 0.8) for v in final], color=S1, lw=2, marker="o", ms=6,
            mec="white", mew=1.5, label="final design (79% core): 0 violations")
    ax.set_yscale("log")
    ax.set_xlabel("detailed-routing iteration"); ax.set_ylabel("design-rule violations (log scale)")
    ax.text(len(final) + 0.5, 1, "0 after 6 iterations", fontsize=7.8, color=INK, va="center")
    ax.text(len(two_row), two_row[-1] * 0.45, f"{two_row[-1]} violations after {len(two_row)} iterations\n(stopped after 3 h)",
            fontsize=7.8, color=INK, ha="right", va="top")
    ax.set_ylim(0.5, 40000)
    style(ax); ax.legend(loc="center right", fontsize=7.5, frameon=False)
    ax.set_title("Lab 11: detailed routing - why the 2-row version was rejected")
    save(fig, "chart_drt.png")


if __name__ == "__main__":
    area_journey(); sweep(); clock(); activity(); numerics(); drt()
    print("charts written to", HERE)
