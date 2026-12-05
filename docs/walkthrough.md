# Team walkthrough: start here

This is the one document each group member needs before the lab demo. It covers the whole design
in the order the data flows, then gives each member one part to present and the questions a TA is
likely to ask about it. You don't need anything in `archive/`. The other docs are reference:
[how-it-works.md](how-it-works.md) has a worked example with real bytes, [protocol.md](protocol.md)
the exact frame formats, [results.md](results.md) every measurement.

The course allows outside help, but **every member must understand the design and be ready to
answer questions on it**. When you answer, say truthfully what you worked on.

## 1. The whole project in five sentences

1. StarCraft II runs a fight on the PC: our Marines against enemy Roaches.
2. Several times a second, a Python program on the PC reads every unit's position and health,
   packs them into a **frame of bytes**, and sends it to the DE10-Lite over a **UART** serial link.
3. The FPGA checks the frame, then computes **which Roach each Marine should shoot**
   (switch `SW0` picks the rule) and, in the two-squad mode, **whether each squad should attack,
   regroup with the other squad, or fall back** (switch `SW1` turns this on).
4. The FPGA sends its decision back as a reply frame. The PC only turns it into game orders.
5. The FPGA also draws its own view of the fight on a **VGA monitor** and shows status on the
   **HEX displays and LEDs**.

The PC never decides anything. If the board doesn't answer, the Marines get no new orders.

## 2. The block diagram

```
                 DE10-Lite (MAX 10, one 50 MHz clock, no PLL)
            ┌───────────────────────────────────────────────────────────────┐
 PC  ──TX──▶│ uart_rx ─▶ frame_rx ──┬─▶ target_select ─┐                    │
 (USB-UART) │  (bits→bytes) (bytes→ │   (who to shoot) │                    │
            │               checked │                  ├─▶ frame_tx ─▶ uart_tx ──RX──▶ PC
            │               snapshot)└─▶ lanchester_ctrl┘  (reply     (bytes→bits)
            │                            (attack/regroup/   bytes)            │
            │                             fall back)                          │
            │   sc2fpga_top: control FSM IDLE→COMPUTE→(PAUSE)→REPLY→IDLE      │
            │                copies each finished decision into display regs  │
            │                    │                                            │
            │   display regs ──▶ vga_timing + vga_render + vga_text ─▶ VGA    │
            │                ──▶ hex7seg ×6, LEDR                             │
            │   SW, KEY ──▶ synchronizers, key_ctrl (debounce, reset chord)   │
            └───────────────────────────────────────────────────────────────┘
```

Every module in `rtl/` is our own SystemVerilog. **No Quartus IP cores** (no PLL, no RAM IP).
`rtl/README.md` lists them in one table.

## 3. Words you need

| Term | What it means here |
|---|---|
| **UART 8-N-1, 115200 baud** | Serial bytes: 1 start bit (0), 8 data bits LSB first, 1 stop bit (1). 50 MHz / 115200 = **434 clocks per bit**. |
| **Synchronizer** | Two flip-flops in a row on any input that isn't clocked by our clock (UART RX, switches, keys), so a signal that changes mid-clock can't make the logic misbehave (metastability). |
| **Debounce** | A button bounces for a few ms when pressed. `key_ctrl` only accepts a new level after it has been stable for 20 ms. |
| **FSM** | Finite state machine: a state register plus rules for the next state. We have one in nearly every module. |
| **Pipeline** | Splitting a calculation into stages with registers between them, so a new input can start every clock while earlier ones finish. |
| **Checksum** | The sender adds up all the bytes (mod 256) and appends the result; the receiver recomputes it. A mismatch means the frame was corrupted. |
| **Fixed point Q7.4** | Positions are sent as integers = map units × 16, so 1/16 map-unit precision without floating point. 11 bits, 0..2047. |
| **Pixel enable** | VGA needs 25 MHz. Instead of a PLL, a flip-flop toggles every clock and the VGA logic only advances when it is 1. One clock domain, no clock crossing. |
| **Lanchester's square law** | A model of battles: an army of N identical units has strength k·N². Two squads of 5 apart: 25 + 25 = 50. Together: 10² = 100. Hence "regroup before fighting". |

## 4. One decision, step by step

Follow one frame through the hardware. (Real bytes for this example are in
[how-it-works.md](how-it-works.md#walk-through-one-decision).)

1. **`uart_rx`**: watches the RX pin. A falling edge might be a start bit; it waits half a bit
   (217 clocks) and checks the line is still low, then samples each data bit in the middle of the
   bit (every 434 clocks). If the stop bit isn't 1 the byte is thrown away. Outputs a byte and a
   one-clock `valid` pulse.
2. **`frame_rx`**: an FSM that knows the frame layout: sync byte `A5` (one squad) or `A6`
   (two squads), snapshot number, Marine count, Roach count, attack reach², then each Marine's x/y
   (and squad), each Roach's x/y/HP, then the checksum. It writes fields into **staging
   registers** while keeping a running sum. Only if the checksum matches and every value is legal
   does it copy everything into the **committed registers in one clock** and pulse `req_ok`.
   Otherwise it pulses `req_err` with a code: 01 bad checksum, 02 bad count (>16 units),
   03 timeout (no byte for 10 ms), 04 value out of range. A bad frame can never leave
   half-written data behind.
3. **`sc2fpga_top` control FSM**: in IDLE, on `req_ok` it goes to COMPUTE and starts both
   calculators. On `req_err` it goes to ERROR and sends an error reply.
4. **`target_select`** (both modes): for every (Marine, Roach) pair, one pair per clock through
   three pipeline stages: **subtract** (dx, dy), **square and add** (d² = dx² + dy², using
   embedded multipliers), **compare** (keep the best Roach so far for this Marine). The
   "best" is the smallest **key**, explained in part 6. 7 Marines × 3 Roaches = 21 pairs, plus 2
   clocks to drain the pipeline: **23 clocks = 0.46 µs**. In general **nF·nE + 2** clocks; that
   number is shown on `HEX3:0`.
5. **`lanchester_ctrl`** (two-squad mode only): counts Marines per squad and Roaches, computes
   strengths and centroids, and steps each squad's FSM. Takes 21 clocks.
6. **Back in the top FSM**: when both are done it copies the result into **display registers**
   (so the VGA always shows one complete decision), then goes to REPLY. If `SW8` is up it waits
   in PAUSE first, holding the reply.
7. **`frame_tx`** sends the reply bytes (sync `5A`/`5B`, snapshot, status, policy, one target per
   Marine, squad states, rally points, strengths, cycle count, checksum) through **`uart_tx`**.
8. **PC**: checks the reply, sends SC2 an Attack order for each Marine whose target changed (or a
   Move to the rally point for a squad that is regrouping or falling back), lets the game run 8
   ticks (0.36 s), and repeats.

The FPGA computes in under 1 µs. The round trip is about 15–25 ms, almost all of it the serial
link and USB. We don't claim the FPGA makes the game faster; we claim it computes the exact
specified answer, every time, in a fixed number of clocks.

## 5. The board controls

| Control | Does |
|---|---|
| `SW0` | Targeting rule: down = CLOSEST, up = FOCUS |
| `SW1` | Squad tactics: down = always attack, up = Lanchester attack/regroup/fall back |
| `SW2` | Which unit KEY0/KEY1 add or remove: down = Marine, up = Roach |
| `SW3` / `SW4` | Cautious (attack only at 2× enemy strength) / reckless (0.5×) |
| `SW8` | Pause: show the decision, hold the reply until released |
| `SW9` | HEX view: down = error code + cycle count, up = debug (snapshot, C/F, status, squad states) |
| `KEY0` / `KEY1` | Add / remove one unit in the game |
| **`KEY0` + `KEY1` held 1 s** | **Reset** |
| `LEDR0` / `LEDR1` / `LEDR2` | Good frame / rejected frame (stays on) / frame dropped while busy (stays on) |
| `HEX5:4` / `HEX3:0` | Last status code / clock cycles per decision |

### Reading the VGA screen

![VGA legend](img/vga_legend.png)

Both frames are simulated from the board's `VGA_R/G/B` pins (`sim/tb_vga_frame.sv`; figure built by
`sim/vga_legend.py`). The screen has three bands: the **banner** (rows 0–23), the **map** (rows
24–419, 1.6 px per 1/16 map unit, north up) and the **strength bars** (rows 420–479).

| # | Element | Meaning |
|---|---|---|
| 1 | Banner colour and first word | Policy: orange FOCUS, cyan CLOSEST (`SW0`); red ERROR after a rejected frame |
| 2 | `SW1 ON` / `SW1 OFF` | Squad tactics on (green) or off (grey) |
| 3 | `TUNED 1x` / `CAUTIOUS 2x` / `RECKLESS .5x` | Attack threshold P_T = P_E, 2·P_E (`SW3`) or P_E/2 (`SW4`) |
| 4 | `KEY MARINE` / `KEY ROACH` | Which unit `KEY0`/`KEY1` add or remove (`SW2`) |
| 5, 6 | `A:<state>`, `B:<state>` | Each squad's state, on the state colour (two-squad mode only) |
| 7 | Hollow square ring | A Roach. Each Roach index has its own colour (0 red, 1 yellow, 2 magenta, 3 orange, …); a **filled centre** means at least one Marine targets it |
| 8 | Ring with no centre | A Roach no Marine has chosen |
| 9 | Small filled square | A squad A Marine |
| 10 | Diamond with a white centre | A squad B Marine |
| 11 | Dim line | A Marine's chosen target, in that Roach's colour. Drawn only for squads in ATTACK |
| 12 | **Magenta crosshair** | **REGROUP rally point**: the centre of the squad being joined. If both squads regroup, one walks to the other, which holds (the one in Roach range walks; otherwise the smaller); both crosses then sit on the squad that holds |
| 13 | Bars P_A, P_B, P_AB, P_E | Square-law strengths, 2 px per unit; P_A and P_B in their squad's state colour, P_E red. A bar over 255 is drawn full with a white end cap |
| 14 | White vertical line | The attack threshold P_T (magenta at the right edge if beyond the scale) |
| 15 | Numbers on the right | The four strengths in decimal |
| 16 | Marine colour (two-squad mode) | Green ATTACK, yellow REGROUP, **blue FALLBACK**, **teal HOLD**, orange last-stand ATTACK |
| 17 | **Cyan crosshair** | **FALLBACK retreat point**: 6 map units further from the Roaches than the squad, updated every decision; in **HOLD** (teal) it sits on the squad itself |
| 18 | P_AB colour | Bright cyan when P_AB ≥ P_T (strong enough together), dark teal when below |
| | Grid | One line per map unit |

In one-squad mode (`tools/demo.sh watch`), every Marine is a square in the colour of the Roach it
targets (grey if none), and there are no crosshairs or squad states.

Two colour clashes to be ready for: Roach 1 is yellow like REGROUP Marines, and Roach 2 is magenta
like the rally crosshair. Roaches are always rings; Marines and crosshairs never are. When a squad
is in REGROUP or FALLBACK the FPGA still computes its targets (filled Roach centres), but the PC
sends Move orders instead, so no line is drawn.

## 6. The two decisions the FPGA makes

**Which Roach to shoot (`SW0`).** For each Marine and each Roach the hardware builds one 36-bit
number and keeps the smallest:

```
key = { out_of_range (1 bit) | HP if in range, else 0 (8 bits) | distance² (23 bits) | Roach index (4 bits) }
CLOSEST: out_of_range and HP forced to 0  → smallest distance wins
FOCUS:   in-range Roaches beat out-of-range ones, then lowest HP, then nearest
```

Comparing one 36-bit number compares the fields in priority order, because the most important
field sits in the highest bits. The Roach index at the bottom makes ties deterministic.
FOCUS concentrates fire on the weakest Roach in range, so enemies die sooner and stop shooting.

**Attack, regroup or fall back (`SW1`).** With N Marines in a squad and M Roaches:

- strengths: P_A = N_A², P_B = N_B², P_AB = (N_A + N_B)², and for the Roaches
  P_E = 4·M·(ΣHP/145): Lanchester's fighting strength is firepower × hit points, so M Roaches
  shooting, times their health in full-Roach units (145 HP each). At full health that is 4·M²
  (a Roach is worth about two Marines, so k = 4; we checked this against 384 test fights, 92 %
  correct). Wounded Roaches count for less, so a half-won fight no longer looks hopeless;
- squads are **together** when both exist and their centres are within 5 map units;
- **ATTACK** if the strength in use (P_AB if together, else the squad's own) ≥ the threshold
  (P_E, or 2·P_E cautious, or P_E/2 reckless). To go *back* to ATTACK it needs 8 more
  (**hysteresis**, so it doesn't flicker);
- else, if they're apart and the other squad exists:
  - **HOLD in reserve** if this squad is out of Roach range and the other squad is strong enough on
    its own (its own P ≥ its current threshold): it isn't needed, so it stays safe and waits;
  - otherwise **REGROUP**: join the other squad. If both squads regroup and only one is in Roach
    range, that one walks back to the safe one, which holds still. Otherwise only the smaller one
    walks (to the larger one's centre) and the larger one holds; equal sizes, A walks and B holds.
    This is what makes REGROUP look different from FALLBACK;
- else the squad is too weak, and its state depends on whether the Roaches can reach it:
  - **FALLBACK** (blue, moving): the squad is within 8 map units of the Roaches' centre, so it
    walks away (a point 6 units further, every decision, never off the arena);
  - **HOLD** (teal, standing still): out of range, the Roaches are leashed, so it is **safe to hold
    position** as long as it takes, waiting for reinforcements. If the Roaches come back into
    range it returns to FALLBACK.
  If both squads are too weak, the smaller follows the larger.
- **Last stand**: if a falling-back squad is still in range but can't get any further away (it is
  cornered against the arena edge), it turns and fights to the end. Backstop: after 56 decisions
  (about 20 s) in a row retreating *in range* it does the same. A last stand ends only when more
  Roaches arrive (both squads re-decide) or that squad gets more Marines (only that squad re-decides).

Three precise points a TA may ask about:

- **Together shares strength, not the decision.** Both squads use P_AB, but each keeps its own
  state, hysteresis, last-stand flag and backstop count. At P_AB = 64 against a threshold of 64, a
  squad already attacking stays in ATTACK, while one coming from REGROUP needs 72.
- **"Safe" is measured on the leader's centre.** HOLD starts when that centre is more than
  8 map units from the Roaches' centre; a single Marine at the edge can still be shot. The +8
  hysteresis is on strength only, so squads sitting right at the 5-unit "together" distance can
  switch between REGROUP and FALLBACK/HOLD.
- **"Cornered" means the retreat point (after clamping to the arena) moves the squad less than
  1 map unit on both axes.** In practice that is an arena corner or edge. It also triggers if the
  squad's and Roaches' centres coincide, since there is then no direction to retreat in. The 56 is
  a count of *decisions* (one per 8 game loops), not clock cycles: the hardware decides each one in
  at most 26 clock cycles.

Every decision, each squad's next state is chosen like this (`rtl/lanchester_ctrl.sv`, function
`rule`), checked top to bottom:

| Condition | Next state |
|---|---|
| `SW1` down, no Roaches, or this squad has no Marines | ATTACK |
| In a last stand, and no new wave or reinforcements | ATTACK (last stand continues) |
| Strength in use ≥ threshold (+8 if not already attacking) | ATTACK |
| Squads apart, other squad exists, this one out of range, other strong enough alone | HOLD (reserve) |
| Squads apart and the other squad exists | REGROUP (if both regroup: the one in Roach range walks to the safe one; else the smaller walks to the larger) |
| Otherwise, in Roach range (together but still too weak, or alone) | FALLBACK (retreat); cornered, or 56 in a row in range: last-stand ATTACK |
| Otherwise, out of Roach range | HOLD (stand still, safe, wait for reinforcements) |

Honest result (board identical to the model run for run): regrouping worked mechanically
(squads met up with survivors in every run). When P_E counted only Roaches, `regroup_wins` won
2 of 10 waves against 10 of 10 for plain attack: a half-won fight looked hopeless, so the squad
fell back, was chased into a corner without shooting and made its last stand there. With P_E from
Roach health it wins 9 of 10. Plain attack still wins 10 of 10 there, because the squads start
close enough to arrive together anyway.

Then we tested SW1's intent directly, with three more layouts and the predictions written down
before any run. **Holding safely until reinforcements arrive works**: on `safe_hold` (3 + 3 Marines
vs 4 Roaches, +3 Marines after 11 s) SW1 on won 7 of 10, SW1 off 0 of 10. **Regrouping across a
gap did not help**: the Roaches follow the weak squad as it walks back, so the fight comes along
(`regroup_wide`: 9 vs 9 waves). All runs and both failed predictions are in `docs/results.md`.

**`SW0` and `SW1` are independent.** The board picks a target for every Marine on every frame
(`SW0`: CLOSEST or FOCUS). `SW1` decides whether a squad uses it: in ATTACK (and last stand) the
Marines attack their `SW0` target; in REGROUP or FALLBACK they walk to the rally point instead.
`SW1` down means both squads are always in ATTACK, so `SW0` alone decides. We say this in the demo and the
report; it's a measured finding, not a bug.

## 7. What each member presents

Each member gets one or two questions on their part. Suggested split, following the proposal roles.
Agree on it as a team.

| Member | Presents | Files |
|---|---|---|
| Marlin Lachance | Architecture overview; targeting pipeline; squad FSM | `target_select.sv`, `lanchester_ctrl.sv` |
| Vaughn Chan | VGA display: timing, drawing, strength bars | `vga_timing.sv`, `vga_render.sv`, `vga_text.sv` |
| Hafsa Manazir | UART link and frame checking | `uart_rx.sv`, `uart_tx.sv`, `frame_rx.sv`, `frame_tx.sv` |
| Vladislav Prasko | Top-level control, reset and inputs | `sc2fpga_top.sv`, `key_ctrl.sv` |

### Marlin: `target_select.sv`, `lanchester_ctrl.sv`

- **In 30 seconds:** "One Marine–Roach pair enters a three-stage pipeline every clock: subtract,
  square, compare. The comparison uses one 36-bit key so a single less-than implements the whole
  priority rule. In two-squad mode a second, sequential unit computes square-law strengths and
  steps one FSM per squad."
- **Q: Why a pipeline?** Without it each pair would need subtract, multiply and compare in one
  clock, which would be a long combinational path. With registers between stages each stage is
  short and we still finish one pair per clock.
- **Q: Why is the Lanchester unit sequential instead of combinational?** The first combinational
  version failed timing by 33.7 ns at 50 MHz. Done over 21 clocks it passes; the whole design now
  has +3.004 ns setup slack.
- **Q: How do you get a centroid without a divider?** Sum the coordinates, then multiply by a
  lookup of round(32768 / n) and shift right 15 bits.
- **Q: How did you test it?** `sim/tb_lanchester.sv` (19 directed checks of the FSM alone) and
  the 1,780-case `lanchester` vector set through the whole board, compared byte for byte with the
  Python reference `host/sc2fpga/reference.py`.

### Vaughn: `vga_timing.sv`, `vga_render.sv`, `vga_text.sv`

- **In 30 seconds:** "`vga_timing` counts 800 × 525 pixel positions at 25 MHz and makes the
  sync pulses for 640×480 at 60 Hz. `vga_render` decides each pixel's colour from the display
  registers in a pipeline: unit markers, a line from each Marine to its target, strength bars,
  and a text banner from a small font ROM."
- **Q: Where does 25 MHz come from?** No PLL: a flip-flop toggles every 50 MHz clock to make a
  pixel enable, and the counters only advance when it is 1.
- **Q: How do you draw a line without division?** A pixel P is on the line from Marine F to
  target T if it's inside their bounding box and the cross product |(P−F)×(T−F)| ≤ max(|dx|,|dy|).
  That's two multiplies per line; 16 lines use **64 of the 88 embedded multipliers**.
- **Q: Why is `vga_render` 69 % of the logic (14,008 LEs)?** It tests all 16 Marines, 16 Roaches
  and 16 lines in parallel for every pixel, so every unit has its own comparators and multipliers.
- **Q: Why doesn't the picture tear mid-update?** It reads only the display registers, which the
  top FSM updates in one clock when a decision is complete.
- **Q: How was it tested?** `sim/tb_vga_frame.sv` captures a whole frame from the VGA pins to an
  image (`docs/img/vga_sim_v2.png`, and `vga_sim_corners.png` with units on every arena edge); the same frame was then checked on a real monitor
  (`docs/img/vga_board_v2.jpg`, taken before the December 1 change of map scale).
- **Q: How do screen pixels map to game positions?** `mx = 320 + 5x/8`, `my = 578 − 5y/8` in
  1/16 map units (5x = 4x + x, so shifts and one adder). The map area then covers the whole arena,
  clear of the banner and the bars, with the same scale in x and y.

### Hafsa: `uart_rx.sv`, `uart_tx.sv`, `frame_rx.sv`, `frame_tx.sv`

- **In 30 seconds:** "`uart_rx` turns the serial line into bytes, sampling each bit in its middle.
  `frame_rx` is an FSM that parses the frame, checks the checksum, the counts and the value
  ranges, and only then commits the snapshot all at once. `frame_tx` and `uart_tx` send the reply
  back."
- **Q: Why 434?** 50,000,000 / 115,200 = 434.03 clocks per bit (0.0064 % error).
- **Q: Why sample in the middle of a bit?** That's the furthest point from the edges, so small
  clock differences between PC and board don't cause errors. The start bit is checked again at
  its middle to reject glitches.
- **Q: What happens with a corrupted frame?** The checksum doesn't match, so nothing is committed:
  the board replies with status 01, `LEDR1` lights, `HEX5:4` shows 01, and the next good frame is
  processed normally without a reset. (This is a live demo step.)
- **Q: What's the staging/committed split for?** So a frame that fails halfway never overwrites
  the data the calculators and the VGA are using.
- **Q: How was it tested?** `sim/tb_sc2fpga.sv` sends every test frame bit by bit into the
  board's RX pin and checks every reply byte, including directed bad-checksum, bad-count,
  bad-range and timeout cases, each followed by a good frame. On the board,
  `tools/demo.sh check` sends 2,996 frames over the real cable: all match.

### Vladislav: `sc2fpga_top.sv`, `key_ctrl.sv`

- **In 30 seconds:** "The top level connects everything and has the main control FSM: IDLE, then
  COMPUTE when a good frame arrives, an optional PAUSE when `SW8` is up, REPLY, and back to IDLE.
  A bad frame goes to ERROR, which sends an error reply. `key_ctrl` debounces the two buttons:
  a single press adds or removes a unit, and both held for one second resets the board."
- **Q: What does reset clear?** Power-on, or both keys held 1 s, drives `rst` through a 3-flop
  synchronizer into every FSM (UART, frame parser, control FSM, targeting, squad FSMs) and
  clears the sticky error LEDs. Unit counts go to 0, so the VGA clears. (Live demo step.)
- **Q: Why can't holding both keys also add a unit?** `key_ctrl` remembers that the keys were
  pressed together (`chord`) and suppresses add/remove until both are released.
- **Q: What if a new frame arrives while the board is busy?** `frame_rx` only commits in IDLE;
  otherwise it drops the frame and lights `LEDR2` (overrun).
- **Q: Why synchronize the switches?** They change at arbitrary times relative to the clock; two
  flip-flops make metastability vanishingly unlikely before the logic sees them.
- **Q: How was it tested?** `tb_sc2fpga.sv` drives the whole top level through its pins,
  including the `lanchester_keys` vectors that tap and hold the keys.

## 8. Numbers everyone should know

| | |
|---|---|
| Logic elements | **20,794 / 49,760 (42 %)**, of which `vga_render` about 14,000 (14,025 in the December 1 build) |
| Registers | 5,905 |
| Embedded 9-bit multipliers | 96 / 288 (64 VGA lines, 28 Lanchester, 4 distances) |
| Memory bits | 280 (two delay chains Quartus packed into M9K blocks; no data in RAM) |
| PLLs | 0 |
| Timing | 50 MHz, **+3.004 ns** setup slack, +0.113 ns hold, no failing paths |
| Clocks per decision | nF·nE + 2 (e.g. 23 for 7 vs 3); max 258 = 5.16 µs |
| Tests | 2,996 frames in simulation **and** on the board, every byte equal to the Python reference |

## 9. If you don't know an answer

Say what you do know and where it is ("that's in `frame_rx`, the checksum check is at the end of
the frame"), and let the member who presents that part add to it. Don't guess numbers; they are
all in section 8 and in [results.md](results.md).

## 10. Practice before the demo (30 minutes)

1. Each member explains their part to another member in two minutes, using only the block diagram.
2. Trace one decision out loud: one person per step in part 4.
3. Run the demo once end to end with [demo.md](demo.md), each member doing their own step.
