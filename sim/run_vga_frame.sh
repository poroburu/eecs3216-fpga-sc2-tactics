#!/usr/bin/env bash
# Render one VGA frame with tb_vga_frame in Questa FSE (Windows install, from WSL) and save a PNG.
# usage: sim/run_vga_frame.sh <vectors .mem> <out.png>
#   e.g. sim/run_vga_frame.sh sim/vectors/frame_v2.mem docs/img/vga_sim_v2.png
set -euo pipefail
root=$(realpath "$(dirname "$0")/..")
vec=$(realpath "$1"); out=$(realpath -m "$2")
QUESTA=${QUESTA:-/mnt/c/altera_lite/25.1std/questa_fse/win64}
W=${SIMWORK:-/mnt/c/Users/$(cmd.exe /c 'echo %USERNAME%' 2>/dev/null | tr -d '\r')/AppData/Local/Temp/sc2fpga/vga}
mkdir -p "$W"; rsync -a "$root/rtl/" "$W/rtl/"; cp "$root/sim/tb_vga_frame.sv" "$vec" "$W/"
cd "$W"
RTL="rtl/sc2fpga_pkg.sv rtl/uart_rx.sv rtl/uart_tx.sv rtl/frame_rx.sv rtl/target_select.sv rtl/lanchester_ctrl.sv rtl/key_ctrl.sv rtl/frame_tx.sv rtl/hex7seg.sv rtl/vga_timing.sv rtl/font_rom.sv rtl/vga_text.sv rtl/vga_render.sv rtl/sc2fpga_top.sv"
"$QUESTA/vlib.exe" work > /dev/null 2>&1 || true
"$QUESTA/vlog.exe" -sv -quiet $RTL tb_vga_frame.sv > vlog.log 2>&1 || { cat vlog.log; exit 1; }
"$QUESTA/vsim.exe" -c -quiet tb_vga_frame +VEC="$(basename "$vec")" +OUT=frame.ppm \
  -do "onerror {quit -code 1}; run -all; quit -f" > vsim.log 2>&1 || { cat vsim.log; exit 1; }
grep -E "wrote|Error|Fatal" vsim.log | grep -v "Errors: 0" || true
python3 "$root/sim/ppm2png.py" frame.ppm "$out"
echo "saved $out"
