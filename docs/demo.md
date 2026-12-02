# Lab demo script

About 8 minutes, then questions. The steps follow the TAs' marking order: working features
(35 %), reset and input reliability (10 %), design walkthrough and questions (15 %). Each step
names who talks; Marlin runs the laptop throughout. Read [walkthrough.md](walkthrough.md) first.

## Before calling the TA (15 minutes)

Equipment: laptop with WSL, Quartus and SC2; DE10-Lite on the USB-Blaster; FT232R adapter set to
**3.3 V** (adapter TXD → `GPIO[0]`, header pin 1; RXD → `GPIO[1]`, pin 2; GND → GND); VGA monitor.

```bash
tools/demo.sh preflight     # USB-Blaster + 10M50DA, COM5, SC2 installs, Python env, bitstream
tools/demo.sh program       # volatile: reprogram after every power-cycle
tools/demo.sh check         # expect "RESULT PASS 2496/2496" (~40 s); leave it on screen
```

Then:

- All switches **down**. Hold **KEY0 + KEY1 for 1 s** (reset).
- Open Quartus on `quartus/sc2fpga/sc2fpga.qpf` → **Compilation Report → Flow Summary**, ready for step 7.
- Open [walkthrough.md](walkthrough.md) at the block diagram, ready for step 1.
- If the VGA picture is cut off on the left, press the monitor's **Auto Adjust**.

## 1. What it is (Marlin, 1 min)

Point at the block diagram (walkthrough §2), the board, the adapter wires and the monitor.

> "StarCraft II runs the fight on the PC. The PC only reads unit positions, sends them to the
> board over a UART link we built, and applies the board's answer. The FPGA decides which enemy
> each Marine shoots, and with two squads, whether each squad attacks, regroups or falls back.
> All the HDL is ours; no IP cores."

## 2. Targeting: CLOSEST vs FOCUS, live (Marlin, 2 min)

```bash
tools/demo.sh watch         # real-time SC2 window, 3 s countdown
```

- `SW0` down (CLOSEST): cyan banner; each Marine's line goes to its nearest Roach, so lines
  spread over several Roaches. The terminal prints each decision and its round trip time.
- **Flip `SW0` up (FOCUS)** mid-fight: banner turns orange, `LEDR3` lights, lines swing onto the
  weakest Roach in range. "Same PC code; one switch on the FPGA."
- `HEX3:0` shows the clock cycles of each decision (nF·nE + 2).
- Ctrl-C to stop.

## 3. The two-squad Lanchester controller (Vladislav runs the switches, Vaughn explains the screen, 2 min)

```bash
tools/demo.sh scenario regroup_wins     # SW0 and SW1 up first
```

Scenarios run in **slow motion (half speed)** so the regroup is easy to follow; `SPEED=0.25` slows it
further, `SPEED=1` is normal speed. The board still decides every 8 game loops. During the 6 s
countdown the SC2 window says in plain words what to watch for at the current `SW1` position; the
terminal also prints the scenario numbers and the board's switch settings. The text clears at
GO; from then on the VGA monitor is the display. The `CHEAT ... KillUnitByTag` chat lines come
from removing the map's surplus units at the start of the countdown; SC2 always prints them for
debug commands (KEY edits too) and they fade on their own. When the first wave is decided the game closes and the terminal prints a
**WAVE WON / WAVE LOST** banner (survivors and time).

**Don't click in the SC2 window during a run.** Commands given there are detected (`PLAYER INPUT` in
the terminal) and the result is marked **NOT A CLEAN RUN**; KEY edits and switch flips mid-run are
flagged the same way. Selecting units or moving the camera is fine.

- Squad A (3 Marines, squares) is too weak alone against 3 Roaches: 3² = 9 < 4·3² = 36. It turns
  **yellow (REGROUP)** and walks to squad B (diamonds); the magenta cross is its rally point.
- Together, (3 + 5)² = 64 ≥ 36: both turn **green (ATTACK)** and engage.
- **Flip `SW8` up (pause)** for 2–3 seconds: the board holds its reply, the picture freezes.
  Vaughn reads the bars: P_A, P_B, P_AB, P_E with their values, the white line is the threshold,
  and the banner shows `A:` and `B:` states. Flip `SW8` down within 5 s.
- Tap **`KEY0`** twice (`SW2` down): two Marines are added to the game, reported by the board in
  its next reply. (Shown on the board on Nov 30 in a two-squad game; rehearse it in this scenario.)
- Say the honest result: "Regrouping works, but it lost more fights than plain attacking:
  2 of 10 waves vs 10 of 10, on the board and in the model. Our enemy strength counts Roaches, not
  their health, so a half-won fight looks hopeless and the squad retreats under fire."

## 4. Corrupted packet and recovery (Hafsa, 1 min)

Close SC2 first (Ctrl-C). `SW9` down, `SW1` up.

```bash
tools/demo.sh badframe      # press Enter between the three steps
```

1. Good frame: OK; the monitor shows the two-squad test picture (A attacking, B regrouping, bars
   36 / 9 / 81 / 36).
2. Same frame with one checksum bit flipped: reply BAD_CHECKSUM, **`LEDR1` lights, `HEX5:4` = 01**,
   and the picture doesn't change, because `frame_rx` commits nothing from a bad frame.
3. Good frame again: OK, `HEX5:4` = 00, no reset needed. `LEDR1` stays on (sticky).

## 5. Reset and inputs (Vladislav, 1 min)

- Hold **`KEY0` + `KEY1` for 1 s**: `LEDR1` clears, the HEX digits go to 0, the units disappear
  from the VGA, squad states return to ATTACK.
- "Reset goes through a synchronizer to every state machine: UART, frame parser, control FSM,
  targeting, both squad FSMs and the error flags. Switches and keys are synchronized, and keys are
  debounced 20 ms. A single press adds exactly one unit; holding both never adds or removes one."
- Run `tools/demo.sh badframe` once more (step 1 only) to show the board answers normally
  after the reset.

## 6. Verification (Hafsa or Marlin, 30 s)

Point at the `check` output from setup: 2,496 frames over the real UART, every reply byte equal to
the independent Python reference; the same vectors pass in simulation (Questa and Verilator)
through the board's UART pin. Plus `tb_lanchester` (squad FSM alone) and `tb_vga_frame` (a full
VGA frame captured to an image).

## 7. Quartus summary (Marlin, 30 s)

On the Flow Summary: **20,255 LEs (41 %), 5,900 registers, 280 memory bits, 88 embedded
multipliers, 0 PLLs**; TimeQuest: **+3.471 ns setup slack at 50 MHz**. The VGA renderer is 69 % of
the logic because it tests all 16 Marines, 16 Roaches and 16 lines in parallel for every pixel.

Changes from the proposal, if asked: the reset is KEY0+KEY1 held, because single presses
became live unit editing; pause moved from KEY1 to `SW8`; "hold back" became FALLBACK with a last
stand, because holding stalled forever; the Lanchester step became sequential to meet timing
(the combinational version had −33.7 ns slack).

## 8. Questions

Each member answers on their own part ([walkthrough.md §7](walkthrough.md#7-what-each-member-presents)).

## If something fails

| Symptom | Do |
|---|---|
| `check` or `badframe`: no reply | `SW8` down? Adapter wires and 3.3 V jumper; then `tools/demo.sh program` |
| HEX all dark | Board was power-cycled: `tools/demo.sh program` |
| SC2 window never opens | `powershell.exe "Get-Process SC2_x64 \| Stop-Process"`, retry |
| SC2 window stays black | Stop `SC2_x64` and retry (WSL NAT networking; `winclient.py` handles it) |
| Board stops answering mid-game, VGA frozen | `SW8` is up. Put it down; the host recovers on its own |
| No board at all | `tools/demo.sh model 1` runs the Python reference instead. Say clearly that it is not the FPGA |
