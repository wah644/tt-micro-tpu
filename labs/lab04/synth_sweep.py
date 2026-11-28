#!/usr/bin/env python3
"""Lab 04 -- Yosys synthesis + GF180 technology-mapping parameter sweep.

For every configuration the RTL is synthesised with Yosys, flip-flops are
mapped with dfflibmap and logic with ABC against the GF180MCU-D 7-track
Liberty file (typical corner, 3.3 V). Cell area is reported together with an
*estimate* of gross tile utilisation (area / 1x1 tile area). The real numbers
come from the LibreLane run (labs 6-8); these are pre-layout estimates.

usage: python3 synth_sweep.py [--quick] [--configs NAME ...]
"""
import argparse, csv, itertools, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(REPO, "src")
SOURCES = ["project.v", "tpu_host_if.v", "tpu_exec.v", "tpu_array.v",
           "tpu_pe.v", "tpu_brick.v", "tpu_psum_bank.v"]
TOP = "tt_um_wah644_micro_tpu"
TILE_W, TILE_H = 346.64, 160.72          # 1x1 GF180 tile (src/user_config.json)
TILE_AREA = TILE_W * TILE_H              # 55,712 um^2


def find_lib():
    root = os.environ.get("PDK_ROOT", "/Volumes/Shuttle/ccen621/pdk")
    vdir = os.path.join(root, "ciel", "gf180mcu", "versions")
    for v in sorted(os.listdir(vdir)):
        p = os.path.join(vdir, v, "gf180mcuD", "libs.ref", "gf180mcu_fd_sc_mcu7t5v0", "lib",
                         "gf180mcu_fd_sc_mcu7t5v0__tt_025C_3v30.lib")
        if os.path.exists(p):
            return p
    sys.exit("GF180 liberty not found -- source ~/ccen621/env.sh first")


def synth(params, lib, logdir, name):
    chp = " ".join(f"-chparam {k} {v}" for k, v in params.items())
    srcs = " ".join(os.path.join(SRC, s) for s in SOURCES)
    script = (f"read_verilog {srcs}; hierarchy -check -top {TOP} {chp}; "
              f"synth -top {TOP} -flatten; dfflibmap -liberty {lib}; "
              f"abc -liberty {lib}; opt_clean; stat -liberty {lib}")
    log = os.path.join(logdir, f"{name}.log")
    subprocess.run(["yosys", "-q", "-l", log, "-p", script], check=True,
                   stdout=subprocess.DEVNULL)
    txt = open(log).read()
    area = float(re.findall(r"Chip area for module .*?: ([\d.]+)", txt)[-1])
    cells = int(re.findall(r"^\s+(\d+)\s+\S+\s+cells$", txt, re.M)[-1])
    ffs = sum(int(n) for n, c in re.findall(r"^\s+(\d+)\s+\S+\s+gf180mcu_fd_sc_mcu7t5v0__(\w+)$", txt, re.M)
              if c.startswith("dff"))
    return area, cells, ffs


BASE = dict(MIXED=1, PACKED=0, ZSKIP=1, WDEPTH=2, MROWS=1, ACCW=12, CNTW=0, INREG=1)


def configs(quick):
    out = []
    if quick:
        return [("default", dict(BASE))]
    out.append(("TAPEOUT (default)", dict(BASE)))
    # 1) local weight store per PE: WDEPTH tiles x 4 bit (spec: 8/16 bit = 2/4 tiles);
    #    8 and 16 *tiles* are the literal reading of "depth 8/16"
    for d in (1, 4, 8, 16):
        out.append((f"wdepth{d}", dict(BASE, WDEPTH=d)))
    # 2) accumulator width (spec: 12/16/20)
    for a in (16, 20):
        out.append((f"accw{a}", dict(BASE, ACCW=a)))
    # 3) packed INT2 (spec: optional packed INT2 mode, Bit-Fusion bricks)
    out.append(("packed1", dict(BASE, PACKED=1)))
    # 4) zero-skip hardware off
    out.append(("zskip0", dict(BASE, ZSKIP=0)))
    # 5) result bank rows
    for r in (2, 4):
        out.append((f"mrows{r}", dict(BASE, MROWS=r)))
    # 6) interface options traded for area/timing
    out.append(("inreg0", dict(BASE, INREG=0)))
    out.append(("counters8", dict(BASE, CNTW=8)))
    # 7) controlled baseline: homogeneous INT4 array, identical buffers
    out.append(("baseline_int4", dict(BASE, MIXED=0, PACKED=0, ZSKIP=0)))
    # 8) the first, full-featured version (2 rows, 8 tiles, 16-bit, counters)
    out.append(("v1_full_feature", dict(BASE, WDEPTH=8, MROWS=2, ACCW=16, CNTW=8, PACKED=1)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--set", nargs="*", default=[], help="override BASE, e.g. WDEPTH=4")
    ap.add_argument("--out", default=os.path.join(HERE, "sweep"))
    a = ap.parse_args()
    for kv in a.set:
        k, v = kv.split("=")
        BASE[k] = int(v)
    os.makedirs(a.out, exist_ok=True)
    lib = find_lib()
    rows = []
    for name, p in configs(a.quick):
        area, cells, ffs = synth(p, lib, a.out, name)
        r = dict(name=name, **p, cells=cells, ffs=ffs, area_um2=round(area, 1),
                 ugross_est=round(area / TILE_AREA, 3))
        rows.append(r)
        print(f"{name:18s} cells={cells:5d} ffs={ffs:4d} area={area:9.1f} um2 "
              f"Ugross~{area / TILE_AREA:5.1%}", flush=True)
    with open(os.path.join(a.out, "sweep.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    main()
