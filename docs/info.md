<!---
This file is used to generate the Tiny Tapeout project datasheet.
-->

## How it works

**Mixed-Precision 2x2 Micro-TPU** is a tiny weight-stationary systolic array: four
processing elements (PEs) arranged 2x2 multiply a stream of activation vectors by a
stationary 2x2 weight matrix, like a miniature Google TPU.

```
   activation row 0 --> PE00 --> PE01          PE(r,c) holds weight W[r][c]
                         |         |           activations flow east,
   activation row 1 --> PE10 --> PE11          partial sums flow south
                         |         |
                        C[0]      C[1]  --> 12-bit saturating accumulators
```

Key features (CCEN 621/785 Project 2):

* **Signed INT4 or INT2 arithmetic chosen per PE.** Every PE shares one signed
  4x4 multiplier between both precisions (INT2 operands are sign-extended low
  2-bit digits).
* **Precision tags travel with the weights.** Each PE stores two weight *tiles*
  (8 bits of local weight storage), each with its own precision bit. One job can
  chain both tiles: every activation carries the tag of its tile, so each PE switches
  weight *and* precision exactly when the new tile's first activation reaches it.
  The systolic wavefront stays valid and the array never drains between tiles.
* **Zero-operand suppression.** When an operand is zero the multiplier input is
  forced to zero (operand isolation), so the multiplier does not switch.
* **Partial-sum register bank** with 12-bit saturating (or wrapping) accumulation and
  a sticky overflow flag; jobs can accumulate onto earlier results (K-tiling).
* **Byte-serial host protocol** following the CCEN 621 transaction contract, with
  error checking, load/execute interlocks and a defined bus turnaround.

One job streams T = 1 or 2 activation bytes `{x1, x0}` (byte j uses tile t0+j):

`C[c] (+)= sum_j ( P(x0_j, W_t[0][c]) + P(x1_j, W_t[1][c]) )`

where P is a signed INT4 product, or a signed INT2 product of the low 2-bit digits
when that PE's tile is tagged INT2. A full 2x2 GEMM C = A x W is two jobs (one per
row of A).

## How to test

### Pins

| pin | direction | function |
|---|---|---|
| `ui_in[7:5]` | in | opcode: 0 NOP, 1 CONFIG, 2 LOAD_W, 3 reserved, 4 EXEC, 5 READ, 6 CLEAR, 7 DIAG |
| `ui_in[4:3]` | in | precision field for LOAD_W: 00 per-PE mask, 01 all INT2, 10 all INT4, 11 INT8 (rejected) |
| `ui_in[2]` | in | start (first byte of a packet) |
| `ui_in[1]` | in | last (final byte of a packet) |
| `ui_in[0]` | in | valid (a byte is offered this cycle) |
| `uio[7:0]` | bidir | data byte: host to chip when `uio_oe=0x00`, chip to host when `uio_oe=0xFF` |
| `uo_out[0]` | out | ready (idle, accepts a packet) |
| `uo_out[1]` | out | busy (job running) |
| `uo_out[2]` | out | done (sticky) |
| `uo_out[3]` | out | error (sticky, details via DIAG) |
| `uo_out[4]` | out | read data valid on `uio_out` |
| `uo_out[5]` | out | accumulator overflow (sticky) |
| `uo_out[6]` | out | last job mixed precisions inside a PE row |
| `uo_out[7]` | out | chip is driving `uio` |

Inputs are sampled on the rising clock edge; change them while the clock is low (the
demo-board RP2040 drives the clock). Each cycle with `valid=1` transfers one byte.

### Packets

| opcode | bytes | meaning |
|---|---|---|
| CONFIG (1) | `{4'b0, sat_en, zskip_en, 2'b00}` | saturation and zero-skip enables (reset: both 1) |
| LOAD_W (2) | `{tile, int2_mask}`, `{w01, w00}`, `{w11, w10}` | load a 2x2 weight tile (signed nibbles); mask bit i = PE i uses INT2 (PE0=00, 1=01, 2=10, 3=11) |
| EXEC (4) | `{t0, T-1, 1'b0, acc}` then T activation bytes `{x1, x0}` | run a job; `acc=1` adds onto the bank instead of overwriting |
| READ (5) | - | read C[0], C[1] as 2 bytes each (LSB first, sign-extended) |
| CLEAR (6) | `{3'b0, abort, invalidate_tiles, 1'b0, clr_flags, clr_bank}` | clears; `abort` stops a running job safely |
| DIAG (7) | - | read `0x54`, two parameter bytes, the error register, `{tile_valid, sat, zskip, M-1}` |

**Reading:** drive READ/DIAG with `start=1, valid=1` for one cycle and stop driving
`uio`. After one turnaround cycle the chip sets `uio_oe=0xFF` and puts the first byte
on `uio_out` (`uo_out[4]=1`). Each further cycle with the same opcode and `valid=1`
advances to the next byte (visible one cycle later); `last=1` on that cycle, or any
other opcode, releases the bus. Only drive `uio` while `uio_oe` reads `0x00`.

**Error register bits (DIAG byte 3):** 0 BUSY (command during a job), 1 PREC
(INT8 request), 2 TILE (tile out of range / not loaded), 3 ACT (stream shorter than
T bytes or bad row count), 4 LEN (packet too long), 5 PROTO (malformed or interrupted
packet, reserved opcode), 6 RD (read past the end), 7 BUS (host wrote while the chip
drove `uio`).

### Worked example: mixed precision switched mid-stream

1. CLEAR `0x07`.
2. LOAD_W tile 0, all INT4: `0x00, 0x21, 0x43` gives W0 = [[1,2],[3,4]].
3. LOAD_W tile 1 with PE00/PE01 in INT2 (mask `0x3`): `0x13, 0xF1, 0x6E`.
4. EXEC `0x04, 0x12, 0x21` (t0=0, T=2). The first byte uses tile 0 (all INT4), the
   second uses tile 1: row 0 switches to INT2 in the middle of the wavefront.
5. Wait for `ready`, then READ 4 bytes: `02 00 13 00`, i.e. C = [2, 19].

The cocotb suite in `test/` (13 self-checking tests against the golden Python model
`test/tpu_model.py`) exercises every command, error and corner case.

## External hardware

None required: the RP2040 on the Tiny Tapeout demo board can drive the clock, the
inputs and the bidirectional bus, and read the outputs.
