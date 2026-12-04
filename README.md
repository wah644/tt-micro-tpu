![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# Mixed-Precision 2x2 Micro-TPU (Tiny Tapeout GF180)

CCEN 621/785 Open-Source ASIC Design, Project 2 by Wahaj Ahmed.

A 2x2 weight-stationary systolic array, like a tiny Google TPU, that fits in one Tiny Tapeout
GF180MCU tile (346.64 x 160.72 um). Every processing element (PE) multiplies signed
**INT4 or INT2** numbers, chosen per PE and per weight tile. The precision tag travels with
the data, so the PEs change precision in the middle of a stream without draining the
array. Zero operands are isolated so that the multipliers stop switching.

- How the chip works, the pinout and the protocol: [docs/info.md](docs/info.md)
- Every experiment that was run: [labs/experiments.md](labs/experiments.md)

## Final results (official run `runs/wokwi`, LibreLane 3.0.14, gf180mcuD)

| metric | value |
|---|---|
| clock | 25 MHz (40 ns), closes at all 9 PVT/RC corners |
| worst setup slack | +10.03 ns (slow 125 C / 3.0 V / max RC); +23.7 ns typical |
| worst hold slack | +0.13 ns (fast corner) |
| functional cell area A_logic | 40,477 um^2 (1,465 cells, 194 flip-flops) |
| Ugross = A_logic / A_tile | **72.7 %** (target >= 60 %) |
| Ucore = A_logic / A_core | 77.9 % |
| max-slew / max-cap violations | 0 / 0 at all 9 corners |
| routing DRC / Magic DRC / KLayout GF180 DRC | 0 / 0 / pass |
| LVS (Netgen) | circuits match uniquely |
| antenna violations | 0 |
| Tiny Tapeout precheck | 13/13 checks pass (current GitHub version: KLayout 0.30.8, full GF180 deck, 0 violations) |
| GitHub workflows (replayed locally for shuttle GF 26e) | gds, precheck, gl_test, test and docs pass: [labs/lab15/github_ci_replay](labs/lab15/github_ci_replay/README.md) |
| tests | 13/13 cocotb tests pass on RTL **and** on the gate-level netlist |

## Repository layout

| path | contents |
|---|---|
| `src/` | Verilog RTL: `project.v` (TT top), `tpu_host_if.v`, `tpu_exec.v`, `tpu_array.v`, `tpu_pe.v`, `tpu_brick.v`, `tpu_psum_bank.v`; `config.json` (flow settings) |
| `test/` | cocotb tests (`test.py`), golden model (`tpu_model.py`), host driver (`tpu_host.py`), evaluation (`eval.py`), waveform scenario (`wave.py`) |
| `labs/labNN/` | evidence for each of the 15 course labs (logs, reports, scripts) |
| `labs/figures/` | diagrams and charts, with the scripts that make them |
| `docs/info.md` | Tiny Tapeout datasheet |

## Reproduce

```sh
source ~/ccen621/env.sh                        # venv, PDK_ROOT, PDK=gf180mcuD
cd test && make -B                             # RTL regression (13 tests)
cd .. && python3 tt/tt_tool.py --pdk $PDK --create-user-config
python3 tt/tt_tool.py --pdk $PDK --harden      # full RTL -> GDS flow (about 2.5 min)
cp runs/wokwi/final/pnl/*.pnl.v test/gate_level_netlist.v
cd test && make -B GATES=yes                   # gate-level regression
```

## Credits

- Base design idea: [RVCE-ECE/Systolic-array](https://github.com/RVCE-ECE/Systolic-array) (Dilip C et al., Apache-2.0):
  weight-stationary 2x2 PE array, shared masked multiplier, zero-operand skip.
- Background: Jouppi et al., *In-Datacenter Performance Analysis of a TPU* (2017);
  Sharma et al., *Bit Fusion* (2018).
- Tiny Tapeout GF180 template and tools: [TinyTapeout](https://tinytapeout.com).
