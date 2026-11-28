#!/usr/bin/env bash
# Copy the key reports of the official LibreLane run (runs/wokwi, git-ignored)
# and of the local checks into labs/labNN/ so they live in the repository.
# usage: labs/collect_evidence.sh   (run after tt_tool.py --harden)
set -uo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd -P)"
R="$REPO/runs/wokwi"
A=/Volumes/Shuttle/ccen621/archive
L="$REPO/labs"
cp_if() { [ -e "$1" ] && cp "$1" "$2"; }
mkdir -p "$L"/lab0{2,3,4,5,6,7,8,9} "$L"/lab1{0,1,2,3,4,5}

# lab 02: RTL structure + lint/latch evidence
( cd "$REPO/src" && wc -l *.v ) > "$L/lab02/rtl_line_counts.txt"
cp_if "$R/01-verilator-lint/verilator-lint.log" "$L/lab02/verilator_lint.log"
cp_if "$R/06-yosys-synthesis/reports/latch.rpt" "$L/lab02/latch_check.rpt"
cp_if "$R/06-yosys-synthesis/reports/chk.rpt" "$L/lab02/yosys_check.rpt"

# lab 03: regression logs
cp_if "$A/rtl_final.log" "$L/lab03/rtl_regression.log"
cp_if "$A/gl_final.log" "$L/lab03/gate_level_regression.log"
cp_if "$A/eval_novel.json" "$L/lab03/eval_novel.json"
cp_if "$A/eval_base.json" "$L/lab03/eval_baseline.json"

# lab 04: final synthesis statistics
cp_if "$R/06-yosys-synthesis/reports/stat.rpt" "$L/lab04/final_synthesis_stat.rpt"

# lab 05: constraints + pre-layout timing
cp_if "$R/final/sdc/tt_um_wah644_micro_tpu.sdc" "$L/lab05/tt_um_wah644_micro_tpu.sdc"
for c in nom_tt_025C_3v30; do
  head -c 60000 "$R/12-openroad-staprepnr/$c/max.rpt" > "$L/lab05/prepnr_setup_$c.rpt"
  head -c 60000 "$R/12-openroad-staprepnr/$c/min.rpt" > "$L/lab05/prepnr_hold_$c.rpt"
  cp_if "$R/12-openroad-staprepnr/$c/checks.rpt" "$L/lab05/prepnr_checks_$c.rpt"
done

# lab 06: floorplan + power grid
grep -h -E "IFP-|TAP-" "$R"/13-openroad-floorplan/*.log "$R"/19-openroad-tapendcapinsertion/*.log > "$L/lab06/floorplan_summary.log"
cp_if "$R/21-openroad-generatepdn/openroad-generatepdn.log" "$L/lab06/pdn.log"
cp_if "$R/30-checker-powergridviolations/checker-powergridviolations.log" "$L/lab06/power_grid_check.log"
cp_if "$R/58-openroad-irdropreport/openroad-irdropreport.log" "$L/lab06/ir_drop.log"

# lab 08: placement
cp_if "$R/28-openroad-globalplacement/openroad-globalplacement.log" "$L/lab08/global_placement.log"
cp_if "$R/32-openroad-repairdesignpostgpl/openroad-repairdesignpostgpl.log" "$L/lab08/repair_design.log"
cp_if "$R/34-openroad-detailedplacement/openroad-detailedplacement.log" "$L/lab08/detailed_placement.log"

# lab 09: clock tree
cp_if "$R/35-openroad-cts/openroad-cts.log" "$L/lab09/cts.log"
for s in 31-openroad-stamidpnr 36-openroad-stamidpnr-1; do
  cp_if "$R/$s/nom_tt_025C_3v30/skew.max.rpt" "$L/lab09/${s}_skew.rpt" 2>/dev/null || true
  [ -f "$R/$s/openroad-stamidpnr.log" ] && head -c 60000 "$R/$s/openroad-stamidpnr.log" > "$L/lab09/${s}.log"
done
cp_if "$R/57-openroad-stapostpnr/nom_tt_025C_3v30/clock.rpt" "$L/lab09/postpnr_clock.rpt"
cp_if "$R/57-openroad-stapostpnr/nom_tt_025C_3v30/skew.max.rpt" "$L/lab09/postpnr_skew_max.rpt"

# lab 10/11: routing
cp_if "$R/39-openroad-globalrouting/openroad-globalrouting.log" "$L/lab10/global_routing.log"
cp_if "$R/41-openroad-repairdesignpostgrt/openroad-repairdesignpostgrt.log" "$L/lab10/repair_design_post_grt.log"
cp_if "$R/46-openroad-detailedrouting/openroad-detailedrouting.log" "$L/lab11/detailed_routing.log"
cp_if "$R/48-openroad-checkantennas-1/openroad-checkantennas-1.log" "$L/lab11/antenna_check.log"
cp_if "$R/52-odb-reportwirelength/odb-reportwirelength.log" "$L/lab11/wirelength.log"

# lab 12: sign-off STA with extracted parasitics (all 9 corners)
for c in "$R"/57-openroad-stapostpnr/*/; do
  n=$(basename "$c"); [ -f "$c/max.rpt" ] || continue
  head -c 60000 "$c/max.rpt" > "$L/lab12/setup_$n.rpt"
  head -c 60000 "$c/min.rpt" > "$L/lab12/hold_$n.rpt"
  cp_if "$c/checks.rpt" "$L/lab12/checks_$n.rpt"
done
cp_if "$R/57-openroad-stapostpnr/summary.rpt" "$L/lab12/sta_summary.rpt"
cp_if "$R/56-openroad-rcx/openroad-rcx.log" "$L/lab12/rcx.log"

# lab 13: DRC + LVS
cp_if "$R/64-magic-drc/reports/drc_violations.magic.rpt" "$L/lab13/magic_drc.rpt"
cp "$R"/64-magic-drc/reports/* "$L/lab13/" 2>/dev/null
cp_if "$R/68-netgen-lvs/reports/lvs.netgen.rpt" "$L/lab13/lvs.netgen.rpt"
cp_if "$REPO/tt/precheck/reports/results.md" "$L/lab13/tt_precheck_results.md"

# lab 14: Tiny Tapeout integration
cp_if "$REPO/info.yaml" "$L/lab14/info.yaml"

# lab 15: release manifest
cp_if "$REPO/tt/precheck/reports/results.md" "$L/lab15/tt_precheck_results.md"
cp_if "$REPO/tt/precheck/reports/results.xml" "$L/lab15/tt_precheck_results.xml"
cp_if "$R/final/metrics.csv" "$L/lab15/final_metrics.csv"
cp_if "$R/pdk.json" "$L/lab15/pdk.json"
{
  echo "# Release manifest -- $(date '+%Y-%m-%d %H:%M %Z')"
  echo "source commit (template base): $(git -C "$REPO" rev-parse HEAD)"
  echo "librelane: $(python3 -c "import json;print(json.load(open('$R/resolved.json'))['meta']['librelane_version'])" 2>/dev/null)"
  echo "pdk: $(cat "$R/pdk.json" 2>/dev/null | tr -d '\n')"
  echo
  echo "sha256 checksums:"
  ( cd "$R/final" && shasum -a 256 gds/*.gds lef/*.lef nl/*.v pnl/*.v spef/*/*.spef sdc/*.sdc 2>/dev/null )
} > "$L/lab15/manifest.txt"
echo "evidence collected into $L"
