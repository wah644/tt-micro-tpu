// Lab 04 arithmetic micro-study: four ways to build one PE multiplier.
// All take a 4-bit activation a, 4-bit weight w and a precision bit p (1=INT2).
`default_nettype none
module v_bricks (input wire [3:0] a, w, input wire p, output wire signed [7:0] y);
  // Bit-Fusion: four 2x2 bricks, fused for INT4, split for packed INT2
  wire signed [2:0] ah = {a[3], a[3:2]}, wh = {w[3], w[3:2]};
  wire signed [2:0] al = {p & a[1], a[1:0]}, wl = {p & w[1], w[1:0]};
  wire signed [2:0] alu = {1'b0, a[1:0]}, wlu = {1'b0, w[1:0]};
  wire signed [5:0] hh = ah*wh, hl = ah*wlu, lh = alu*wh, ll = al*wl;
  wire signed [7:0] hl_m = p ? 8'sd0 : hl, lh_m = p ? 8'sd0 : lh;
  assign y = (p ? hh : (hh <<< 4)) + ((hl_m + lh_m) <<< 2) + ll;
endmodule
module v_direct (input wire [3:0] a, w, input wire p, output wire signed [7:0] y);
  // separate INT4 multiplier + two INT2 multipliers, result muxed
  wire signed [7:0] m4 = $signed(a) * $signed(w);
  wire signed [3:0] m2h = $signed(a[3:2]) * $signed(w[3:2]);
  wire signed [3:0] m2l = $signed(a[1:0]) * $signed(w[1:0]);
  assign y = p ? (m2h + m2l) : m4;
endmodule
module v_mask (input wire [3:0] a, w, input wire p, output wire signed [7:0] y);
  // one INT4 multiplier; INT2 by sign-extending the low digit (not packed)
  wire [3:0] ax = p ? {{2{a[1]}}, a[1:0]} : a;
  wire [3:0] wx = p ? {{2{w[1]}}, w[1:0]} : w;
  assign y = $signed(ax) * $signed(wx);
endmodule
module v_int4 (input wire [3:0] a, w, input wire p, output wire signed [7:0] y);
  // controlled baseline: INT4 only
  assign y = $signed(a) * $signed(w);
  wire _u = p;
endmodule
