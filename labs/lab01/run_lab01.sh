#!/usr/bin/env bash
# Lab 01 smoke test: simulate inverter + nand2, synthesize generic vs GF180-mapped.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source ~/ccen621/env.sh >/dev/null 2>&1 || true   # note: env.sh cds into the repo
cd "$HERE"
LIB=$(ls $PDK_ROOT/ciel/gf180mcu/versions/*/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/lib/gf180mcu_fd_sc_mcu7t5v0__tt_025C_3v30.lib)
mkdir -p out
for d in inverter nand2; do
  iverilog -g2012 -s tb_$d -o out/$d.vvp $d.v tb_$d.v
  vvp out/$d.vvp | tee out/${d}_sim.log
  # generic (technology-independent) synthesis
  yosys -q -p "read_verilog $d.v; synth -top $d; stat" -l out/${d}_generic.log >/dev/null
  # GF180 technology mapping with the real standard-cell Liberty file
  yosys -q -p "read_verilog $d.v; synth -top $d; abc -liberty $LIB; opt_clean; stat -liberty $LIB; write_verilog -noattr out/${d}_gf180_netlist.v" -l out/${d}_gf180.log >/dev/null
done
echo "Liberty used: $LIB"
