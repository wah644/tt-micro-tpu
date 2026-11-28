module tb_nand2;
  reg a, b; wire y;
  nand2 dut(.a(a), .b(b), .y(y));
  initial begin
    a=0; b=0; #1; if(y !== 1) $fatal(1, "00 failed");
    a=0; b=1; #1; if(y !== 1) $fatal(1, "01 failed");
    a=1; b=0; #1; if(y !== 1) $fatal(1, "10 failed");
    a=1; b=1; #1; if(y !== 0) $fatal(1, "11 failed");
    $display("PASS: nand2"); $finish;
  end
endmodule
