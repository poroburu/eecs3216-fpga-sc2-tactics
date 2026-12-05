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
tools/demo.sh check         # expect "RESULT PASS 2996/2996" (~40 s); leave it on screen
```

Then:

- All switches **down**. Hold **KEY0 + KEY1 for 1 s** (reset).
- Open Quartus on `quartus/sc2fpga/sc2fpga.qpf` → **Compilation Report → Flow Summary**, ready for step 7.
- Open [walkthrough.md](walkthrough.md) at the block diagram, ready for step 1.
- If the VGA picture is cut off on the left, press the monitor's **Auto Adjust**.

**If the slot is only about two minutes**, run this short version (start `tools/demo.sh scenario
state_tour` before the TA arrives so its countdown covers the introduction; `SW1` up, all other
switches down):

| Time | Do | Point at on the VGA |
|---|---|---|
| 0–25 s | wait; when both squads turn teal (HOLD), `SW8` up for 2 s, then down | A (yellow) walks to B, which holds, under the magenta cross; then both teal HOLD with the cyan cross on them, P_AB 36 below the threshold 64 |
| 25–50 s | `SW2` down: `KEY0`, `KEY1`, then `KEY0` × 3, waiting for each update | combined bar 49, back to 36, then up; at 64 still teal HOLD (hysteresis), at 81 both green |
| 50–75 s | `SW0` up as they reach the Roaches; then `SW2` up, `KEY0` | banner changes from cyan CLOSEST to orange FOCUS and some target lines may jump (both rules can pick the same Roach); extra Roach: blue retreat, then orange last stand if cornered |
| 75–120 s | close SC2, `tools/demo.sh badframe`, then hold `KEY0`+`KEY1` 1 s | good → checksum error (`01`, LEDR1 lit) → good (`00`, LEDR1 stays lit); reset clears it |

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

**First, what `SW1` is for: off, then on, same layout and seed (`safe_hold`, about 50 s).**
Two squads of 3 Marines against 4 Roaches: too weak even together (36 vs 64). Nothing is added
automatically: **you send the reinforcements with `KEY0` (`SW2` down), one Marine per press**,
joining the smaller squad. This is the layout from the measured comparison (7 of 10 waves won with
`SW1` on, 0 of 10 off; 9 of 10 on with the current host and rules; `docs/results.md`), where 3 Marines arrived on a timer at about 11 s;
`tools/demo.sh scenario` skips that timer (`--keys-reinforce`) so you choose the moment.

```bash
tools/demo.sh scenario safe_hold 3   # SW1 DOWN first, SW0 up, SW2 down
tools/demo.sh scenario safe_hold 3   # then SW1 UP
```

- `SW1` down: banner shows both squads ATTACK (green), target lines at once; all 6 charge and are
  wiped out ("WAVE LOST"). Pressing `KEY0` here only feeds single Marines into a fight already lost.
- `SW1` up: the squads start together (4.5 units apart, inside the 5-unit radius), so there is no
  REGROUP here: straight to teal **HOLD** with the cyan cross on them: too weak, but out of range
  (the Roaches are leashed), so A steps over to B (the hold point is the leading squad's centre) and
  then they stand still, no one shooting, for as long as you like (until the map timer, about 80 s).
  Explain the bars, then **press `KEY0` three times**, waiting for each update: P_AB 49, 64, then
  81 ≥ 64 + 8 (hysteresis): both turn green and attack with 9 Marines.
- KEY presses mark the run "NOT A CLEAN RUN": correct, it is a demonstration; the measured numbers
  come from `tools/compare_regroup.py`, which keeps the fixed timer.
- `SW0` is independent: it picks every Marine's target in both runs; `SW1` only decides whether a
  squad uses it (ATTACK) or walks to its rally point (REGROUP, FALLBACK).

Then, if time allows, reinforcements on demand:

```bash
tools/demo.sh scenario reinforce     # SW0, SW1 and SW2 UP first (KEY0 then adds a Roach)
```

`reinforce`: Squad A (5 Marines) stands below-right of 2 Roaches; Squad B (3) waits in the far
upper corner, about 14 map units away. It is a demo layout only; the SW1 on/off numbers come from
the six measured layouts.

The SC2 window first shows what to expect for the current `SW1` position while the PC walks the
squads to their start spots (that walk is setup, not the board). Then a 6 s countdown runs with
the squads standing still; at GO the text clears and **every move after that is the board's
decision**. The terminal also prints the scenario numbers and the board's switch settings. The
`CHEAT ... KillUnitByTag` chat lines come from removing the map's surplus units during setup;
SC2 always prints them for debug commands (KEY edits too) and they fade on their own. When the first wave is decided the game closes and the terminal prints a
**WAVE WON / WAVE LOST** banner (survivors and time).

**Don't click in the SC2 window during a run.** Commands given there are detected (`PLAYER INPUT` in
the terminal) and the result is marked **NOT A CLEAN RUN**; KEY edits and switch flips mid-run are
flagged the same way. Selecting units or moving the camera is fine.

- At GO, A is strong enough alone (5² = 25 ≥ 4·2² = 16): **green ATTACK**. B is too weak alone
  (9 < 16), but it is out of range and A is winning without it, so it stays **teal HOLD**, in
  reserve. (Before this rule a weak squad always walked to the other one, so B joined at once.)
- **Press `KEY0` once (SW2 up) within about 4 s of GO**, while A is still fighting: a third Roach
  appears, P_E = 36. A (25) is no longer strong enough alone, and B is no longer in reserve: both
  turn **yellow REGROUP**. A is in Roach range and B is safe, so **A falls back to B** and B holds;
  both magenta crosses sit on B.
- Once their centres are within 5 map units, P_AB = (5 + 3)² = 64 ≥ 36 + 8: both turn **green
  ATTACK** and fight together. Model runs (seed 1) with the Roach added 1, 3 and 4.5 s after GO all won
  the wave; A usually loses a Marine around 3 s, which still works (P_AB 49 ≥ 44).
- With `SW1` down (run it again): both squads attack at once, no reserve and no regroup.
- **Flip `SW8` up (pause)** for 2–3 seconds: the board holds its reply, the picture freezes.
  Vaughn reads the bars: P_A, P_B, P_AB, P_E with their values, the white line is the threshold,
  and the banner shows `A:` and `B:` states. Flip `SW8` down within 5 s.

**Then step through the state machine with the keys** (`SW1` up, `SW2` down):

```bash
tools/demo.sh scenario state_tour
```

Two 3-Marine squads against 4 full-health Roaches (P_E = 4·4² = 64), both starting out of range.

| You do | The board decides (VGA banner and colours) |
|---|---|
| nothing | both **REGROUP** (yellow): equal sizes, so A walks to B and B holds |
| nothing | together, P_AB = 6² = 36 < 64, out of range: **HOLD** (teal), standing still safely; the cyan cross sits on them |
| `KEY0` × 3 | each Marine joins the smaller squad, at its centre. P_AB 49, 64, then 81 ≥ 64 + 8 (hysteresis): both **ATTACK** (green) |
| `SW2` up, `KEY0` × 1–2 | Roaches added: P_E 100 or 144 > P_AB, too weak again; in range of the Roaches, so **FALLBACK** (blue): they retreat, and once out of range they **HOLD** again |
| nothing | chased into a corner with nowhere further to go: **last stand** (orange), fight to the end |

The safe hold lasts until the map's own timer ends the round (about 80 s), so there is time to
explain the screen before pressing `KEY0`. Key presses mark the run "NOT A CLEAN RUN": correct,
it is a demonstration, not a measurement. While the squads are together they share strength
(P_AB) but each keeps its own state: at exactly 64 vs 64 a squad already attacking stays green,
one coming from REGROUP waits for 72. One squad attacking alone needs the squads apart (`strong_a`).
If the live last stand doesn't happen in time, move on and cite the simulated `cornered_last_stand`
case; the corrupted-packet step matters more.
- Say the honest result (six layouts, predictions written before the runs, board identical to the
  model): "Holding out of range until reinforcements arrive works: 7 of 10 waves won against 0 of
  10 when everyone charges. Walking back to regroup did not win more waves, because the Roaches
  follow the weak squad. And counting Roach health matters: with Roaches counted only by number,
  a half-won fight looked hopeless and the squad retreated (2 of 10 waves); with firepower × health
  it wins 9 of 10."

## 4. Corrupted packet and recovery (Hafsa, 1 min)

Close SC2 first (Ctrl-C). `SW9` down, `SW1` up.

```bash
tools/demo.sh badframe      # press Enter between the three steps
```

1. Good frame: OK; the monitor shows the two-squad test picture (A attacking, B holding in reserve, bars
   36 / 9 / 81 / 26: the three Roaches are wounded (145, 105 and 65 HP), so P_E is 26, not 4·3² = 36).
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

Point at the `check` output from setup: 2,996 frames over the real UART, every reply byte equal to
the independent Python reference; the same vectors pass in simulation (Questa and Verilator)
through the board's UART pin. Plus `tb_lanchester` (squad FSM alone) and `tb_vga_frame` (a full
VGA frame captured to an image).

## 7. Quartus summary (Marlin, 30 s)

On the Flow Summary: **20,794 LEs (42 %), 5,905 registers, 280 memory bits, 96 embedded
multipliers, 0 PLLs**; TimeQuest: **+3.004 ns setup slack at 50 MHz** (hold +0.113 ns). The VGA renderer is 69 % of
the logic because it tests all 16 Marines, 16 Roaches and 16 lines in parallel for every pixel.

Changes from the proposal, if asked: the reset is KEY0+KEY1 held, because single presses
became live unit editing; pause moved from KEY1 to `SW8`; "hold back" became two states, FALLBACK
(in range: retreat) and HOLD (out of range: stand safely), with a last stand when cornered, because
holding in range stalled forever; the Lanchester step became sequential to meet timing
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
