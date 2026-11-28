/*
 * Copyright (c) 2026 Wahaj Ahmed
 * SPDX-License-Identifier: Apache-2.0
 *
 * tpu_array -- 2x2 weight-stationary systolic array.
 *
 *              act row 0 -->  PE00 ----> PE01
 *                              |          |
 *              act row 1 -->  PE10 ----> PE11
 *                              |          |
 *                            col0       col1     (partial sums flow down)
 *
 * PE(r,c) holds weight W[r][c]. For stream element e (one activation row
 * pair {a1,a0}) the column outputs are
 *     col0 = P00(a0) + P10(a1)     (valid 2 cycles after e enters row 0)
 *     col1 = P01(a0) + P11(a1)     (valid 3 cycles after e enters row 0)
 * Row 1 is fed one cycle later than row 0 (the systolic skew).
 *
 * PE index used by the weight write port: 0=PE00 1=PE01 2=PE10 3=PE11.
 */

`default_nettype none

module tpu_array #(
    parameter MIXED  = 1,
    parameter PACKED = 1,
    parameter ZSKIP  = 1,
    parameter WDEPTH = 8,
    parameter TAGW   = 3
) (
    input  wire              clk,
    input  wire              rst_n,
    input  wire              zskip_en,
    // weight write port (one LOAD_W data byte = two PEs of one row)
    input  wire [3:0]        w_we,       // per-PE write strobes
    input  wire              p_we,       // precision tags write strobe (all PEs)
    input  wire [TAGW-1:0]   w_addr,     // tile index
    input  wire [7:0]        w_byte,     // lo nibble -> column 0, hi nibble -> column 1
    input  wire [3:0]        w_mask,     // per-PE precision (1 = INT2)
    // row feeds (row 1 already skewed by one cycle)
    input  wire [3:0]        f0_act,
    input  wire [TAGW-1:0]   f0_tag,
    input  wire              f0_vld,
    input  wire [3:0]        f1_act,
    input  wire [TAGW-1:0]   f1_tag,
    input  wire              f1_vld,
    // column results
    output wire signed [8:0] col0,
    output wire signed [8:0] col1,
    output wire              col0_vld,   // col0 holds a valid element this cycle
    output wire              col1_vld,
    // activity
    output wire [2:0]        st_active,  // PEs doing useful work this cycle (0..4)
    output wire              st_mismatch // a row has PEs at different precision
);

    wire [3:0]      a00, a10, a01_unused, a11_unused;
    wire [TAGW-1:0] t00, t10, t01_unused, t11_unused;
    wire            v00, v10, v01_unused;
    wire            p00, p10, p01_unused, p11_unused;
    wire signed [7:0] s00, s01;
    wire       x00, x01, x10, x11;
    wire       pr00_unused, pr10_unused, pr01, pr11;

    tpu_pe #(.MIXED(MIXED), .PACKED(PACKED), .ZSKIP(ZSKIP), .WDEPTH(WDEPTH), .TAGW(TAGW),
             .PSW_IN(8), .PSW_OUT(8)) pe00 (
        .clk(clk), .rst_n(rst_n),
        .w_we(w_we[0]), .p_we(p_we), .w_addr(w_addr), .w_data(w_byte[3:0]), .w_prec(w_mask[0]),
        .zskip_en(zskip_en),
        .act_in(f0_act), .tag_in(f0_tag), .vld_in(f0_vld), .psum_in(8'sd0),
        .act_out(a00), .tag_out(t00), .vld_out(v00), .prec_out(p00), .psum_out(s00),
        .st_active(x00), .st_prec(pr00_unused));

    tpu_pe #(.MIXED(MIXED), .PACKED(PACKED), .ZSKIP(ZSKIP), .WDEPTH(WDEPTH), .TAGW(TAGW),
             .PSW_IN(8), .PSW_OUT(8)) pe01 (
        .clk(clk), .rst_n(rst_n),
        .w_we(w_we[1]), .p_we(p_we), .w_addr(w_addr), .w_data(w_byte[7:4]), .w_prec(w_mask[1]),
        .zskip_en(zskip_en),
        .act_in(a00), .tag_in(t00), .vld_in(v00), .psum_in(8'sd0),
        .act_out(a01_unused), .tag_out(t01_unused), .vld_out(v01_unused), .prec_out(p01_unused),
        .psum_out(s01),
        .st_active(x01), .st_prec(pr01));

    tpu_pe #(.MIXED(MIXED), .PACKED(PACKED), .ZSKIP(ZSKIP), .WDEPTH(WDEPTH), .TAGW(TAGW),
             .PSW_IN(8), .PSW_OUT(9)) pe10 (
        .clk(clk), .rst_n(rst_n),
        .w_we(w_we[2]), .p_we(p_we), .w_addr(w_addr), .w_data(w_byte[3:0]), .w_prec(w_mask[2]),
        .zskip_en(zskip_en),
        .act_in(f1_act), .tag_in(f1_tag), .vld_in(f1_vld), .psum_in(s00),
        .act_out(a10), .tag_out(t10), .vld_out(v10), .prec_out(p10), .psum_out(col0),
        .st_active(x10), .st_prec(pr10_unused));

    tpu_pe #(.MIXED(MIXED), .PACKED(PACKED), .ZSKIP(ZSKIP), .WDEPTH(WDEPTH), .TAGW(TAGW),
             .PSW_IN(8), .PSW_OUT(9)) pe11 (
        .clk(clk), .rst_n(rst_n),
        .w_we(w_we[3]), .p_we(p_we), .w_addr(w_addr), .w_data(w_byte[7:4]), .w_prec(w_mask[3]),
        .zskip_en(zskip_en),
        .act_in(a10), .tag_in(t10), .vld_in(v10), .psum_in(s01),
        .act_out(a11_unused), .tag_out(t11_unused), .vld_out(col1_vld), .prec_out(p11_unused),
        .psum_out(col1),
        .st_active(x11), .st_prec(pr11));

    assign col0_vld  = v10;

    assign st_active = {2'b00, x00} + {2'b00, x01} + {2'b00, x10} + {2'b00, x11};

    // The east PE of a row sees the same element one cycle after the west PE,
    // and the west PE forwards the precision it used (p00/p10) with the data.
    assign st_mismatch = (v00 && (pr01 != p00)) || (v10 && (pr11 != p10));

    wire _unused = &{1'b0, a01_unused, a11_unused, t01_unused, t11_unused,
                     v01_unused, p01_unused, p11_unused,
                     pr00_unused, pr10_unused};

endmodule
