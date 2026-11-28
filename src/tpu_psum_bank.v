/*
 * Copyright (c) 2026 Wahaj Ahmed
 * SPDX-License-Identifier: Apache-2.0
 *
 * tpu_psum_bank -- result register bank C[m][c], m < MROWS, c in {0,1}.
 *
 * Each array column has its own write port: column 0 owns the even words
 * (C[m][0]), column 1 the odd words (C[m][1]). A write either overwrites
 * the word with the sign-extended 9-bit column sum (implemented as an add
 * to zero) or accumulates into it. Accumulation is ACCW bits wide; on
 * overflow the result saturates to the most positive / most negative value
 * (sat_en=1) or wraps (sat_en=0), and in both cases the sticky overflow
 * flag is raised.
 *
 * Read-out word index: word = 2*m + c.
 */

`default_nettype none

module tpu_psum_bank #(
    parameter MROWS = 2,     // rows of C held on chip (2 or 4)
    parameter ACCW  = 12     // accumulator width (12/16/20)
) (
    input  wire              clk,
    input  wire              rst_n,
    input  wire              clr,       // zero every word
    input  wire              clr_ovf,   // clear the sticky overflow flag
    input  wire              sat_en,
    // column 0 write port
    input  wire              we0,
    input  wire [1:0]        row0,
    input  wire              add0,
    input  wire signed [8:0] din0,
    // column 1 write port
    input  wire              we1,
    input  wire [1:0]        row1,
    input  wire              add1,
    input  wire signed [8:0] din1,
    // read port
    input  wire [2:0]        rd_word,
    output wire [ACCW-1:0]   rd_data,
    output reg               ovf
);

    localparam NW = 2 * MROWS;
    localparam [ACCW-1:0] MAXV = {1'b0, {(ACCW-1){1'b1}}};
    localparam [ACCW-1:0] MINV = {1'b1, {(ACCW-1){1'b0}}};

    wire [NW*ACCW-1:0] flat;              // word k at [k*ACCW +: ACCW]

    // one saturating accumulate unit per column
    function [ACCW:0] acc_fn;             // returns {overflow, result}
        input [ACCW-1:0] old;
        input [8:0]      d;
        input            add;
        input            sat;
        input            clr_i;
        reg   [ACCW:0]   s;
        reg   [ACCW-1:0] base;
        reg              o;
        begin
            base = add ? old : {ACCW{1'b0}};                 // overwrite = add to 0
            s    = {base[ACCW-1], base} + {{(ACCW+1-9){d[8]}}, d};
            o    = (s[ACCW] != s[ACCW-1]);
            if (clr_i)
                acc_fn = {1'b0, {ACCW{1'b0}}};
            else if (o && sat)
                acc_fn = {1'b1, (s[ACCW] ? MINV : MAXV)};
            else
                acc_fn = {o, s[ACCW-1:0]};
        end
    endfunction

    wire [ACCW-1:0] old0 = flat[{row0, 1'b0}*ACCW +: ACCW];
    wire [ACCW-1:0] old1 = flat[{row1, 1'b1}*ACCW +: ACCW];
    wire [ACCW:0]   r0   = acc_fn(old0, din0, add0, sat_en, clr);
    wire [ACCW:0]   r1   = acc_fn(old1, din1, add1, sat_en, clr);

    genvar g;
    generate
        for (g = 0; g < NW; g = g + 1) begin : g_word
            reg  [ACCW-1:0] q;
            // even words belong to column 0, odd words to column 1
            wire hit = (g % 2 == 0) ? (we0 && (row0 == g / 2)) : (we1 && (row1 == g / 2));
            wire [ACCW-1:0] nv = (g % 2 == 0) ? r0[ACCW-1:0] : r1[ACCW-1:0];
            always @(posedge clk or negedge rst_n) begin
                if (!rst_n)          q <= {ACCW{1'b0}};
                else if (clr || hit) q <= clr ? {ACCW{1'b0}} : nv;
            end
            assign flat[g*ACCW +: ACCW] = q;
        end
    endgenerate

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            ovf <= 1'b0;
        else if (clr_ovf)
            ovf <= 1'b0;
        else if ((we0 && r0[ACCW]) || (we1 && r1[ACCW]))
            ovf <= 1'b1;
    end

    assign rd_data = flat[rd_word[$clog2(NW)-1:0]*ACCW +: ACCW];

    wire _unused = &{1'b0, rd_word};

endmodule
