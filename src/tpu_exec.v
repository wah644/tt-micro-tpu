/*
 * Copyright (c) 2026 Wahaj Ahmed
 * SPDX-License-Identifier: Apache-2.0
 *
 * tpu_exec -- execution controller ("wavefront sequencer").
 *
 * A job multiplies M activation rows by T chained weight tiles:
 *     C[m][c] (+)= sum_{j<T} ( P_0c(tile t0+j, x0) + P_1c(tile t0+j, x1) )
 * where element e = j*M + m is the e-th activation byte {x1,x0} streamed by
 * the host inside the EXEC packet (tile-major order). Chaining tiles extends
 * the reduction (K) dimension WITHOUT draining the array between tiles:
 * every element carries its own tile tag, so each PE switches weight and
 * precision exactly when the first element of the next tile reaches it.
 * Gaps in the host stream simply become pipeline bubbles (vld=0).
 *
 * Timeline for an element accepted in cycle e:
 *     cycle e+1 : row 0 (PE00) multiplies x0     (f0_vld)
 *     cycle e+2 : row 1 (PE10) multiplies x1     (f1_vld)
 *     cycle e+3 : column-0 sum ready             (col0_vld) -> bank write
 *     cycle e+4 : column-1 sum ready             (col1_vld) -> bank write
 * The row-0 feed register separates packet decoding from the multiplier
 * (otherwise decode + multiply form the critical path at the slow corner).
 * Results leave each column in element order, so two small counters
 * (row, first-tile) per column tell the bank where to write.
 * With an unbroken stream a job of N elements is busy for N+4 cycles.
 */

`default_nettype none

module tpu_exec #(
    parameter TAGW = 1,
    parameter CNTW = 8,      // performance-counter width (0 = no counters)
    parameter CW   = (CNTW > 0) ? CNTW : 1
) (
    input  wire              clk,
    input  wire              rst_n,
    // job control (from the host interface)
    input  wire              start,      // EXEC header accepted (only when !busy)
    input  wire [TAGW-1:0]   t0,         // first weight tile
    input  wire [1:0]        mm1,        // rows per tile - 1
    input  wire              acc,        // accumulate into existing bank contents
    input  wire              feed,       // an activation byte is offered this cycle
    input  wire [7:0]        feed_byte,  // {x1, x0}
    input  wire              stream_end, // no more activation bytes will come
    input  wire              abort,
    input  wire              clr_flags,
    input  wire              clr_cnt,
    // row feeds to the array
    output reg  [3:0]        f0_act,
    output reg  [TAGW-1:0]   f0_tag,
    output reg               f0_vld,
    output reg  [3:0]        f1_act,
    output reg  [TAGW-1:0]   f1_tag,
    output reg               f1_vld,
    // from the array
    input  wire              col0_vld,
    input  wire              col1_vld,
    input  wire [2:0]        st_active,
    input  wire              st_mismatch,
    // bank write control
    output wire              b0_we,
    output wire [1:0]        b0_row,
    output wire              b0_add,
    output wire              b1_we,
    output wire [1:0]        b1_row,
    output wire              b1_add,
    // status
    output reg               busy,
    output reg               done,       // sticky: last job finished
    output reg               mix,        // sticky: last job mixed precisions inside a row
    // performance counters (cumulative until cleared, wrap around)
    output wire [CW-1:0]     cyc_cnt,    // busy cycles
    output wire [CW-1:0]     act_cnt     // PE-cycles with useful (non-zero) work
);

    reg [TAGW-1:0] tag_q;                 // tile tag of the next element
    reg [1:0]      mm1_q;
    reg            acc_q;
    reg            ended;                 // no more elements will arrive
    reg            killed;                // job aborted: drain without writing
    reg [1:0]      m_cnt;                 // row of the next element
    // output-side counters, one set per column: row and "first tile" flag
    reg [1:0]      r0_m, r1_m;
    reg            r0_first, r1_first;

    wire take    = busy && !ended && feed && !abort;
    reg  [3:0]     f0_hi;                 // row-1 nibble waiting one cycle

    wire drained = busy && !start && (ended || stream_end) && !take &&
                   !f0_vld && !f1_vld && !col0_vld;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            tag_q <= {TAGW{1'b0}}; mm1_q <= 2'd0; acc_q <= 1'b0; ended <= 1'b0; killed <= 1'b0;
            m_cnt <= 2'd0; f0_vld <= 1'b0; f1_vld <= 1'b0;
            r0_m <= 2'd0; r1_m <= 2'd0; r0_first <= 1'b1; r1_first <= 1'b1;
            busy <= 1'b0; done <= 1'b0; mix <= 1'b0;
        end else begin
            if (start) begin
                tag_q    <= t0;
                mm1_q    <= mm1;
                acc_q    <= acc;
                ended    <= stream_end;     // header-only packet: nothing to stream
                killed   <= 1'b0;
                m_cnt    <= 2'd0;
                r0_m     <= 2'd0;  r1_m     <= 2'd0;
                r0_first <= 1'b1;  r1_first <= 1'b1;
                busy     <= 1'b1;
                done     <= 1'b0;
                mix      <= 1'b0;
            end else begin
                // an aborted job stops feeding and drains with bank writes
                // blocked, so no in-flight result can leak into a later job
                if (busy && abort) begin
                    ended  <= 1'b1;
                    killed <= 1'b1;
                end
                if (drained) begin
                    busy <= 1'b0;
                    done <= !killed && !abort;
                end
                if (busy && stream_end) ended <= 1'b1;
                if (clr_flags) begin
                    done <= 1'b0;
                    mix  <= 1'b0;
                end else if (busy && st_mismatch) begin
                    mix  <= 1'b1;
                end
                // input side: advance row / tile tag per accepted element
                if (take) begin
                    if (m_cnt == mm1_q) begin
                        m_cnt <= 2'd0;
                        tag_q <= tag_q + 1'b1;
                    end else begin
                        m_cnt <= m_cnt + 2'd1;
                    end
                end
                // output side: advance per column write
                if (col0_vld) begin
                    if (r0_m == mm1_q) begin r0_m <= 2'd0; r0_first <= 1'b0; end
                    else r0_m <= r0_m + 2'd1;
                end
                if (col1_vld) begin
                    if (r1_m == mm1_q) begin r1_m <= 2'd0; r1_first <= 1'b0; end
                    else r1_m <= r1_m + 2'd1;
                end
            end

            // row feeds: row 1 is fed one cycle after row 0 (systolic skew)
            f0_vld <= take;
            f1_vld <= f0_vld;
        end
    end

    // feed data registers (qualified by the valid bits, no reset needed)
    always @(posedge clk) begin
        f0_act <= feed_byte[3:0];
        f0_hi  <= feed_byte[7:4];
        f0_tag <= tag_q;
        f1_act <= f0_hi;
        f1_tag <= f0_tag;
    end

    // bank writes
    assign b0_we  = col0_vld && busy && !killed;
    assign b0_row = r0_m;
    assign b0_add = acc_q || !r0_first;
    assign b1_we  = col1_vld && busy && !killed;
    assign b1_row = r1_m;
    assign b1_add = acc_q || !r1_first;

    // performance counters (CNTW=0 removes them; metrics then come from simulation)
    generate
        if (CNTW > 0) begin : g_cnt
            reg [CNTW-1:0] cyc_q, act_q;
            always @(posedge clk or negedge rst_n) begin
                if (!rst_n) begin
                    cyc_q <= {CNTW{1'b0}};
                    act_q <= {CNTW{1'b0}};
                end else if (clr_cnt) begin
                    cyc_q <= {CNTW{1'b0}};
                    act_q <= {CNTW{1'b0}};
                end else if (busy) begin
                    cyc_q <= cyc_q + 1'b1;
                    act_q <= act_q + {{(CNTW-3){1'b0}}, st_active};
                end
            end
            assign cyc_cnt = cyc_q;
            assign act_cnt = act_q;
        end else begin : g_nocnt
            assign cyc_cnt = 1'b0;
            assign act_cnt = 1'b0;
            wire _unused_cnt = &{1'b0, clr_cnt, st_active};
        end
    endgenerate

endmodule
