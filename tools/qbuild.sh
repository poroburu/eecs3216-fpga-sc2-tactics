#!/usr/bin/env bash
# Compile a Quartus project from WSL using the Windows Quartus install.
# Quartus cannot reliably use \\wsl$ paths, so the project is copied to a Windows temp dir,
# the shared DE10-Lite pin file is appended to the .qsf, and outputs are copied back to build/.
# There is no Quartus API involved: this runs the command-line flow `quartus_sh --flow compile`
# (Analysis & Synthesis, Fitter, Assembler, Timing Analyzer) and copies its text reports back.
# It then writes build/<name>.table1.txt: the report's Table 1 numbers with the commit and the
# bitstream hash, taken from <name>.fit.summary and <name>.sta.summary.
# usage: tools/qbuild.sh <project-dir> <project-name>    (env: QUARTUS_BIN, QWORK)
set -euo pipefail
src=$(realpath "$1"); name=$2; root=$(realpath "$(dirname "$0")/..")
QUARTUS_BIN=${QUARTUS_BIN:-/mnt/c/altera_lite/25.1std/quartus/bin64}
QWORK=${QWORK:-/mnt/c/Users/$(cmd.exe /c 'echo %USERNAME%' 2>/dev/null | tr -d '\r')/AppData/Local/Temp/sc2fpga}/$name
mkdir -p "$QWORK" "$src/build"
rsync -a --delete --exclude build --exclude db --exclude incremental_db --exclude output_files "$src/" "$QWORK/"
[ -d "$root/rtl" ] && rsync -a "$root/rtl/" "$QWORK/rtl/"
{ echo; cat "$root/quartus/common/de10_lite_pins.tcl"; } >> "$QWORK/$name.qsf"   # echo: the .qsf may lack a final newline
cd "$QWORK"
"$QUARTUS_BIN/quartus_sh.exe" --flow compile "$name" > build.log 2>&1 || { grep -E "^Error|Error \(" build.log | head -30; exit 1; }
cp output_files/$name.sof "$src/build/" 2>/dev/null || cp $name.sof "$src/build/"
for f in fit.summary sta.summary flow.rpt; do cp output_files/$name.$f "$src/build/" 2>/dev/null || cp $name.$f "$src/build/" 2>/dev/null || true; done
crit=$(grep -c "Critical Warning" build.log || true)
latches=$(grep -ciE "Warning \(10240\)|inferring latch" build.log || true)
t1="$src/build/$name.table1.txt"
{
  echo "# Table 1 source: tools/qbuild.sh $(realpath --relative-to="$root" "$src") $name, $(date '+%Y-%m-%d %H:%M %Z')"
  echo "# commit $(git -C "$root" rev-parse HEAD)$(git -C "$root" diff --quiet HEAD -- rtl quartus || echo ' (rtl/ or quartus/ modified)')"
  echo "# sof sha256 $(sha256sum "$src/build/$name.sof" | cut -d' ' -f1)"
  tr -d '\r' < "$src/build/$name.fit.summary" | grep -E "Fitter Status|Quartus Prime Version|^Device|Total logic elements|combinational functions|Dedicated logic registers|Total memory bits|Embedded Multiplier|Total PLLs|Total pins"
  tr -d '\r' < "$src/build/$name.sta.summary" | awk -v crit="$crit" -v lat="$latches" '
    /^Type/  { t = $0; sub(/^Type *: */, "", t) }
    /^Slack/ { v = $3 + 0
               if (t ~ /Slow 1200mV 85C Model Setup/) setup = v
               if (t ~ /Hold/ && (hold == "" || v < hold)) { hold = v; ht = t } }
    END { printf "Setup slack, slow 85C, 20 ns clock : %+.3f ns  (f_max = 1000/(20 - slack) = %.1f MHz)\n", setup, 1000 / (20 - setup)
          printf "Worst hold slack                   : %+.3f ns  (%s)\n", hold, ht
          printf "Critical warnings / latch warnings : %d / %d\n", crit, lat }'
} > "$t1"
cat "$t1"
echo "SOF: $src/build/$name.sof"
