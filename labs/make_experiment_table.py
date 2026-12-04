#!/usr/bin/env python3
"""Build labs/experiments.md: every place-and-route experiment that was run,
with its purpose and outcome (data read from each run's final metrics)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_metrics import summarise

EXP = "/Volumes/Shuttle/ccen621/exp"
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NOTES = [
    ("v2_d85", "v2: 2 rows, 8-bit counters, density 85%", None),
    ("expA", "v3, no input regs, 40 ns", "routes, but setup -15.6 ns: decode->multiply path"),
    ("expB", "v3, input regs, 40 ns", "routes, setup -25 ns, 93-95% utilisation"),
    ("v4c40", "v4 (2 rows) 40 ns", None), ("v4c50", "v4 (2 rows) 50 ns", None),
    ("v4c66", "v4 (2 rows) 66 ns", "setup closes, 926 slow-corner slew violations"),
    ("e2_m1_c66", "1 row, post-GRT repair, 66 ns", "slew at tt fixed; CTS builds 49 buffers"),
    ("e3_m1_c50", "1 row, post-GRT repair, 50 ns", None),
    ("f1_c50_d70", "+ CTS clustering knobs, 50 ns", "no effect on CTS"),
    ("f2_c40_d70", "same at 40 ns", "slow corner fails by 1.4 ns"),
    ("g1_derate50", "CTS sink-buffer derate 50%", "no effect"),
    ("h1_root8", "CTS root buffer clkbuf_8", "smaller clock buffers"),
    ("h2_fan20", "max fanout 20, 50 ns", "17 clock buffers instead of 49"),
    ("i1_fan20_c40", "max fanout 20, 40 ns", "closes at 40 ns"),
    ("i2_fan25_c40", "max fanout 25, 40 ns", "more slew violations"),
    ("j1_inreg1", "input registers on, 40 ns", "setup +10.7 ns"),
    ("j2_inreg0", "input registers off, 40 ns", "setup +4.0 ns"),
    ("k1_slew30", "slew repair margin 30/25 %", "slow-corner slew 75 -> 6 (first tapeout candidate)"),
    ("k2_fan16", "max fanout 16", None),
    ("sens_c30", "final config at 30 ns", "still closes (+0.03 ns): worst-case limit ~33 MHz"),
    ("sens_c20", "final config at 20 ns", "fails slow corner by 5.2 ns"),
    ("baseline_int4", "INT4-only baseline, final flow", "controlled baseline"),
    # --- warning clean-up round (remaining slew / cap violations) ---
    ("n3_ctsbuf24", "clock leaves clkbuf_2/4 only", "clock-root cap violation gone"),
    ("n1_ctsbuf24_s35", "+ slew margin 35/30 %", "4 slow-corner slew left"),
    ("n4_s35_d75", "slew margin 35/30 %, normal clock leaves", "cap violation back"),
    ("n2_ctswire150_s35", "clock max wire 150 um", "clock skew 1.26 ns: rejected"),
    ("p1_cts24_s40_35", "placement-stage slew margin 40 %", "OpenROAD repair crashed (1,333 nets to repair)"),
    ("p2_cts24_s35_40", "post-route slew margin 40 %", "0 slew/cap but 2,002 EST-0026 estimator warnings"),
    ("p4_cts24_s35_d80", "density 80 %", None),
    ("q1_cts24_pnr3_d75", "repair at tt+ss+ff corners (PNR_CORNERS)", "no help"),
    ("q3_cts24_pnr9_d75", "repair at all 9 corners", "identical to q1"),
    ("r4_cts24_s30_40_d75", "post-route slew margin 40 %", "0 slew/cap but EST-0026 warnings"),
    ("s2_cts24_s30_wl100", "buffer wires > 100 um", "0 slew/cap, but dlyb_1 delay cells used as wire buffers"),
    ("t2_cts24_wl120", "buffer wires > 120 um", "16 delay-cell wire buffers cost setup slack"),
    ("u4_cts24_nodly", "no dly* cells as buffers", None),
    ("u2_cts24_wl120_nodly", "wires > 120 um, no dly* cells", "all clean"),
    ("u3_cts24_wl150_nodly", "wires > 150 um, no dly* cells", "all clean: CHOSEN (= FINAL)"),
]


def main():
    rows = ["| run | what changed | A_logic (um2) | Ugross | Ucore | setup WNS (ns) | hold WNS (ns) | slew vio | cap vio | DRC | LVS | note |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, what, note in NOTES:
        run = os.path.join(EXP, name, "runs", "wokwi")
        if not os.path.exists(os.path.join(run, "final", "metrics.json")):
            rows.append(f"| {name} | {what} | - | - | - | - | - | - | - | - | - | flow stopped: {note or 'placement failed (design too large for the tile)'} |")
            continue
        r = summarise(run)
        rows.append(f"| {name} | {what} | {r['a_logic']:.0f} | {r['ugross']:.1%} | {r['ucore']:.1%} | "
                    f"{r['wns']:.2f} | {r['whs']:.2f} | {r['slew_vio']} | {r['cap_vio']} | {r['magic_drc']} | {r['lvs']} | {note or ''} |")
    r = summarise(os.path.join(REPO, "runs", "wokwi"))
    rows.append(f"| **FINAL** | official run in this repo | {r['a_logic']:.0f} | {r['ugross']:.1%} | {r['ucore']:.1%} | "
                f"{r['wns']:.2f} | {r['whs']:.2f} | {r['slew_vio']} | {r['cap_vio']} | {r['magic_drc']} | {r['lvs']} | tapeout candidate |")
    out = os.path.join(REPO, "labs", "experiments.md")
    with open(out, "w") as f:
        f.write("# Place-and-route experiments (CCEN 621 Micro-TPU)\n\n"
                "All runs: LibreLane 3.0.14, gf180mcuD, 1x1 tile (346.64 x 160.72 um). "
                "A_logic excludes fill/tap/endcap/decap cells (course definition). "
                "slew/cap vio = sign-off max-transition / max-capacitance violations summed over 9 corners.\n\n")
        f.write("\n".join(rows) + "\n")
    print("\n".join(rows))


if __name__ == "__main__":
    main()
