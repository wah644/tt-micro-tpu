/*
 * Copyright (c) 2026 Wahaj Ahmed
 * SPDX-License-Identifier: Apache-2.0
 *
 * tpu_brick -- 2-bit x 2-bit "BitBrick" multiplier (after Bit Fusion,
 * Sharma et al., ISCA 2018, ref [5] of the project brief).
 *
 * Each operand is a 2-bit digit that is either signed (two's complement,
 * range -2..1) or unsigned (range 0..3). The digit is widened to 3 bits
 * (sign- or zero-extended) and the 3x3 signed product is returned.
 * Product range is -6..9, which fits a 5-bit signed result.
 *
 * Four bricks fuse into one signed INT4 x INT4 multiplier, or split into
 * two independent signed INT2 x INT2 products (packed INT2 mode).
 */

`default_nettype none

module tpu_brick (
    input  wire [1:0]        a,         // activation digit
    input  wire              a_signed,  // 1: a is signed, 0: unsigned
    input  wire [1:0]        w,         // weight digit
    input  wire              w_signed,  // 1: w is signed, 0: unsigned
    output wire signed [4:0] p          // a * w
);

    wire signed [2:0] ax = {a_signed & a[1], a};
    wire signed [2:0] wx = {w_signed & w[1], w};
    wire signed [5:0] full = ax * wx;   // 3x3 signed -> 6 bits, |p| <= 9

    assign p = full[4:0];

    wire _unused = full[5];

endmodule
