# Place-and-route experiments (CCEN 621 Micro-TPU)

All runs: LibreLane 3.0.14, gf180mcuD, 1x1 tile (346.64 x 160.72 um). A_logic excludes fill/tap/endcap/decap cells (course definition). slew/cap vio = sign-off max-transition / max-capacitance violations summed over 9 corners.

| run | what changed | A_logic (um2) | Ugross | Ucore | setup WNS (ns) | hold WNS (ns) | slew vio | cap vio | DRC | LVS | note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| v2_d85 | v2: 2 rows, 8-bit counters, density 85% | - | - | - | - | - | - | - | - | - | flow stopped: placement failed (design too large for the tile) |
| expA | v3, no input regs, 40 ns | 46549 | 83.6% | 89.6% | -15.58 | 0.21 | 799 | 0 | 0 | 0 | routes, but setup -15.6 ns: decode->multiply path |
| expB | v3, input regs, 40 ns | 47515 | 85.3% | 91.4% | -25.34 | 0.20 | 964 | 1 | 0 | 0 | routes, setup -25 ns, 93-95% utilisation |
| v4c40 | v4 (2 rows) 40 ns | 46900 | 84.2% | 90.3% | -9.92 | 0.16 | 903 | 0 | 0 | 0 |  |
| v4c50 | v4 (2 rows) 50 ns | 46958 | 84.3% | 90.4% | -6.61 | 0.16 | 903 | 0 | 0 | 0 |  |
| v4c66 | v4 (2 rows) 66 ns | 46958 | 84.3% | 90.4% | 5.29 | 0.17 | 926 | 0 | 0 | 0 | setup closes, 926 slow-corner slew violations |
| e2_m1_c66 | 1 row, post-GRT repair, 66 ns | 44705 | 80.2% | 86.0% | 17.55 | 0.14 | 281 | 1 | 0 | 0 | slew at tt fixed; CTS builds 49 buffers |
| e3_m1_c50 | 1 row, post-GRT repair, 50 ns | 44705 | 80.2% | 86.0% | 4.75 | 0.14 | 281 | 1 | 0 | 0 |  |
| f1_c50_d70 | + CTS clustering knobs, 50 ns | 43711 | 78.5% | 84.1% | 6.86 | 0.14 | 194 | 1 | 0 | 0 | no effect on CTS |
| f2_c40_d70 | same at 40 ns | 43711 | 78.5% | 84.1% | -1.38 | 0.14 | 194 | 1 | 0 | 0 | slow corner fails by 1.4 ns |
| g1_derate50 | CTS sink-buffer derate 50% | 43711 | 78.5% | 84.1% | 6.86 | 0.14 | 194 | 1 | 0 | 0 | no effect |
| h1_root8 | CTS root buffer clkbuf_8 | 41900 | 75.2% | 80.6% | 7.45 | 0.14 | 155 | 1 | 0 | 0 | smaller clock buffers |
| h2_fan20 | max fanout 20, 50 ns | 39797 | 71.4% | 76.6% | 14.05 | 0.17 | 56 | 1 | 0 | 0 | 17 clock buffers instead of 49 |
| i1_fan20_c40 | max fanout 20, 40 ns | 39797 | 71.4% | 76.6% | 4.05 | 0.17 | 56 | 1 | 0 | 0 | closes at 40 ns |
| i2_fan25_c40 | max fanout 25, 40 ns | 39735 | 71.3% | 76.5% | 4.21 | 0.17 | 75 | 1 | 0 | 0 | more slew violations |
| j1_inreg1 | input registers on, 40 ns | 39094 | 70.2% | 75.2% | 10.69 | 0.19 | 75 | 1 | 0 | 0 | setup +10.7 ns |
| j2_inreg0 | input registers off, 40 ns | 38789 | 69.6% | 74.6% | 3.97 | 0.15 | 65 | 1 | 0 | 0 | setup +4.0 ns |
| k1_slew30 | slew repair margin 30/25 % | 40962 | 73.5% | 78.8% | 11.05 | 0.19 | 6 | 1 | 0 | 0 | slow-corner slew 75 -> 6 (first tapeout candidate) |
| k2_fan16 | max fanout 16 | 39129 | 70.2% | 75.3% | 10.01 | 0.19 | 74 | 1 | 0 | 0 |  |
| sens_c30 | final config at 30 ns | 40477 | 72.7% | 77.9% | 0.03 | 0.13 | 0 | 0 | 0 | 0 | still closes (+0.03 ns): worst-case limit ~33 MHz |
| sens_c20 | final config at 20 ns | 44249 | 79.4% | 85.1% | -5.18 | 0.17 | 5 | 0 | 0 | 0 | fails slow corner by 5.2 ns |
| baseline_int4 | INT4-only baseline, final flow | 38146 | 68.5% | 73.4% | 12.47 | 0.15 | 2 | 0 | 0 | 0 | controlled baseline |
| n3_ctsbuf24 | clock leaves clkbuf_2/4 only | 40537 | 72.8% | 78.0% | 10.06 | 0.17 | 22 | 0 | 0 | 0 | clock-root cap violation gone |
| n1_ctsbuf24_s35 | + slew margin 35/30 % | 41808 | 75.0% | 80.5% | 10.08 | 0.16 | 4 | 0 | 0 | 0 | 4 slow-corner slew left |
| n4_s35_d75 | slew margin 35/30 %, normal clock leaves | 42247 | 75.8% | 81.3% | 10.09 | 0.16 | 2 | 1 | 0 | 0 | cap violation back |
| n2_ctswire150_s35 | clock max wire 150 um | 42418 | 76.1% | 81.6% | 9.75 | 0.10 | 2 | 0 | 0 | 0 | clock skew 1.26 ns: rejected |
| p1_cts24_s40_35 | placement-stage slew margin 40 % | - | - | - | - | - | - | - | - | - | flow stopped: OpenROAD repair crashed (1,333 nets to repair) |
| p2_cts24_s35_40 | post-route slew margin 40 % | 43917 | 78.8% | 84.5% | 10.22 | 0.17 | 0 | 0 | 0 | 0 | 0 slew/cap but 2,002 EST-0026 estimator warnings |
| p4_cts24_s35_d80 | density 80 % | 41816 | 75.1% | 80.5% | 9.67 | 0.12 | 4 | 0 | 0 | 0 |  |
| q1_cts24_pnr3_d75 | repair at tt+ss+ff corners (PNR_CORNERS) | 40482 | 72.7% | 77.9% | 10.25 | 0.15 | 17 | 0 | 0 | 0 | no help |
| q3_cts24_pnr9_d75 | repair at all 9 corners | 40482 | 72.7% | 77.9% | 10.25 | 0.15 | 17 | 0 | 0 | 0 | identical to q1 |
| r4_cts24_s30_40_d75 | post-route slew margin 40 % | 43496 | 78.1% | 83.7% | 10.57 | 0.16 | 0 | 0 | 0 | 0 | 0 slew/cap but EST-0026 warnings |
| s2_cts24_s30_wl100 | buffer wires > 100 um | 42367 | 76.0% | 81.5% | 3.88 | 0.17 | 0 | 0 | 0 | 0 | 0 slew/cap, but dlyb_1 delay cells used as wire buffers |
| t2_cts24_wl120 | buffer wires > 120 um | 41641 | 74.7% | 80.1% | 6.47 | 0.16 | 0 | 0 | 0 | 0 | 16 delay-cell wire buffers cost setup slack |
| u4_cts24_nodly | no dly* cells as buffers | 40073 | 71.9% | 77.1% | 10.30 | 0.14 | 4 | 0 | 0 | 0 |  |
| u2_cts24_wl120_nodly | wires > 120 um, no dly* cells | 40763 | 73.2% | 78.4% | 10.00 | 0.13 | 0 | 0 | 0 | 0 | all clean |
| u3_cts24_wl150_nodly | wires > 150 um, no dly* cells | 40477 | 72.7% | 77.9% | 10.03 | 0.13 | 0 | 0 | 0 | 0 | all clean: CHOSEN (= FINAL) |
| **FINAL** | official run in this repo | 40477 | 72.7% | 77.9% | 10.03 | 0.13 | 0 | 0 | 0 | 0 | tapeout candidate |
