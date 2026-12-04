# GitHub CI replay for the Tiny Tapeout GF 26e shuttle (4 Dec 2026)

Before pushing, every workflow this repository runs on GitHub was replayed locally on a
clean copy of exactly the files that will be pushed (`git ls-files`), in an Ubuntu 24.04
x86-64 container set up like the GitHub runner (`Dockerfile`). Versions were taken from
`TinyTapeout/tt-gds-action@ttgf26c` (the tag used by `.github/workflows/*.yaml`) and the
shuttle repository `TinyTapeout/tinytapeout-gf-26e`.

| workflow / job | GitHub environment | result | log |
|---|---|---|---|
| gds | tt-support-tools main 53ac72e, LibreLane 3.0.14, PDK 54435919 | harden OK, no Yosys warnings, util 72.8 %, tt_submission incl. .oas | gds_job.log |
| gds / precheck | tt-support-tools main precheck, Nix KLayout 0.30.8 + Magic 8.3.568, PDK e8daeda | 13/13 checks pass; GF180 DRC: 163 rule decks, 739 rules, 0 violations | precheck_job.log |
| gds / gl_test | Python 3.11, cocotb 2.1.0, TinyTapeout Icarus 13.0, netlist from the gds job | 13/13 tests pass | gl_job.log |
| test | Python 3.11, cocotb 2.1.0, Ubuntu Icarus 12.0 | 13/13 tests pass | test_job.log |
| docs | tt_tool --check-docs and --create-pdf (pandoc 3.1.3, typst 0.13.1) | pass, 4-page datasheet.pdf | docs_job.log |
| gds / viewer | GitHub Pages 3D viewer | not replayable offline (needs Pages) | - |

Projects already accepted on the GF 26e shuttle were built with the same LibreLane 3.0.14
and PDK 54435919 (their `pdk.json`), so this build matches what the shuttle expects.
The only difference from GitHub is CPU emulation (x86-64 on Apple Silicon) and that the
docs container needed `libcairo2`, which the GitHub runner image has preinstalled.
