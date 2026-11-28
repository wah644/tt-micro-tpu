#!/usr/bin/env python3
"""Layout pictures of the final GDS / DEF for the report.
 * fig_layout_gds.png    : KLayout render with the GF180 layer colours
 * fig_layout_cells.png  : placed cells coloured by kind (from the DEF)
usage: ~/ccen621/tt-env/bin/python labs/figures/make_layout_figs.py"""
import glob, os, re
import klayout.db as db
import klayout.lay as lay
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PatchCollection
from matplotlib.patches import Rectangle

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
FINAL = os.path.join(REPO, "runs", "wokwi", "final")
PDK = glob.glob("/Volumes/Shuttle/ccen621/pdk/ciel/gf180mcu/versions/*/gf180mcuD")[0]
TOP = "tt_um_wah644_micro_tpu"


LAYERS = [  # (name, gds layer, datatype, colour) -- GF180MCU layer map
    ("Poly2", 30, 0, 0xd64541), ("Metal1", 34, 0, 0x9aa5b1), ("Metal2", 36, 0, 0x2a78d6),
    ("Via2", 38, 0, 0x0b0b0b), ("Metal3", 42, 0, 0xeb6834), ("Metal4", 46, 0, 0x1baf7a)]


def gds_render():
    for name, box, w, h in (("fig_layout_gds.png", None, 2400, 1150),
                            ("fig_layout_zoom.png", (150.0, 70.0, 196.0, 92.0), 2000, 960)):
        view = lay.LayoutView()
        view.load_layout(os.path.join(FINAL, "gds", f"{TOP}.gds"), True)
        view.clear_layers()
        for lname, l, d, col in LAYERS:
            lp = lay.LayerPropertiesNode()
            lp.source = f"{l}/{d}@1"
            lp.name = lname
            lp.fill_color = col
            lp.frame_color = col
            lp.dither_pattern = 1 if lname in ("Metal1", "Poly2") else 0
            lp.transparent = True
            view.insert_layer(view.end_layers(), lp)
        view.max_hier()
        view.set_config("background-color", "#ffffff")
        view.set_config("grid-visible", "false")
        if box:
            view.zoom_box(db.DBox(*box))
        else:
            view.zoom_fit()
        view.save_image(os.path.join(HERE, name), w, h)


def cell_map():
    lef = open(glob.glob(os.path.join(PDK, "libs.ref", "gf180mcu_fd_sc_mcu7t5v0", "lef", "*.lef"))[0]).read()
    size = {m.group(1): (float(m.group(2)), float(m.group(3)))
            for m in re.finditer(r"MACRO (\S+).*?SIZE ([\d.]+) BY ([\d.]+)", lef, re.S)}
    deftxt = open(os.path.join(FINAL, "def", f"{TOP}.def")).read()
    dbu = float(re.search(r"UNITS DISTANCE MICRONS (\d+)", deftxt).group(1))
    comps = deftxt[deftxt.index("COMPONENTS"):deftxt.index("END COMPONENTS")]
    kinds = {"flip-flops (storage)": ("dff", "#2a78d6"), "logic gates": (None, "#9db8dc"),
             "buffers / clock tree / hold": ("buf|clkbuf|clkinv|dly", "#eb6834"),
             "tap / endcap / fill / decap": ("fill|endcap|tap|antenna", "#e9e8e4")}
    groups = {k: [] for k in kinds}
    for m in re.finditer(r"- (\S+) (gf180mcu_fd_sc_mcu7t5v0__\S+) .*?PLACED \( (-?\d+) (-?\d+) \) (\S+)", comps):
        cell = m.group(2)
        short = cell.split("__")[1]
        w, h = size.get(cell, (1, 3.92))
        x, y = int(m.group(3)) / dbu, int(m.group(4)) / dbu
        if re.match(r"(fill|endcap|tap|filltie|antenna)", short):
            k = "tap / endcap / fill / decap"
        elif short.startswith("dff"):
            k = "flip-flops (storage)"
        elif re.match(r"(buf|clkbuf|clkinv|dly)", short):
            k = "buffers / clock tree / hold"
        else:
            k = "logic gates"
        groups[k].append(Rectangle((x, y), w, h))
    fig, ax = plt.subplots(figsize=(11, 5.4), dpi=200)
    for k, (_, col) in kinds.items():
        ax.add_collection(PatchCollection(groups[k], facecolor=col, edgecolor="white", linewidth=0.15,
                                          label=f"{k} ({len(groups[k])})"))
    ax.add_patch(Rectangle((0, 0), 346.64, 160.72, fill=False, ec="#0b0b0b", lw=1))
    ax.set_xlim(-2, 349); ax.set_ylim(-2, 163); ax.set_aspect("equal")
    ax.set_xlabel("x (um)"); ax.set_ylabel("y (um)")
    handles = [Rectangle((0, 0), 1, 1, fc=c, ec="#52514e", lw=0.5) for _, (_, c) in kinds.items()]
    ax.legend(handles, [f"{k} ({len(groups[k])} cells)" for k in kinds], loc="upper center",
              bbox_to_anchor=(0.5, -0.12), ncol=4, fontsize=8, frameon=False)
    ax.set_title("Final placement of the Micro-TPU in its 1x1 GF180 tile (346.6 x 160.7 um)",
                 loc="left", fontsize=10, fontweight="bold")
    fig.savefig(os.path.join(HERE, "fig_layout_cells.png"), bbox_inches="tight", facecolor="white")


if __name__ == "__main__":
    gds_render()
    cell_map()
    print("layout figures written")
