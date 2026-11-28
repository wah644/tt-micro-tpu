# SPDX-FileCopyrightText: © 2026 Wahaj Ahmed
# SPDX-License-Identifier: Apache-2.0
"""Short scenario for the annotated waveform figure (RTL, VCD dump):
the docs/info.md worked example. Run:  make -B COCOTB_TEST_MODULES=wave FST="""
import cocotb

from tpu_host import TPUHost
from tpu_model import OP_RD


@cocotb.test()
async def wave_example(dut):
    h = TPUHost(dut)
    await h.start()
    await h.clear()
    await h.wait_ready()
    await h.load_w(0, [1, 2, 3, 4], mask=0x0)          # tile 0: all INT4
    await h.load_w(1, [1, 0xF, 0xE, 6], mask=0x3)      # tile 1: row 0 PEs INT2
    await h.idle(2)
    dut._log.info("EXEC starts")
    await h.execute(0, 2, [0x12, 0x21])                # T=2: precision switches mid-stream
    raw = await h.read_session(OP_RD, 4)
    dut._log.info(f"READ bytes {[hex(b) for b in raw]}")
    assert raw == [0x02, 0x00, 0x13, 0x00]
