# Controlled baseline vs novel design (CCEN 621 Project 2)

Baseline (from the project brief): a homogeneous four-PE INT4 array with identical
buffers. In this repo it is the same RTL built with `MIXED=0 ZSKIP=0`, so the
controller, bank, host interface and flow settings are identical. Both were hardened
with the final flow configuration (40 ns clock, density 70 %, max fanout 20).

| metric | INT4 baseline | Micro-TPU (novel) | difference |
|---|---|---|---|
| precision | INT4 only | INT4 or INT2 per PE, per weight tile | - |
| zero-operand isolation | no | yes | - |
| synthesised area (LibreLane) | 31,901 um^2 | 33,516 um^2 | +5.1 % |
| post-layout A_logic | 38,870 um^2 | 40,962 um^2 | +5.4 % |
| Ugross / Ucore | 69.8 % / 74.8 % | 73.5 % / 78.8 % | - |
| flip-flops | 183 | 194 | +11 (precision tags, mismatch logic) |
| worst setup slack @ 40 ns | +9.52 ns | +11.05 ns | both close |
| worst hold slack | +0.16 ns | +0.19 ns | both close |
| slow-corner slew violations | 19 | 6 | - |
| DRC / LVS / antenna | clean | clean | - |
| busy cycles, 2-tile chained job | 6 | 6 | same controller |
| busy cycles, drained (2 jobs) | 10 | 10 | chaining saves 40 % in both |
| PE active fraction, 50 % zero activations, dense weights | 100 % | 50 % | -50 % |
| PE active fraction, 50 % zero activations, 50 % pruned weights | 100 % | 24 % | -76 % |
| multiplier-input toggles, 50 % pruned weights, 0/25/50/75 % zero activations | 716 / 612 / 408 / 176 | 406 / 288 / 244 / 74 | -43 / -53 / -40 / -58 % |
| relative RMS error vs float (random 1x2 x 2x2) | 3.9 % (INT4) | 3.9 % INT4, 18.0 % mixed, 25.6 % INT2 | precision is a choice |

Data: `labs/lab03/eval_novel.json`, `labs/lab03/eval_baseline.json`, `labs/lab03/numerics.json`,
`labs/experiments.md` (runs `baseline_int4` and FINAL).
