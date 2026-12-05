# Reproducing the report's tables

How to regenerate Table 1 (Quartus fit and timing) and Table 2 (board tests) of the
[final report](report/report.pdf), with or without a DE10-Lite. Every command runs from the
repository root. The scripts in `tools/` assume WSL with Quartus installed on Windows. On plain
Linux or Windows, run the Python commands directly and set `QUARTUS_BIN` if Quartus is elsewhere.
Below, `PY=host/.venv/bin/python` (it has `pyserial`, needed for a `/dev/tty*` or `COM` port).

| You need | For |
|---|---|
| Quartus Prime Lite 25.1std with MAX 10 support | Table 1, programming the board |
| DE10-Lite, USB-Blaster cable, a 3.3 V USB-UART adapter (we used an FTDI FT232R) | the board rows of Table 2 |
| Python 3.10+, `uv venv host/.venv && VIRTUAL_ENV=host/.venv uv pip install -r host/requirements.txt` | Table 2 and the reference model |
| StarCraft II (Linux headless 4.10 or the Windows client) and `DefeatRoaches.SC2Map` from DeepMind's PySC2 mini-games in `StarCraftII/Maps/` | only the game rows of Table 2 |
| Questa FSE (ships with Quartus) or Verilator 5 | the no-board route |

## Table 1: Quartus fit and timing

No Quartus API is involved. We use Quartus's command-line flow: `quartus_sh --flow compile` runs
Analysis & Synthesis, the Fitter, the Assembler and the Timing Analyzer. The table is read from two text reports
that the flow writes: `sc2fpga.fit.summary` (resources) and `sc2fpga.sta.summary` (slack per
timing corner). The single clock constraint is in [`quartus/sc2fpga/sc2fpga.sdc`](../quartus/sc2fpga/sc2fpga.sdc)
(50 MHz, 20 ns).

**Scripted (what we did):**

```bash
tools/qbuild.sh quartus/sc2fpga sc2fpga      # or: tools/demo.sh build
```

The script copies the project to a Windows temp folder, appends the pin assignments from
`quartus/common/de10_lite_pins.tcl`, compiles, and copies the bitstream and summaries back to
`quartus/sc2fpga/build/`. Its last step writes `build/sc2fpga.table1.txt` with every Table 1 row,
the commit and the bitstream's SHA-256. f_max is computed from the slack as 1000 / (20 − slack) MHz.
The run on December 4 is kept in
[`evidence/table1-rebuild-dec4.txt`](evidence/table1-rebuild-dec4.txt).

**Quartus GUI:** open `sc2fpga.qpf` in the repository root (that project already includes the pin
assignments), then choose Processing → Start Compilation. Read the numbers from Compilation Report → Flow Summary
and from Timing Analyzer → Summary (Setup) under "Slow 1200mV 85C Model", plus the worst Hold
slack over all corners (it is in "Fast 1200mV 0C Model").

Expected (Quartus 25.1std, default seed): 20,794 LEs, 19,844 combinational functions, 5,905
registers, 280 memory bits, 96 multipliers, 0 PLLs, 121 pins, setup slack +3.004 ns
(≈58.8 MHz), hold slack +0.113 ns, 0 critical warnings. A different Quartus version or fitter
seed can change placement and slack slightly. The resource counts should match exactly.

## Table 2: board tests

### Setup (once)

1. Adapter set to **3.3 V**: TXD → `GPIO[0]` (JP1 pin 1), RXD → `GPIO[1]` (JP1 pin 2), GND →
   GND. See [protocol.md](protocol.md).
2. Program the board: `tools/program.sh` (or Quartus Programmer with
   `quartus/sc2fpga/build/sc2fpga.sof`). The bitstream is volatile, so program it again after a power cycle.
3. Switches: **SW0 up** (FOCUS), **SW1 up** (squad tactics on), SW8 down (SW8 up pauses
   the board and it stops replying), SW9 down. Do not press KEY0/KEY1 during a run.
4. Port name: `win:COM5` from WSL (through a PowerShell bridge), `/dev/ttyUSB0` on Linux, `COM5`
   on native Windows. Commands below use `$PORT`.

### Rows 1–3: test frames, byte-exact

```bash
$PY host/hw_check.py --port $PORT --log docs/evidence/hw_check_<date>.txt
```

This sends every frame in `host/vectors/` (directed 34, SC2 trace 182, random 1,000,
two-squad sequences 1,780) and compares each reply byte for byte, cycle count and checksum
included, with the independent Python model in `host/sc2fpga/reference.py`. The model is
evaluated for the switch positions the board reports. Expected last line: `RESULT PASS 2996/2996`.
The same run prints row 5 (round trip: median and p95) and the maximum cycle count.

### Row 4: corrupted frame and recovery

```bash
$PY host/bad_frame.py --port $PORT          # or: tools/demo.sh badframe
```

The script sends a good frame, then the same frame with one checksum bit flipped, then the good frame
again, and pauses for Enter between steps. Expected: reply `BAD_CHECKSUM`, **LEDR1** lights,
**HEX5:4** shows `01`, and the third frame is answered `OK` without a reset. Our run:
[`evidence/board_badframe.txt`](evidence/board_badframe.txt).

### Row 6: FPGA compute per decision

`target_select` takes nF·nE + 2 clocks, so 9 Marines × 4 Roaches = 38 clocks = 0.76 µs at
50 MHz. Every reply carries this cycle count, and `hw_check` checks it against the model. In a
game the board also shows it on HEX3:0 (SW9 down). `fpga_cycles_max` in a game summary is 38.

### Rows 7–8: DefeatRoaches scores, board vs model

Play ten seeded games in step mode with the board, then the same ten with the Python model in
the board's place, and compare them decision by decision:

```bash
# SW0 down = CLOSEST, SW0 up = FOCUS; SW1 down
$PY host/sc2_demo.py --port $PORT  --episodes 10 --seed 1 --quiet --log host/logs/board_focus.jsonl
$PY host/sc2_demo.py --port model --policy 1 --regroup 0 --episodes 10 --seed 1 --quiet --log host/logs/model_focus.jsonl
python3 tools/compare_games.py host/logs/board_focus.jsonl host/logs/model_focus.jsonl
```

Use `--policy 0` and SW0 down for CLOSEST. Expected scores, seeds 1–10:
CLOSEST 12 72 37 12 13 12 22 22 72 47 (mean 32.1); FOCUS 37 92 37 47 37 46 57 82 107 82 (mean
62.4, 1,102 decisions). Our runs used the November 8 (CLOSEST) and November 30 (FOCUS)
bitstreams. `rtl/target_select.sv` has not changed since November 8 except for one comment, so
the submitted bitstream should give the same games. Summaries:
[`evidence/board_focus_games.jsonl`](evidence/board_focus_games.jsonl).

## Without a board

The same test frames go through the RTL in simulation, through the UART pins:

```bash
sim/run_sim.sh              # Questa FSE: directed, sc2_trace, random, lanchester, lanchester_keys
sim/run_verilator.sh        # Verilator 5: the same five sets, then the tb_lanchester unit test
python3 -m unittest discover -s sim -p 'test_*.py'     # host and reference-model unit tests
```

The game rows can be checked against the reference model alone (the `model` command above): it
gives the same scores as the board did. GitHub Actions runs the Verilator path on every push.

## Table 3 (squad tactics on vs off)

`tools/compare_regroup.py --port model --seeds 10` (and `--port $PORT` with SW1 up and SW1
down), described in [results.md](results.md#regrouping-on-vs-off-scripted-scenarios-model-and-board-december-2-2026).
