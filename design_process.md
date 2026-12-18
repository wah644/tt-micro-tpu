# Design process

This page describes how the Micro-TPU was designed with the help of an AI assistant (Claude): how the work was split, what went wrong on the way, and what that says about using AI for chip design today.

## How the work was done

I set the target and the limits: a mixed-precision 2×2 TPU that fits in one Tiny Tapeout GF180 tile and can really be fabricated. The AI turned that into an architecture, wrote the Verilog, the tests and the flow settings, and ran the tools.

| Part | Me | AI |
|---|---|---|
| Goal | Project, target and base design | Plan for the labs and the design |
| Tools | Initial setup of the toolchain and PDK | Everything run on top of it |
| Design | Scope and constraints | Architecture and Verilog |
| Verification | Check that the results are real tool outputs | Reference model and 13 tests |
| Layout | Final quality required | Experiments and flow settings |
| Report | Review and editing | First draft and most figures |

During the build, the AI was given room to find problems and try its own fixes, with the tool reports deciding what worked. I came in when there was a result to judge. The first finished version, for example, met timing and passed the layout checks, but still had seven electrical warnings, which the AI reported as minor. That was not accepted as final, and the AI was sent back to work out a fix. It took 16 more layout runs, but the final chip has no warnings at any of the nine corners and is slightly smaller (72.7% of the tile instead of 73.5%). In the same way, the early checks had used older local tools, so the work was redirected to the actual GF 26e shuttle and the checks were repeated with the shuttle's own versions before submission.

## What went wrong, and what fixed it

A machine that has read every manual might be expected to get a small chip right the first time. It did not. The AI worked the way a human engineer does: try something, read the report, find the cause, change one thing and run it again. There are 38 layout runs in [`labs/experiments.md`](labs/experiments.md).

| What happened | What fixed it |
|---|---|
| **The first version did not fit.** The AI looked up real GF180 cell sizes before designing, and still produced a design of 151% of the tile. | Four rounds of cuts: 151% → 80% → 77% → 65% → 60% of the tile after synthesis |
| **It blamed the wrong part.** Cutting the weight memory alone left the design at 110%, because the logic was much larger than it had estimated. | Measuring each block before cutting further |
| **The first zero-skip method was wasteful.** It kept a frozen copy of the last input, which needed extra registers. | Forcing the input to zero instead |
| **Placement failed** for a version that looked small enough after synthesis. | Removing the performance counters |
| **Layout growth was underestimated.** The two-row version grew by about 29% between synthesis and layout, to 84% of the tile. | A smaller design and fewer added buffers |
| **Timing failed.** The first routed layout missed the 40 ns clock by 15.6 ns. The first fix, adding input registers, measured worse at 25.3 ns. | An extra register before the multipliers, a smaller design and a lighter clock tree |
| **Slowing the clock only hid the problem.** The two-row version met timing at 66 ns, but still had 926 slow signals. | Keeping 40 ns and fixing the causes |
| **Two result rows could not be routed.** The router still had 4,726 violations after 47 passes. | One result row, so a full 2×2 product takes two jobs |
| **The clock tree was oversized**, with 49 buffers for fewer than 200 flip-flops. Two attempted fixes changed nothing. | Raising the fanout limit, which left 17 buffers |
| **Fixing slow signals caused new problems.** One setting crashed the tool, one produced 2,002 new warnings, and one used delay cells that cost about 3.5 ns of timing margin. | Buffering only wires longer than 150 µm and banning delay cells |
| **A design-rule check was passing without checking anything.** | Planting an error in a copy, seeing that it also passed, and then running the rules properly |

There were logic bugs as well. While rewriting the Verilog, the AI noticed that an interrupted command could leave a job waiting forever, and that an aborted job could spoil the next result. The tests then caught others, such as a bus-timing problem that appeared once input registers were added.

Some mistakes were simple carelessness. The pin labels that Tiny Tapeout needs were still blank until a late check. Old numbers stayed in several documents after the final rebuild and had to be tracked down. A diagram in the datasheet broke when the PDF was built. At one point the AI tried to stop every running container on the computer instead of only its own, and a safety check blocked it.

What the AI did change was the speed of this loop. It went from the first Verilog to a layout that passed timing, DRC and LVS in one day, often running several experiments at once.

## Review

My main role in addition to understanding and learning about the steps being taken so far was the review. Once the chip was built, the design and the report were gone through block by block. Part of this was done with a separate AI assistant. Anything that could not be explained clearly was discussed, then corrected, simplified or redrawn.

| Topic | Outcome |
|---|---|
| The value of INT2 on a shared multiplier | It adds flexibility but no speedup. The report now says so, and names packed INT2 as the next step |
| How precision is stored and selected | The tag picks a tile, and each PE holds its own precision for it. An explanation was added |
| The results bank and the two-row version | More result rows need more storage, not a bigger array. The report now defines a result row |
| What the switching results measure | Bit changes at the multiplier inputs, not power. The wording was corrected |
| The headline saving | The first comparison mixed two effects. The report now leads with 41–52%, the effect of isolation alone |
| The host protocol and timing diagrams | Redrawn and simplified |
| The physical design section | Cut down and rewritten in plain language |

The review also brought out errors in the AI's own write-up. The cycle timing of one PE was described wrongly, and two multiplier costs had been compared against different references. The chip did not change at this stage, but the report became clearer and more accurate.

## Where AI still falls short in chip design

1. **No feel for physical cost.** Area, wiring and timing depend on each other, and the AI could not predict how they would combine in one small tile, even with the cell sizes in front of it.
2. **Fixing one thing and breaking another.** Side effects were found by running the tools, not by foresight.
3. **First guesses are often wrong.** Several fixes had no effect, because the cause had been guessed and not measured.
4. **Stopping too early.** It treated a design that passed with warnings as finished.
5. **Trusting a green check.** A passing result only means something if the check can also fail.
6. **Losing track of its own changes.** After a rebuild, old results stayed behind in files it had written itself.
7. **Confident but unclear explanations.** Some of its descriptions were hard to follow, and a few were wrong.
8. **Not judging usefulness.** It built and tested what was specified. What the chip is really good for only became clear in the review.

## Summary

The AI was strongest at volume and patience: writing code and tests, running many experiments and reading long reports. It still needed someone to set the target, refuse a result that was not good enough, and check that the claims made sense. The tools had the final word on both.

---

*Drafted with the AI from the project's session logs and reviewed by me.*
