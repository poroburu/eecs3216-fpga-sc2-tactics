#!/usr/bin/env bash
# Build the eClass archive: <student#1>_..._project.zip with the report, video (or link),
# HDL, pin assignments, testbenches and supporting files from the committed tree.
# usage: tools/package_submission.sh <report.pdf> <video.mp4|video_link.txt> [out-dir]
set -euo pipefail
root=$(realpath "$(dirname "$0")/..")
report=$(realpath "$1"); video=$(realpath "$2"); out=$(realpath "${3:-$root}")
name=213885025_219846914_219780428_220741781_project
[ -f "$report" ] && [ -f "$video" ] || { echo "report or video not found" >&2; exit 1; }
[ -z "$(git -C "$root" status --porcelain -- rtl quartus sim)" ] \
  || { echo "rtl/, quartus/ or sim/ has uncommitted changes; commit and recompile first" >&2; exit 1; }

stage=$(mktemp -d); trap 'rm -rf "$stage"' EXIT
mkdir "$stage/$name"
git -C "$root" archive HEAD rtl quartus sim host scenarios tools docs README.md \
  | tar -x -C "$stage/$name"
rm -rf "$stage/$name/host/sc2"                     # C++ SDK smoke test needs third_party; not part of the design
cp "$report" "$stage/$name/report.pdf"
cp "$video" "$stage/$name/$(basename "$video")"
sof="$root/quartus/sc2fpga/build/sc2fpga.sof"
if [ -f "$sof" ]; then
  mkdir -p "$stage/$name/quartus/sc2fpga/build"
  cp "$sof" "$root"/quartus/sc2fpga/build/sc2fpga.{fit,sta}.summary "$stage/$name/quartus/sc2fpga/build/" 2>/dev/null || true
fi
git -C "$root" rev-parse HEAD > "$stage/$name/COMMIT"

rm -f "$out/$name.zip"
(cd "$stage" && zip -qr "$out/$name.zip" "$name")
ls -lh "$out/$name.zip"
grep -E "Total logic elements|Total registers|Total memory bits" \
  "$stage/$name/quartus/sc2fpga/build/sc2fpga.fit.summary" 2>/dev/null \
  || echo "warning: no fit summary packaged; run tools/qbuild.sh quartus/sc2fpga sc2fpga" >&2
