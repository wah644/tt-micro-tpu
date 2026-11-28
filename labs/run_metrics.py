#!/usr/bin/env python3
"""Summarise a LibreLane run: area/utilisation (course definitions), timing
per corner, sign-off checks. usage: run_metrics.py RUN_DIR [RUN_DIR ...] [--md]

A_logic = placed functional standard cells, INCLUDING timing-repair and
clock buffers, EXCLUDING fill, decap, tap, endcap and antenna cells
(CCEN 621 project brief, section 1).  Ugross = A_logic / A_tile,
Ucore = A_logic / A_core.
"""
import json, os, sys

FUNCTIONAL = ["sequential_cell", "multi_input_combinational_cell", "inverter", "buffer",
              "tie_cell", "timing_repair_buffer", "clock_buffer", "clock_inverter"]
EXCLUDED = ["fill_cell", "tap_cell", "endcap_cell", "antenna_cell", "decap_cell"]


def summarise(run):
    d = json.load(open(os.path.join(run, "final", "metrics.json")))
    g = lambda k, dflt=None: d.get(k, dflt)
    a_logic = sum(g(f"design__instance__area__class:{c}", 0) for c in FUNCTIONAL)
    a_excl = {c: g(f"design__instance__area__class:{c}", 0) for c in EXCLUDED}
    die = g("design__die__area"); core = g("design__core__area")
    r = dict(run=os.path.basename(os.path.dirname(run.rstrip("/"))) if run.rstrip("/").endswith("wokwi") else os.path.basename(run.rstrip("/")),
             a_logic=a_logic, a_tile=die, a_core=core,
             ugross=a_logic / die, ucore=a_logic / core,
             cells=sum(g(f"design__instance__count__class:{c}", 0) for c in FUNCTIONAL),
             ffs=g("design__instance__count__class:sequential_cell", 0),
             repair_buf=g("design__instance__area__class:timing_repair_buffer", 0),
             clk_buf=g("design__instance__area__class:clock_buffer", 0),
             wns=g("timing__setup__ws"), whs=g("timing__hold__ws"),
             setup_vio=g("timing__setup_vio__count"), hold_vio=g("timing__hold_vio__count"),
             slew_vio=g("design__max_slew_violation__count"), cap_vio=g("design__max_cap_violation__count"),
             fanout_vio=g("design__max_fanout_violation__count"),
             route_drc=g("route__drc_errors"), magic_drc=g("magic__drc_error__count"),
             klayout_drc=g("klayout__drc_error__count"), lvs=g("design__lvs_error__count"),
             antenna_nets=g("antenna__violating__nets"), wirelength=g("route__wirelength"),
             skew=g("clock__skew__worst_setup"), excluded=a_excl)
    corners = {}
    for k, v in d.items():
        if k.startswith("timing__setup__ws__corner:"):
            corners.setdefault(k.split(":")[1], {})["setup"] = v
        if k.startswith("timing__hold__ws__corner:"):
            corners.setdefault(k.split(":")[1], {})["hold"] = v
    r["corners"] = corners
    return r


def main():
    md = "--md" in sys.argv
    for run in [a for a in sys.argv[1:] if not a.startswith("--")]:
        r = summarise(run)
        print(f"== {run}")
        print(f"  A_logic {r['a_logic']:.0f} um2 ({r['cells']} cells, {r['ffs']} FFs; repair bufs {r['repair_buf']:.0f}, clock bufs {r['clk_buf']:.0f})")
        print(f"  Ugross {r['ugross']:.1%}   Ucore {r['ucore']:.1%}   (tile {r['a_tile']}, core {r['a_core']})")
        print(f"  setup WNS {r['wns']:.3f} ns ({r['setup_vio']} vio)   hold WNS {r['whs']:.3f} ns ({r['hold_vio']} vio)")
        print(f"  slew vio {r['slew_vio']}  cap vio {r['cap_vio']}  fanout vio {r['fanout_vio']}  skew {r['skew']}")
        print(f"  route DRC {r['route_drc']}  magic DRC {r['magic_drc']}  klayout DRC {r['klayout_drc']}  LVS {r['lvs']}  antenna nets {r['antenna_nets']}  wirelength {r['wirelength']}")
        for c in sorted(r["corners"]):
            v = r["corners"][c]
            print(f"    {c:20s} setup {v.get('setup', float('nan')):8.3f}  hold {v.get('hold', float('nan')):7.3f}")


if __name__ == "__main__":
    main()
