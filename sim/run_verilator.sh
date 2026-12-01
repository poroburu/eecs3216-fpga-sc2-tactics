#!/usr/bin/env bash
# Run the system testbench with Verilator 5 (--binary --timing).
# usage: sim/run_verilator.sh [directed|sc2_trace|random|lanchester|lanchester_keys|lanchester_unit ...]
#        (default: all five vector sets, then the tb_lanchester unit test)
# Needs verilator >= 5.0 on PATH (e.g. micromamba create -c conda-forge verilator gxx_linux-64 make).
set -euo pipefail
root=$(realpath "$(dirname "$0")/..")
cd "$root"
RTL="rtl/sc2fpga_pkg.sv rtl/uart_rx.sv rtl/uart_tx.sv rtl/frame_rx.sv rtl/target_select.sv rtl/lanchester_ctrl.sv rtl/key_ctrl.sv rtl/frame_tx.sv rtl/hex7seg.sv rtl/vga_timing.sv rtl/font_rom.sv rtl/vga_text.sv rtl/vga_render.sv rtl/sc2fpga_top.sv"
mkdir -p sim/build
verilator --binary --timing -j 8 -Wall -Wno-fatal -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM \
  --top-module tb_sc2fpga -Mdir sim/build/obj $RTL sim/tb_sc2fpga.sv -o tb > sim/build/verilator.log 2>&1 \
  || { tail -40 sim/build/verilator.log; exit 1; }
grep -E "%Warning" sim/build/verilator.log | sed 's/^/  /' | head -20 || true
for s in ${*:-directed sc2_trace random lanchester lanchester_keys lanchester_unit}; do
  if [ "$s" = lanchester_unit ]; then
    verilator --binary --timing -Wall -Wno-fatal -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM \
      --top-module tb_lanchester -Mdir sim/build/obj_lanchester rtl/sc2fpga_pkg.sv rtl/lanchester_ctrl.sv \
      sim/tb_lanchester.sv -o tb > sim/build/verilator_lanchester.log 2>&1 \
      || { tail -40 sim/build/verilator_lanchester.log; exit 1; }
    log="sim/build/result_lanchester_unit.log"
    sim/build/obj_lanchester/tb > "$log" 2>&1 || { cat "$log"; exit 1; }
    grep -E "PASS|FAIL" "$log"
    grep -q "ALL LANCHESTER TESTS PASSED" "$log"
    continue
  fi
  log="sim/build/result_$s.log"
  if ! ( cd sim/vectors && ../build/obj/tb +VEC="$s.mem" ) > "$log" 2>&1; then
    cat "$log"
    exit 1
  fi
  grep -E "RESULT|FAIL|expected:|got:|VGA" "$log" | head -40
  grep -Eq 'RESULT .*: [1-9][0-9]* cases, [1-9][0-9]* pass, 0 fail' "$log"
done
