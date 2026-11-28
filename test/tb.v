`default_nettype none
`timescale 1ns / 1ps

/* Testbench wrapper for the Micro-TPU: instantiates the design and makes
   convenient wires that are driven / checked by the cocotb tests in
   test.py. For RTL parameter studies, pass e.g. -DP_WDEPTH=4 -DP_ACCW=16
   (see Makefile); the gate-level test always uses the hardened defaults.
*/
module tb ();

  // Dump the signals to a FST file. You can view it with gtkwave or surfer.
  initial begin
    $dumpfile("tb.fst");
    $dumpvars(0, tb);
    #1;
  end

  // Wire up the inputs and outputs:
  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  reg [7:0] uio_in;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;
`ifdef GL_TEST
  wire VPWR = 1'b1;
  wire VGND = 1'b0;
`endif

  tt_um_wah644_micro_tpu user_project (

      // Include power ports for the Gate Level test:
`ifdef GL_TEST
      .VPWR(VPWR),
      .VGND(VGND),
`endif

      .ui_in  (ui_in),    // Dedicated inputs
      .uo_out (uo_out),   // Dedicated outputs
      .uio_in (uio_in),   // IOs: Input path
      .uio_out(uio_out),  // IOs: Output path
      .uio_oe (uio_oe),   // IOs: Enable path (active high: 0=input, 1=output)
      .ena    (ena),      // enable - goes high when design is selected
      .clk    (clk),      // clock
      .rst_n  (rst_n)     // not reset
  );

`ifndef GL_TEST
  // optional RTL parameter overrides for sweeps / the INT4 baseline
`ifdef P_MIXED
  defparam user_project.MIXED = `P_MIXED;
`endif
`ifdef P_PACKED
  defparam user_project.PACKED = `P_PACKED;
`endif
`ifdef P_ZSKIP
  defparam user_project.ZSKIP = `P_ZSKIP;
`endif
`ifdef P_WDEPTH
  defparam user_project.WDEPTH = `P_WDEPTH;
`endif
`ifdef P_MROWS
  defparam user_project.MROWS = `P_MROWS;
`endif
`ifdef P_ACCW
  defparam user_project.ACCW = `P_ACCW;
`endif
`ifdef P_CNTW
  defparam user_project.CNTW = `P_CNTW;
`endif
`ifdef P_INREG
  defparam user_project.INREG = `P_INREG;
`endif
`endif

endmodule
