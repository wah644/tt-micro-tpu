# Place-and-route experiments (CCEN 621 Micro-TPU)

All runs: LibreLane 3.0.14, gf180mcuD, 1x1 tile (346.64 x 160.72 um). A_logic excludes fill/tap/endcap/decap cells (course definition).

| run | what changed | A_logic (um2) | Ugross | Ucore | setup WNS (ns) | hold WNS (ns) | slew vio (worst corner) | DRC | LVS | note |
|---|---|---|---|---|---|---|---|---|---|---|
| v2_d85 | v2: 2 rows, 8-bit counters, density 85% | - | - | - | - | - | - | - | - | flow stopped: placement failed (design too large for the tile) |
| expA | v3, no input regs, 40 ns | 46549 | 83.6% | 89.6% | -15.58 | 0.21 | 799 | 0 | 0 | routes, but setup -15.6 ns: decode->multiply path |
| expB | v3, input regs, 40 ns | 47515 | 85.3% | 91.4% | -25.34 | 0.20 | 964 | 0 | 0 | routes, setup -25 ns, 93-95% utilisation |
| v4c40 | v4 (2 rows) 40 ns | 46900 | 84.2% | 90.3% | -9.92 | 0.16 | 903 | 0 | 0 |  |
| v4c50 | v4 (2 rows) 50 ns | 46958 | 84.3% | 90.4% | -6.61 | 0.16 | 903 | 0 | 0 |  |
| v4c66 | v4 (2 rows) 66 ns | 46958 | 84.3% | 90.4% | 5.29 | 0.17 | 926 | 0 | 0 | setup closes, 926 slow-corner slew violations |
| e2_m1_c66 | 1 row, post-GRT repair, 66 ns | 44705 | 80.2% | 86.0% | 17.55 | 0.14 | 281 | 0 | 0 | slew at tt fixed; CTS builds 49 buffers |
| e3_m1_c50 | 1 row, post-GRT repair, 50 ns | 44705 | 80.2% | 86.0% | 4.75 | 0.14 | 281 | 0 | 0 |  |
| f1_c50_d70 | + CTS clustering knobs, 50 ns | 43711 | 78.5% | 84.1% | 6.86 | 0.14 | 194 | 0 | 0 | no effect on CTS |
| f2_c40_d70 | same at 40 ns | 43711 | 78.5% | 84.1% | -1.38 | 0.14 | 194 | 0 | 0 | slow corner fails by 1.4 ns |
| g1_derate50 | CTS sink-buffer derate 50% | 43711 | 78.5% | 84.1% | 6.86 | 0.14 | 194 | 0 | 0 | no effect |
| h1_root8 | CTS root buffer clkbuf_8 | 41900 | 75.2% | 80.6% | 7.45 | 0.14 | 155 | 0 | 0 | smaller clock buffers |
| h2_fan20 | max fanout 20, 50 ns | 39797 | 71.4% | 76.6% | 14.05 | 0.17 | 56 | 0 | 0 | 17 clock buffers instead of 49 |
| i1_fan20_c40 | max fanout 20, 40 ns | 39797 | 71.4% | 76.6% | 4.05 | 0.17 | 56 | 0 | 0 | closes at 40 ns |
| i2_fan25_c40 | max fanout 25, 40 ns | 39735 | 71.3% | 76.5% | 4.21 | 0.17 | 75 | 0 | 0 | more slew violations |
| j1_inreg1 | input registers on, 40 ns | 39094 | 70.2% | 75.2% | 10.69 | 0.19 | 75 | 0 | 0 | setup +10.7 ns |
| j2_inreg0 | input registers off, 40 ns | 38789 | 69.6% | 74.6% | 3.97 | 0.15 | 65 | 0 | 0 | setup +4.0 ns |
| k1_slew30 | slew repair margin 30/25 % | 40962 | 73.5% | 78.8% | 11.05 | 0.19 | 6 | 0 | 0 | slow-corner slew 75 -> 6: CHOSEN |
| k2_fan16 | max fanout 16 | 39129 | 70.2% | 75.3% | 10.01 | 0.19 | 74 | 0 | 0 |  |
| sens_c30 | final config at 30 ns | 40962 | 73.5% | 78.8% | 1.05 | 0.19 | 6 | 0 | 0 | still closes (+1.0 ns) |
| sens_c20 | final config at 20 ns | 44552 | 80.0% | 85.7% | -5.09 | 0.19 | 21 | 0 | 0 | fails slow corner by 5.1 ns |
| baseline_int4 | INT4-only baseline, final flow | 38870 | 69.8% | 74.8% | 9.52 | 0.16 | 19 | 0 | 0 | controlled baseline |
| **FINAL** | official run in this repo | 40962 | 73.5% | 78.8% | 11.05 | 0.19 | 6 | 0 | 0 | tapeout candidate |
