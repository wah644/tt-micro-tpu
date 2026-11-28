/*
 * Copyright (c) 2026 Wahaj Ahmed
 * SPDX-License-Identifier: Apache-2.0
 *
 * tpu_pe -- one weight-stationary processing element of the 2x2 Micro-TPU.
 *
 * Derived from the systolic_pe of RVCE-ECE/Systolic-array (Dilip C,
 * Apache-2.0): same weight-stationary west->east activation / north->south
 * partial-sum dataflow, shared masked multiplier and zero-operand skip.
 * Extended here with: signed arithmetic, a local multi-tile weight memory,
 * a per-tile precision tag, Bit-Fusion style 2-bit bricks, and brick-level
 * operand isolation.
 *
 * Every cycle the PE receives an activation nibble from the west together
 * with the TILE TAG of the weight tile it belongs to. The tag selects the
 * PE's weight and precision from its local memory, so the weights and the
 * precision change exactly in step with the data wavefront (no pipeline
 * drain is needed when a job chains several tiles).
 *
 *   INT4 mode (prec=0): a, w are signed 4-bit; P = a*w
 *   INT2 mode (prec=1, PACKED=0, tapeout): the low 2-bit digits are signed
 *       INT2 values; P = a[1:0]*w[1:0], computed on the same 4x4 multiplier
 *       by sign-extending the digits.
 *   INT2 mode (prec=1, PACKED=1, sweep option): Bit-Fusion bricks, each
 *       nibble holds two signed INT2 values, P = a_hi*w_hi + a_lo*w_lo
 *       (in INT4 mode the four bricks fuse: a*w = 16HH + 4(HL+LH) + LL)
 *   Baseline (MIXED=0): a plain signed 4x4 multiplier, INT4 only.
 *
 * Zero-operand suppression (ZSKIP=1, zskip_en=1): when either operand (as
 * seen at the PE's current precision) is zero, or the slot is a pipeline
 * bubble, the multiplier's activation input is forced to zero (operand
 * isolation): its inputs stop switching and the product is exactly zero.
 * In a weight-stationary array a zero weight silences that PE for the whole
 * tile. (With PACKED=1 the same gating works per 2-bit brick.)
 */

`default_nettype none

module tpu_pe #(
    parameter MIXED   = 1,   // 1: per-PE INT4/INT2 precision; 0: INT4-only baseline
    parameter PACKED  = 1,   // 1: INT2 mode does two packed MACs per cycle
    parameter ZSKIP   = 1,   // 1: zero-operand operand-isolation hardware present
    parameter WDEPTH  = 8,   // local weight memory depth (tiles)
    parameter TAGW    = 3,   // log2(WDEPTH)
    parameter PSW_IN  = 8,   // partial-sum input width
    parameter PSW_OUT = 8    // partial-sum output width
) (
    input  wire                      clk,
    input  wire                      rst_n,
    // local weight memory write port
    input  wire                      w_we,       // write the weight nibble
    input  wire                      p_we,       // write the precision tag
    input  wire [TAGW-1:0]           w_addr,
    input  wire [3:0]                w_data,
    input  wire                      w_prec,     // 1 = this tile is INT2 in this PE
    input  wire                      zskip_en,
    // from the west neighbour (or the feeder)
    input  wire [3:0]                act_in,
    input  wire [TAGW-1:0]           tag_in,
    input  wire                      vld_in,
    // from the north neighbour
    input  wire signed [PSW_IN-1:0]  psum_in,
    // to the east neighbour
    output reg  [3:0]                act_out,
    output reg  [TAGW-1:0]           tag_out,
    output reg                       vld_out,
    output reg                       prec_out,   // precision this PE used (for row-mismatch check)
    // to the south neighbour
    output reg  signed [PSW_OUT-1:0] psum_out,
    // activity this cycle (combinational, for the performance counters)
    output wire                      st_active,  // the multiplier did useful work
    output wire                      st_prec     // precision applied this cycle
);

    // ------------------------------------------------------------------
    // Local weight memory: WDEPTH tiles x (4-bit weight + 1-bit precision)
    // ------------------------------------------------------------------
    reg [3:0] wmem [0:WDEPTH-1];
    reg       pmem [0:WDEPTH-1];

    always @(posedge clk) begin
        if (w_we) wmem[w_addr] <= w_data;
        if (p_we) pmem[w_addr] <= w_prec;
    end

    wire [3:0] w    = wmem[tag_in];
    wire       prec = (MIXED != 0) ? pmem[tag_in] : 1'b0;

    assign st_prec = prec;

    wire zs = (ZSKIP != 0) && zskip_en;
    wire signed [7:0] prod;          // product of this cycle (0 when idle)

    generate
        if ((MIXED != 0) && (PACKED != 0)) begin : g_bricks
            // ---- packed INT2: Bit-Fusion bricks (sweep option) ----
            wire [1:0] a_hi = act_in[3:2];
            wire [1:0] a_lo = act_in[1:0];
            wire [1:0] w_hi = w[3:2];
            wire [1:0] w_lo = w[1:0];
            wire use_x  = !prec;                 // cross bricks HL, LH (INT4 only)
            wire lo_sgn = prec;                  // low digits are signed in INT2 mode
            wire z_ah = (a_hi == 2'b00), z_al = (a_lo == 2'b00);
            wire z_wh = (w_hi == 2'b00), z_wl = (w_lo == 2'b00);
            wire en_hh = vld_in          && !(zs && (z_ah || z_wh));
            wire en_hl = vld_in && use_x && !(zs && (z_ah || z_wl));
            wire en_lh = vld_in && use_x && !(zs && (z_al || z_wh));
            wire en_ll = vld_in          && !(zs && (z_al || z_wl));
            // operand isolation: an idle brick's activation digit is forced to 00
            wire [1:0] in_hh = en_hh ? a_hi : 2'b00;
            wire [1:0] in_hl = en_hl ? a_hi : 2'b00;
            wire [1:0] in_lh = en_lh ? a_lo : 2'b00;
            wire [1:0] in_ll = en_ll ? a_lo : 2'b00;
            wire signed [4:0] p_hh, p_hl, p_lh, p_ll;
            tpu_brick b_hh (.a(in_hh), .a_signed(1'b1),   .w(w_hi), .w_signed(1'b1),   .p(p_hh));
            tpu_brick b_hl (.a(in_hl), .a_signed(1'b1),   .w(w_lo), .w_signed(1'b0),   .p(p_hl));
            tpu_brick b_lh (.a(in_lh), .a_signed(1'b0),   .w(w_hi), .w_signed(1'b1),   .p(p_lh));
            tpu_brick b_ll (.a(in_ll), .a_signed(lo_sgn), .w(w_lo), .w_signed(lo_sgn), .p(p_ll));
            wire signed [7:0] q_hh = {{3{p_hh[4]}}, p_hh};
            wire signed [7:0] q_hl = {{3{p_hl[4]}}, p_hl};
            wire signed [7:0] q_lh = {{3{p_lh[4]}}, p_lh};
            wire signed [7:0] q_ll = {{3{p_ll[4]}}, p_ll};
            // fuse: INT4 -> 16*HH + 4*(HL+LH) + LL ; packed INT2 -> HH + LL
            wire signed [7:0] hh_sh = prec ? q_hh : (q_hh <<< 4);
            assign prod      = hh_sh + ((q_hl + q_lh) <<< 2) + q_ll;
            assign st_active = en_hh | en_hl | en_lh | en_ll;
        end else if (MIXED != 0) begin : g_mask
            // ---- tapeout configuration: one signed 4x4 multiplier shared by
            // both precisions. INT2 operands are the low 2-bit digits,
            // sign-extended to 4 bits (the base design's "masked multiplier",
            // made signed and per-PE). ----
            wire [3:0] ax = prec ? {{2{act_in[1]}}, act_in[1:0]} : act_in;
            wire [3:0] wx = prec ? {{2{w[1]}},      w[1:0]}      : w;
            wire nz = (ax != 4'd0) && (wx != 4'd0);
            wire en = vld_in && !(zs && !nz);
            wire [3:0] a_iso = en ? ax : 4'd0;       // operand isolation
            assign prod      = $signed(a_iso) * $signed(wx);
            assign st_active = en;
        end else begin : g_base
            // ---- controlled baseline: fixed signed INT4 x INT4 ----
            wire nz = (act_in != 4'd0) && (w != 4'd0);
            wire en = vld_in && !(zs && !nz);
            wire [3:0] a_iso = en ? act_in : 4'd0;   // operand isolation
            assign prod      = $signed(a_iso) * $signed(w);
            assign st_active = en;
        end
    endgenerate

    // ------------------------------------------------------------------
    // Systolic registers: forward activation/tag east, partial sum south
    // ------------------------------------------------------------------
    wire signed [PSW_OUT-1:0] psum_in_x;
    wire signed [PSW_OUT-1:0] prod_x;
    generate
        if (PSW_OUT > PSW_IN) begin : g_sx_in
            assign psum_in_x = {{(PSW_OUT-PSW_IN){psum_in[PSW_IN-1]}}, psum_in};
        end else begin : g_eq_in
            assign psum_in_x = psum_in;
        end
        if (PSW_OUT > 8) begin : g_sx_p
            assign prod_x = {{(PSW_OUT-8){prod[7]}}, prod};
        end else begin : g_eq_p
            assign prod_x = prod;
        end
    endgenerate

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) vld_out <= 1'b0;
        else        vld_out <= vld_in;
    end

    // data registers are qualified by vld_out: no reset needed (saves area)
    always @(posedge clk) begin
        act_out  <= act_in;
        tag_out  <= tag_in;
        prec_out <= prec;
        psum_out <= psum_in_x + prod_x;
    end

endmodule
