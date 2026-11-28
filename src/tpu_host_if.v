/*
 * Copyright (c) 2026 Wahaj Ahmed
 * SPDX-License-Identifier: Apache-2.0
 *
 * tpu_host_if -- byte-serial host protocol (CCEN 621 transaction contract).
 *
 *   ui_in[7:5] opcode   0 NOP     1 CONFIG  2 LOAD_W  3 (reserved)
 *                       4 EXEC    5 READ    6 CLEAR   7 DIAG
 *   ui_in[4:3] precision field (used by LOAD_W): 00 per-PE mask in the
 *              header, 01 all INT2, 10 all INT4, 11 INT8 (unsupported)
 *   ui_in[2]   start  (first byte of a packet)
 *   ui_in[1]   last   (final byte of a packet)
 *   ui_in[0]   valid  (a byte is offered this cycle)
 *   uio        data byte from the host (uio_oe=0) or to the host (uio_oe=1)
 *   uo_out     {drive, mix, ovf, rd_valid, err, done, busy, ready}
 *
 * Packets (byte 0 carries start=1, the final byte carries last=1):
 *   CONFIG : 1 byte   {4'b0, sat_en, zskip_en, M-1[1:0]}
 *   LOAD_W : 3 bytes  {tile[3:0], int2_mask[3:0]}, {w01,w00}, {w11,w10}
 *   EXEC   : 1+N bytes header {t0[3:0], T-1[1:0], 1'b0, acc}, then
 *            N = M*T activation bytes {x1,x0}, tile-major
 *   CLEAR  : 1 byte   {3'b0, abort, inval_tiles, clr_counters, clr_flags, clr_bank}
 *   READ   : start a read session of the result bank (bytes LSB first)
 *   DIAG   : start a read session of the diagnostic registers
 *
 * Bus turnaround: READ/DIAG start -> one TA cycle with uio_oe=0 -> DRIVE
 * (uio_oe=8'hFF). Each READ/DIAG cycle with valid=1 pops one byte (the next
 * byte is on the pins one cycle later); last=1 on a pop, or any other
 * opcode, releases the bus. A write byte is refused (ERR_BUS) if the ASIC
 * was driving uio in the cycle the host drove it (with input registers,
 * that is the previous cycle), so the rule for the host is simply: only
 * drive uio while you see uio_oe == 0.
 *
 * Error register (sticky, cleared by CLEAR bit 1):
 *   0 BUSY  command not allowed while a job runs
 *   1 PREC  unsupported precision request
 *   2 TILE  tile index out of range / tile not loaded
 *   3 ACT   bad row count, or EXEC stream shorter than M*T bytes
 *   4 LEN   packet longer than its defined length
 *   5 PROTO malformed packet (no start, interrupted, reserved opcode, short LOAD_W)
 *   6 RD    read past the end of the data
 *   7 BUS   host wrote while the ASIC was driving the bus
 */

`default_nettype none

module tpu_host_if #(
    parameter MIXED  = 1,
    parameter PACKED = 0,
    parameter ZSKIP  = 1,
    parameter WDEPTH = 2,
    parameter TAGW   = 1,
    parameter MROWS  = 2,
    parameter ACCW   = 12,
    parameter CNTW   = 8,
    parameter INREG  = 1,    // 1: ui/uio arrive through input registers (1 cycle late)
    parameter CW     = (CNTW > 0) ? CNTW : 1
) (
    input  wire              clk,
    input  wire              rst_n,
    input  wire [7:0]        ui,         // registered ui_in
    input  wire [7:0]        uio,        // registered uio_in
    // status from the execution side
    input  wire              busy,
    input  wire              done,
    input  wire              mix,
    input  wire              ovf,
    input  wire [CW-1:0]     cyc_cnt,
    input  wire [CW-1:0]     act_cnt,
    // result-bank read port
    output wire [2:0]        rd_word,
    input  wire [ACCW-1:0]   rd_data,
    // weight write port
    output wire [3:0]        w_we,       // per-PE weight write strobes
    output wire              p_we,       // precision tags written (LOAD_W header)
    output wire [TAGW-1:0]   w_addr,
    output wire [7:0]        w_byte,
    output wire [3:0]        w_mask,     // per-PE INT2 flags (valid with p_we)
    // job control
    output wire              exec_start,
    output wire [TAGW-1:0]   exec_t0,
    output wire              exec_acc,
    output wire              feed,
    output wire              stream_end,
    // configuration
    output wire [1:0]        cfg_mm1,
    output reg               cfg_zskip,
    output reg               cfg_sat,
    // clears
    output wire              clr_bank,
    output wire              clr_flags,
    output wire              clr_cnt,
    output wire              abort,
    // pin values
    output wire [7:0]        uo_status,
    output wire [7:0]        uio_data,
    output wire [7:0]        uio_dir
);

    localparam [2:0] OP_NOP = 3'd0, OP_CFG = 3'd1, OP_LDW = 3'd2, OP_RSV = 3'd3,
                     OP_EXE = 3'd4, OP_RD  = 3'd5, OP_CLR = 3'd6, OP_DIAG = 3'd7;
    localparam NB       = (ACCW + 7) / 8;     // bytes per result word
    localparam [2:0] DIAG_LEN = (CNTW > 0) ? 3'd7 : 3'd5;
    // longest legal EXEC stream: M*T elements, T <= min(4, WDEPTH)
    localparam TMAX = (WDEPTH < 4) ? WDEPTH : 4;
    localparam NMAX = MROWS * TMAX;
    localparam IW   = (NMAX + 1 < 8) ? 3 : (NMAX + 1 < 16) ? 4 : 5;   // packet index width
    localparam [4:0] WD5 = WDEPTH;            // sized copies for comparisons
    localparam [2:0] MR3 = MROWS;

    // ---------------- field decode ----------------
    wire [2:0] op      = ui[7:5];
    wire [1:0] pf      = ui[4:3];
    wire       f_start = ui[2];
    wire       f_last  = ui[1];
    wire       f_valid = ui[0];
    wire [7:0] b       = uio;

    wire is_rd = (op == OP_RD) || (op == OP_DIAG);
    wire is_wr = (op != OP_NOP) && !is_rd;

    // ---------------- state ----------------
    reg               ta_q, drv_q;   // bus: turnaround / ASIC driving
    reg               rd_diag;       // 1: DIAG session, 0: READ session
    reg               drv_d1;        // drv_q one cycle ago
    reg  [4:0]        rd_ptr;        // byte index of the current read session

    reg               pkt_open;
    reg  [2:0]        pkt_op;
    reg  [IW-1:0]     pkt_idx;
    reg               pkt_bad;
    reg  [IW-1:0]     exe_n;         // activation bytes expected by the open EXEC
    reg  [TAGW-1:0]   w_tile_q;
    reg  [WDEPTH-1:0] tile_valid;
    reg  [7:0]        err_reg;
    reg  [1:0]        cfg_mm1_q;
    // M-1 can never exceed MROWS-1 (CONFIG rejects it): tie unused bits off so
    // a 1-row build has no row logic at all
    assign cfg_mm1 = {cfg_mm1_q[1] & (MROWS > 2), cfg_mm1_q[0] & (MROWS > 1)};

    wire bus_idle  = !ta_q && !drv_q;
    // was the ASIC driving uio while the host drove the byte we now see?
    wire bus_quiet = bus_idle && ((INREG != 0) ? !drv_d1 : 1'b1);
    wire [2:0] rd_op = rd_diag ? OP_DIAG : OP_RD;

    // ---------------- write-byte acceptance ----------------
    wire in_exe   = pkt_open && (pkt_op == OP_EXE);
    wire wr_v     = f_valid && is_wr;
    wire exe_cont = (op == OP_EXE) && !f_start && in_exe;   // streaming bytes of a running job
    wire wr_busy  = busy && (op != OP_CLR) && !exe_cont;
    wire wr_ok    = wr_v && bus_quiet && !wr_busy;
    wire new_pkt  = wr_ok && f_start;
    wire cont_pkt = wr_ok && !f_start && pkt_open && (op == pkt_op);
    wire orphan   = wr_ok && !f_start && !(pkt_open && (op == pkt_op));
    wire byte_ok  = new_pkt || cont_pkt;
    wire [IW-1:0] idx = new_pkt ? {IW{1'b0}} : pkt_idx;
    wire          idx0 = (idx == {IW{1'b0}});

    // ---------------- read-session start ----------------
    wire rd_req  = f_valid && f_start && is_rd && bus_idle;
    wire rd_busy = rd_req && (op == OP_RD) && busy;      // DIAG is allowed while busy
    wire rd_go   = rd_req && !rd_busy;

    // ---------------- per-opcode byte handling ----------------
    // reserved opcode
    wire rsv_b     = byte_ok && (op == OP_RSV);
    // CONFIG
    wire cfg_b     = byte_ok && (op == OP_CFG) && idx0;
    wire cfg_bad   = ({1'b0, b[1:0]} >= MR3);
    // LOAD_W
    wire ldw_b     = byte_ok && (op == OP_LDW);
    reg  [3:0] mask_eff;
    always @(*) begin
        case (pf)
            2'b00:   mask_eff = b[3:0];
            2'b01:   mask_eff = 4'hF;
            default: mask_eff = 4'h0;
        endcase
    end
    wire ldw_bprec  = (pf == 2'b11) || ((MIXED == 0) && (mask_eff != 4'h0));
    wire ldw_btile  = ({1'b0, b[7:4]} >= WD5);
    wire ldw_hdr    = ldw_b && idx0;
    wire ldw_hdr_ok = ldw_hdr && !ldw_bprec && !ldw_btile;
    wire ldw_d1     = ldw_b && (idx == 1) && !pkt_bad;
    wire ldw_d2     = ldw_b && (idx == 2) && !pkt_bad;
    wire ldw_short  = ldw_b && f_last && (idx < 2) && (new_pkt ? ldw_hdr_ok : !pkt_bad);
    // EXEC
    wire exe_b      = byte_ok && (op == OP_EXE);
    wire exe_hdr    = exe_b && idx0;
    wire [3:0] need = (b[3:2] == 2'd0) ? 4'b0001 :
                      (b[3:2] == 2'd1) ? 4'b0011 :
                      (b[3:2] == 2'd2) ? 4'b0111 : 4'b1111;
    wire [WDEPTH+3:0] tv_sh = {4'b0000, tile_valid} >> b[7:4];
    wire tiles_ok   = (({1'b0, b[7:4]} + {3'b000, b[3:2]}) < WD5) &&
                      ((tv_sh[3:0] & need) == need);
    wire [4:0] n_hdr5 = ({3'b000, cfg_mm1} + 5'd1) * ({3'b000, b[3:2]} + 5'd1);
    wire [IW-1:0] n_hdr = n_hdr5[IW-1:0];      // only used when tiles_ok (T <= TMAX)
    wire exe_go     = exe_hdr && tiles_ok;
    wire exe_data   = exe_b && !idx0 && !pkt_bad;
    wire exe_inlen  = (idx <= exe_n);
    wire exe_short  = f_last && (exe_go || (exe_data && exe_inlen && (idx < exe_n)));
    // CLEAR
    wire clr_b      = byte_ok && (op == OP_CLR) && idx0;
    // any byte beyond the packet length
    wire too_long   = byte_ok && (((op == OP_CFG || op == OP_CLR) && !idx0) ||
                                  ((op == OP_LDW) && idx > 2) ||
                                  (exe_data && !exe_inlen));

    assign w_we       = ldw_d1 ? 4'b0011 : (ldw_d2 ? 4'b1100 : 4'b0000);
    assign p_we       = ldw_hdr_ok;
    assign w_addr     = ldw_hdr ? b[TAGW+3:4] : w_tile_q;
    assign w_byte     = b;
    assign w_mask     = mask_eff;
    assign exec_start = exe_go;
    assign exec_t0    = b[TAGW+3:4];
    assign exec_acc   = b[0];
    assign feed       = exe_data && exe_inlen;
    // the stream ends on its M*T-th byte, on a last flag, or when another
    // packet interrupts it
    assign stream_end = (feed && (idx == exe_n)) ||
                        ((exe_go || exe_data) && f_last) ||
                        (busy && in_exe && (new_pkt || rd_go));
    assign clr_bank   = clr_b && b[0];
    assign clr_flags  = clr_b && b[1];
    assign clr_cnt    = clr_b && b[2];
    assign abort      = clr_b && b[4];

    // ---------------- read data path ----------------
    wire [NB*8-1:0] rd_ext;
    generate
        if (NB * 8 > ACCW) begin : g_ext
            assign rd_ext = {{(NB*8-ACCW){rd_data[ACCW-1]}}, rd_data};
        end else begin : g_noext
            assign rd_ext = rd_data;
        end
    endgenerate
    // READ streams 2*M words of NB bytes each (M from the current CONFIG)
    wire [4:0] rd_wordx  = rd_ptr / NB;
    wire [4:0] rd_bytex  = rd_ptr % NB;
    wire [7:0] bank_byte = rd_ext[rd_bytex[1:0]*8 +: 8];
    wire [5:0] n_bytes   = ({4'b0000, cfg_mm1} + 6'd1) * (2 * NB);
    wire       bank_end  = ({1'b0, rd_ptr} >= n_bytes);
    wire       diag_end  = (rd_ptr >= {2'b00, DIAG_LEN});
    wire       rd_end    = rd_diag ? diag_end : bank_end;
    assign rd_word = rd_wordx[2:0];

    // build parameters, so a host (or the testbench) can identify the chip
    wire [2:0] wd_log    = (WDEPTH <= 1) ? 3'd0 : (WDEPTH <= 2) ? 3'd1 : (WDEPTH <= 4) ? 3'd2 :
                           (WDEPTH <= 8) ? 3'd3 : 3'd4;
    wire [1:0] mr_log    = (MROWS <= 1) ? 2'd0 : (MROWS <= 2) ? 2'd1 : 2'd2;
    wire [1:0] accw_code = (ACCW <= 12) ? 2'd0 : (ACCW <= 16) ? 2'd1 : 2'd2;
    wire [7:0] params1   = {(MIXED != 0), (PACKED != 0), (ZSKIP != 0), (INREG != 0), (CNTW > 0), 3'b000};
    wire [7:0] params2   = {1'b0, wd_log, mr_log, accw_code};
    wire [15:0] tv16     = {{(16-WDEPTH){1'b0}}, tile_valid};
    wire [15:0] cyc16    = {{(16-CW){1'b0}}, cyc_cnt};
    wire [15:0] act16    = {{(16-CW){1'b0}}, act_cnt};

    reg [7:0] diag_byte;
    always @(*) begin
        case (rd_ptr[2:0])
            3'd0:    diag_byte = 8'h54;          // 'T' -- design signature
            3'd1:    diag_byte = params1;
            3'd2:    diag_byte = params2;
            3'd3:    diag_byte = err_reg;
            3'd4:    diag_byte = {tv16[3:0], cfg_sat, cfg_zskip, cfg_mm1};
            3'd5:    diag_byte = (CNTW > 0) ? cyc16[7:0] : 8'h00;
            default: diag_byte = (CNTW > 0) ? act16[7:0] : 8'h00;
        endcase
    end

    wire [7:0] rd_byte = rd_end ? 8'h00 : (rd_diag ? diag_byte : bank_byte);

    // pop handling during a read session
    wire in_session = !bus_idle && (op == rd_op);
    wire pop        = drv_q && in_session && f_valid && !f_start;
    wire restart    = in_session && f_valid && f_start;

    // ---------------- sequential logic ----------------
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            ta_q <= 1'b0; drv_q <= 1'b0; rd_diag <= 1'b0; drv_d1 <= 1'b0;
            rd_ptr <= 5'd0;
            pkt_open <= 1'b0; pkt_op <= OP_NOP; pkt_idx <= {IW{1'b0}}; pkt_bad <= 1'b0; exe_n <= {IW{1'b0}};
            w_tile_q <= {TAGW{1'b0}};
            tile_valid <= {WDEPTH{1'b0}};
            err_reg <= 8'h00;
            cfg_mm1_q <= (MROWS >= 2) ? 2'd1 : 2'd0;
            cfg_zskip <= 1'b1;
            cfg_sat <= 1'b1;
        end else begin
            drv_d1 <= drv_q;

            // ---- bus / read-session FSM:  IDLE -> TA -> DRIVE -> IDLE ----
            if (bus_idle) begin
                if (rd_go) begin
                    ta_q <= 1'b1;
                    rd_diag <= (op == OP_DIAG);
                    rd_ptr <= 5'd0;
                end
            end else if (ta_q) begin
                ta_q  <= 1'b0;
                drv_q <= in_session;
            end else begin                       // driving
                if (!in_session) begin
                    drv_q <= 1'b0;
                end else if (restart) begin
                    rd_ptr <= 5'd0;
                end else if (pop) begin
                    if (!rd_end) rd_ptr <= rd_ptr + 5'd1;
                    if (f_last) drv_q <= 1'b0;
                end
            end

            // ---- packet tracking ----
            if (byte_ok) begin
                pkt_open <= !f_last;
                pkt_idx  <= (&idx) ? idx : idx + 1'b1;     // saturate
                if (new_pkt) begin
                    pkt_op  <= op;
                    pkt_bad <= 1'b0;
                end
            end
            if (rd_go && pkt_open) pkt_open <= 1'b0;    // a read aborts an open write packet

            // ---- CONFIG ----
            if (cfg_b && !cfg_bad) begin
                cfg_mm1_q <= b[1:0];
                cfg_zskip <= b[2];
                cfg_sat   <= b[3];
            end

            // ---- LOAD_W ----
            if (ldw_hdr) begin
                if (ldw_hdr_ok) begin
                    w_tile_q <= b[TAGW+3:4];
                    tile_valid[b[TAGW+3:4]] <= 1'b0;    // invalid until fully written
                end else begin
                    pkt_bad <= 1'b1;
                end
            end
            if (ldw_d2) tile_valid[w_tile_q] <= 1'b1;

            // ---- EXEC ----
            if (exe_hdr) begin
                if (exe_go) begin
                    exe_n   <= n_hdr;
                end else begin
                    pkt_bad <= 1'b1;
                end
            end

            // ---- CLEAR ----
            if (clr_b && b[3]) tile_valid <= {WDEPTH{1'b0}};

            // ---- errors (sticky; CLEAR flags bit wipes them first) ----
            err_reg <= (clr_flags ? 8'h00 : err_reg) | {
                /* 7 BUS   */ wr_v && !bus_quiet,
                /* 6 RD    */ pop && rd_end,
                /* 5 PROTO */ orphan || rsv_b || (new_pkt && pkt_open) || (rd_go && pkt_open) || ldw_short,
                /* 4 LEN   */ too_long,
                /* 3 ACT   */ (cfg_b && cfg_bad) || exe_short,
                /* 2 TILE  */ (ldw_hdr && !ldw_bprec && ldw_btile) || (exe_hdr && !tiles_ok),
                /* 1 PREC  */ ldw_hdr && ldw_bprec,
                /* 0 BUSY  */ (wr_v && bus_quiet && wr_busy) || rd_busy };
        end
    end

    // ---------------- pins ----------------
    wire ready    = !busy && bus_idle;
    wire rd_valid = drv_q && !rd_end;
    assign uo_status = {drv_q, mix, ovf, rd_valid, (err_reg != 8'h00), done, busy, ready};
    assign uio_data  = drv_q ? rd_byte : 8'h00;
    assign uio_dir   = {8{drv_q}};

    wire _unused = &{1'b0, cyc16[15:8], act16[15:8], rd_wordx[4:3], rd_bytex[4:2],
                     tv16[15:4], n_hdr5, tv_sh};

endmodule
