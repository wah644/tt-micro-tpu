/*
 * Copyright (c) 2026 Wahaj Ahmed
 * SPDX-License-Identifier: Apache-2.0
 *
 * tt_um_wah644_micro_tpu -- Mixed-Precision 2x2 Micro-TPU
 * CCEN 621/785 Project 2, Tiny Tapeout GF180 (gf180mcuD), 1x1 tile.
 *
 * A 2x2 weight-stationary systolic array of signed INT4 / packed-INT2
 * processing elements with per-PE, per-tile precision tags, brick-level
 * zero-operand isolation, a partial-sum register bank, and a byte-serial
 * host protocol. See docs/info.md for the full programming guide.
 *
 * "Local weight depth" (spec: 8/16) is the weight storage per PE in bits:
 * WDEPTH=2 tiles x 4 bits = 8 bits, WDEPTH=4 tiles = 16 bits.
 *
 * Module hierarchy
 *   tt_um_wah644_micro_tpu   pins, reset synchroniser, I/O registers
 *   +-- tpu_host_if          packet decoder, errors, bus turnaround, read-out
 *   +-- tpu_exec             wavefront sequencer + performance counters
 *   +-- tpu_array            2x2 systolic array
 *   |   +-- tpu_pe (x4)      local weight memory + mixed-precision MAC
 *   |       +-- tpu_brick (x4)  2-bit multiplier (only when PACKED=1)
 *   +-- tpu_psum_bank        ACCW-bit saturating accumulators
 */

`default_nettype none

module tt_um_wah644_micro_tpu #(
    parameter MIXED  = 1,    // 1: per-PE mixed precision (novel) 0: INT4-only baseline
    parameter PACKED = 0,    // 1: INT2 PEs compute two packed MACs (Bit-Fusion bricks)
    parameter ZSKIP  = 1,    // 1: zero-operand isolation hardware
    parameter WDEPTH = 2,    // weight tiles per PE: 2 = 8-bit, 4 = 16-bit local store
    parameter MROWS  = 1,    // result rows held in the bank (1, 2 or 4)
    parameter ACCW   = 12,   // accumulator width (12, 16 or 20)
    parameter CNTW   = 0,    // performance counter width (0 = counters removed)
    parameter INREG  = 1     // 1: register ui_in/uio_in before use
) (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

    localparam TAGW = (WDEPTH <= 2) ? 1 : (WDEPTH <= 4) ? 2 : (WDEPTH <= 8) ? 3 : 4;
    localparam CW   = (CNTW > 0) ? CNTW : 1;

    // ---------------- reset synchroniser (async assert, sync release) ----
    // ena is 1 whenever the design is selected (Tiny Tapeout), so shifting it
    // in costs nothing functionally: the design simply stays in reset while it
    // is not enabled, and the ena pin drives a real gate (antenna-safe).
    reg [1:0] rst_sync;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) rst_sync <= 2'b00;
        else        rst_sync <= {rst_sync[0], ena};
    end
    wire rst_ni = rst_sync[1];

    // ---------------- input registers ----------------
    wire [7:0] ui_q, uio_q;
    generate
        if (INREG != 0) begin : g_inreg
            reg [7:0] ui_r, uio_r;
            always @(posedge clk or negedge rst_ni) begin
                if (!rst_ni) begin
                    ui_r  <= 8'h00;
                    uio_r <= 8'h00;
                end else begin
                    ui_r  <= ui_in;
                    uio_r <= uio_in;
                end
            end
            assign ui_q  = ui_r;
            assign uio_q = uio_r;
        end else begin : g_noinreg
            // inputs used directly: the host changes them away from the
            // rising clock edge (Tiny Tapeout RP2040 host drives clk too)
            assign ui_q  = ui_in;
            assign uio_q = uio_in;
        end
    endgenerate

    // ---------------- interconnect ----------------
    wire              busy, done, mix, ovf;
    wire [CW-1:0]     cyc_cnt, act_cnt;
    wire [2:0]        rd_word;
    wire [ACCW-1:0]   rd_data;
    wire              feed, stream_end;
    wire [3:0]        w_we;
    wire              p_we;
    wire [TAGW-1:0]   w_addr;
    wire [7:0]        w_byte;
    wire [3:0]        w_mask;
    wire              exec_start, exec_acc;
    wire [TAGW-1:0]   exec_t0;
    wire              col0_vld, col1_vld;
    wire [1:0]        cfg_mm1;
    wire              cfg_zskip, cfg_sat;
    wire              clr_bank, clr_flags, clr_cnt, abort;
    wire [7:0]        uo_d, uio_d, oe_d;

    wire [3:0]        f0_act, f1_act;
    wire [TAGW-1:0]   f0_tag, f1_tag;
    wire              f0_vld, f1_vld;
    wire signed [8:0] col0, col1;
    wire [2:0]        st_active;
    wire              st_mismatch;
    wire              b0_we, b0_add, b1_we, b1_add;
    wire [1:0]        b0_row, b1_row;

    tpu_host_if #(.MIXED(MIXED), .PACKED(PACKED), .ZSKIP(ZSKIP), .WDEPTH(WDEPTH), .TAGW(TAGW),
                  .MROWS(MROWS), .ACCW(ACCW), .CNTW(CNTW), .INREG(INREG)) u_host (
        .clk(clk), .rst_n(rst_ni), .ui(ui_q), .uio(uio_q),
        .busy(busy), .done(done), .mix(mix), .ovf(ovf),
        .cyc_cnt(cyc_cnt), .act_cnt(act_cnt),
        .rd_word(rd_word), .rd_data(rd_data),
        .w_we(w_we), .p_we(p_we), .w_addr(w_addr), .w_byte(w_byte), .w_mask(w_mask),
        .exec_start(exec_start), .exec_t0(exec_t0), .exec_acc(exec_acc),
        .feed(feed), .stream_end(stream_end),
        .cfg_mm1(cfg_mm1), .cfg_zskip(cfg_zskip), .cfg_sat(cfg_sat),
        .clr_bank(clr_bank), .clr_flags(clr_flags), .clr_cnt(clr_cnt), .abort(abort),
        .uo_status(uo_d), .uio_data(uio_d), .uio_dir(oe_d));

    tpu_exec #(.TAGW(TAGW), .CNTW(CNTW)) u_exec (
        .clk(clk), .rst_n(rst_ni),
        .start(exec_start), .t0(exec_t0), .mm1(cfg_mm1), .acc(exec_acc),
        .feed(feed), .feed_byte(w_byte), .stream_end(stream_end),
        .abort(abort), .clr_flags(clr_flags), .clr_cnt(clr_cnt),
        .f0_act(f0_act), .f0_tag(f0_tag), .f0_vld(f0_vld),
        .f1_act(f1_act), .f1_tag(f1_tag), .f1_vld(f1_vld),
        .col0_vld(col0_vld), .col1_vld(col1_vld),
        .st_active(st_active), .st_mismatch(st_mismatch),
        .b0_we(b0_we), .b0_row(b0_row), .b0_add(b0_add),
        .b1_we(b1_we), .b1_row(b1_row), .b1_add(b1_add),
        .busy(busy), .done(done), .mix(mix),
        .cyc_cnt(cyc_cnt), .act_cnt(act_cnt));

    tpu_array #(.MIXED(MIXED), .PACKED(PACKED), .ZSKIP(ZSKIP), .WDEPTH(WDEPTH), .TAGW(TAGW)) u_array (
        .clk(clk), .rst_n(rst_ni), .zskip_en(cfg_zskip),
        .w_we(w_we), .p_we(p_we), .w_addr(w_addr), .w_byte(w_byte), .w_mask(w_mask),
        .f0_act(f0_act), .f0_tag(f0_tag), .f0_vld(f0_vld),
        .f1_act(f1_act), .f1_tag(f1_tag), .f1_vld(f1_vld),
        .col0(col0), .col1(col1), .col0_vld(col0_vld), .col1_vld(col1_vld),
        .st_active(st_active), .st_mismatch(st_mismatch));

    tpu_psum_bank #(.MROWS(MROWS), .ACCW(ACCW)) u_bank (
        .clk(clk), .rst_n(rst_ni), .clr(clr_bank), .clr_ovf(clr_flags), .sat_en(cfg_sat),
        .we0(b0_we), .row0(b0_row), .add0(b0_add), .din0(col0),
        .we1(b1_we), .row1(b1_row), .add1(b1_add), .din1(col1),
        .rd_word(rd_word), .rd_data(rd_data), .ovf(ovf));

    // ---------------- outputs ----------------
    // Every output comes straight from flip-flops through at most a small
    // multiplexer, so pins are deterministic; TT allows 20% of the clock
    // period for the output path, which is ample at 25 MHz.
    assign uo_out  = uo_d;
    assign uio_out = uio_d;
    assign uio_oe  = oe_d;


endmodule
