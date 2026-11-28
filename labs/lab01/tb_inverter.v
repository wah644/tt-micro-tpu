module tb_inverter;
  reg a; wire y;
  inverter dut(.a(a), .y(y));
  initial begin
    a=0; #1; if(y !== 1) $fatal(1, "a=0 failed");
    a=1; #1; if(y !== 0) $fatal(1, "a=1 failed");
    $display("PASS: inverter"); $finish;
  end
endmodule
