#!/usr/bin/env python3
"""Lab 13: prove the DRC deck really catches errors.

A COPY of the final GDS gets one deliberate violation: a 0.1 x 0.1 um Metal2
square (GF180 minimum Metal2 width is 0.28 um) in an empty corner of the die.
The GF180MCU KLayout rule deck (the one the Tiny Tapeout precheck runs) is
then applied to the copy. The original is never modified.

usage: ~/ccen621/tt-env/bin/python labs/lab13/drc_injection.py
(needs the docker-based `klayout` wrapper in /Volumes/Shuttle/ccen621/precheck-bin)
"""
import glob, os, subprocess, xml.etree.ElementTree as ET
import klayout.db as db

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
TOP = "tt_um_wah644_micro_tpu"
ORIG = os.path.join(REPO, "runs", "wokwi", "final", "gds", f"{TOP}.gds")
WORK = "/Volumes/Shuttle/ccen621/archive/drc_injection"
PDK = glob.glob("/Volumes/Shuttle/ccen621/pdk/ciel/gf180mcu/versions/*/gf180mcuD")[0]
DECK = os.path.join(PDK, "libs.tech", "klayout", "tech", "drc", "gf180mcu.drc")
KLAYOUT = "/Volumes/Shuttle/ccen621/precheck-bin/klayout"


def inject(src, dst):
    ly = db.Layout()
    ly.read(src)
    top = ly.top_cell()
    m2 = ly.layer(36, 0)                                    # Metal2 drawing
    um = 1 / ly.dbu
    top.shapes(m2).insert(db.Box(int(1.0 * um), int(1.0 * um), int(1.1 * um), int(1.1 * um)))
    ly.write(dst)


def run_deck(gds, report):
    args = [KLAYOUT, "-b", "-r", DECK, "-rd", f"input={gds}", "-rd", f"topcell={TOP}",
            "-rd", "variant=gf180mcuD", "-rd", "run_mode=deep", "-rd", "threads=1",
            # this PDK revision's deck uses per-group switches (the TT precheck's
            # newer "decks=" switch is silently ignored here, which runs nothing)
            "-rd", "feol=true", "-rd", "beol=true", "-rd", "offgrid=true", "-rd", "conn_drc=true",
            "-rd", "metal_top=11K", "-rd", "metal_level=5LM", "-rd", "mim_option=B",
            "-rd", f"report={report}"]
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    root = ET.parse(report).getroot()
    counts = {}
    for item in root.iter("item"):
        cat = item.findtext("category", "").strip("'")
        counts[cat] = counts.get(cat, 0) + 1
    return counts


def main():
    os.makedirs(WORK, exist_ok=True)
    bad = os.path.join(WORK, f"{TOP}_injected.gds")
    inject(ORIG, bad)
    res_bad = run_deck(bad, os.path.join(WORK, "drc_injected.lyrdb"))
    res_ok = run_deck(ORIG, os.path.join(WORK, "drc_original.lyrdb"))
    lines = ["# Lab 13 DRC error-injection test (GF180MCU KLayout deck: FEOL + BEOL + offgrid + connectivity)", "",
             f"original GDS : {sum(res_ok.values())} violations {res_ok}",
             f"injected copy: {sum(res_bad.values())} violations {res_bad}",
             "", "Injected: one 0.1 x 0.1 um Metal2 square at (1.0, 1.0) um; min Metal2 width/area rules apply."]
    open(os.path.join(HERE, "drc_injection_result.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
