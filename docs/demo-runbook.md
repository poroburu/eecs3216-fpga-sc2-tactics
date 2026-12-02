# Demo runbook

Baseline commands retained from PR #6 (November 8, 2026). Read
[how-it-works.md](how-it-works.md) first. The updated eight-minute presentation is
in [demo.md](demo.md); planned features there are separate from these commands.
See [results](results.md) and the unverified items below before making claims
about board FOCUS or physical target-line evidence. For the commands tested on
porotome on November 12, including its custom Windows SC2 path and Linux operation,
use the [operating runbook](runbook.md).

## Equipment

- A PC with WSL2, Quartus Prime Lite 25.1std, the Linux SC2 4.10 client in `~/StarCraftII`,
  and the Windows SC2 client.
- DE10-Lite on the USB-Blaster.
- FT232R USB-UART adapter (COM5), set to **3.3 V**, wired as:
  - adapter TXD → `GPIO[0]` (header pin 1)
  - adapter RXD → `GPIO[1]` (header pin 2)
  - GND → GND
- VGA monitor on the DE10-Lite VGA port. Checked on a Dell monitor on November 30
  ([photo](img/vga_board_v2.jpg)). If the left edge (the F of FOCUS) is cut off, run the
  monitor's **Auto Adjust**: the mostly black picture can fool its auto-position.

## 10 minutes before

```bash
cd <repo>
tools/demo.sh preflight     # USB-Blaster + 10M50DA, COM5, both SC2 installs, Python env, bitstream
tools/demo.sh program       # the bitstream is volatile: reprogram after every power-cycle
tools/demo.sh check         # expect "RESULT PASS 2496/2496" (~40 s)
```

`check` is a dry run, not part of the demo. It pushes about 60 frames a second, so the
VGA and HEX flicker too fast to follow. Keep its last lines on screen to quote in step 5.

Set `SW0` down (CLOSEST), `SW4..1` and `SW8` down, then hold `KEY0` and `KEY1` together for
about a second to reset. A single `KEY0` press no longer resets: it **adds a Marine** (or a
Roach with `SW2` up) in a V2 game. The full control list is in
[how-it-works.md](how-it-works.md#board-controls).

If the bitstream is missing, run `tools/demo.sh build` first (about 45 s). If the Python
environment is missing:

```bash
uv venv host/.venv && VIRTUAL_ENV=host/.venv uv pip install -r host/requirements.txt
```

## Script

### 1. The boundary (1 min)

Show the board, the adapter wires, and the VGA monitor.

> "SC2 simulates the fight. The PC only translates. The FPGA decides which enemy each
> Marine shoots. `SW0` chooses between two exactly specified rules."

Open [protocol.md](protocol.md) at "The rule" and point at the four-line key definition.

### 2. Live game, CLOSEST (2.5 min)

```bash
tools/demo.sh watch          # visible SC2 window at normal speed; Ctrl-C to stop early
```

The game starts with a 3 s countdown (`COUNTDOWN=0` turns it off): the board is already queried,
so the VGA switches to the live layout, but no orders are issued until "GO". Before that the VGA
still shows the last decision of the previous run.

- The terminal prints every decision: Roach HP → the FPGA's target list, round-trip time,
  and FPGA clock cycles.
- On VGA, the banner is cyan. Each Marine has a dimmed line to the Roach it is shooting,
  and the lines fan out across several Roaches.
- `HEX3:0` shows the clock cycles per decision; flip `SW9` up for the debug view
  (snapshot id, `C`/`F`, status, squad states).

### 3. Flip SW0 to FOCUS during the game (2.5 min)

- `LEDR3` lights, `HEX3` (debug view) changes `C` → `F`, and the banner turns orange.
- The lines from Marines in range swing onto the weakest Roach.
- The terminal's policy column changes to `FOCUS`. No software was touched.

> "Same game, same PC code. The only change is one switch on the FPGA."

### 4. Matched comparison (1 min)

Real-time games are not repeatable, so the fair comparison uses fixed seeds in step mode:

```bash
tools/demo.sh compare 5      # headless, ~7 s per game, uses the current SW0
```

Run it once with `SW0` down and once up. Step mode is deterministic, so the board should
reproduce the reference seed for seed: seeds 1–5 score 12 72 37 12 13 (mean 29.2) with CLOSEST
and 37 92 37 47 37 (mean 50.0) with FOCUS. The reference over seeds 1–10 is CLOSEST 32.1 and
FOCUS 62.4 ([results.md](results.md)).

This step produces numbers, not something to watch: the games run headless in a few seconds.
Present the live game (steps 2–3) as the real-time interactive system and this as the
controlled measurement behind it. To show one matched game, run seed 4 with the window
(`host/.venv/bin/python host/sc2_demo.py --port win:COM5 --window --seed 4`): CLOSEST scores 12
and FOCUS 47. It plays far faster than normal speed and looks choppy, because the API client
draws only the stepped frames; slowing it down does not make it smooth.

A real-time pair (`--realtime --seed 4`, `SW0` down then up) is not repeatable and has not been
measured; run it yourselves before showing it.

### 5. Verification, resources, and the dry run (1 min)

Say what the dry run proved: 2,496 frames over the real UART, every byte matching the
independent reference, also in Verilator and Questa. Then point at the Quartus figures in
[results.md](results.md): 20,182 LEs, 5,900 registers, 280 memory bits, 88 embedded
9-bit multiplier elements, 0 PLLs, +3.376 ns setup slack at 50 MHz.

## Pausing with SW8

`SW8` up makes the board finish the current decision, show it on VGA/HEX, and **hold the
reply** until `SW8` goes down. What the host and game do meanwhile follows from the RTL and
`host/sc2_demo.py`, and was observed on the board on November 30 (#15): a 1.2 s and a 2.5 s
pause returned the held reply with no error, and longer pauses produced exactly the timeout,
stale-reply and clean-recovery sequence below (`evidence/board_sw8_pause_*.txt`). Nothing on the
board shows that it is paused except the frozen VGA/HEX, so check SW8 (second switch from the
left) first if the board stops answering:

- **Step mode, pause shorter than `--timeout` (5 s):** the host is still waiting for the
  reply, so the game is frozen too. On release the reply arrives and play continues normally.
- **Step mode, pause longer than `--timeout`:** the host gives up (`LINK ERROR … no orders this
  step`), flushes its input and lets the game advance 8 loops with no new orders, then sends
  the next request. The board is still holding the old reply, so it drops each new frame and
  sets the sticky overrun LED (`LEDR2`, `rtl/frame_rx.sv`). This repeats every 5 s.
- **Real time (`--realtime`):** the game keeps running throughout; Marines keep their last
  orders. After the timeout the same drop-and-retry cycle starts.
- **On release:** the board sends the held reply, which is now stale. The host either reads it
  as the reply to a newer request and rejects it on the snapshot-id check (`bad reply: snap
  …`), or has already flushed it. Either way the following step is clean: recovery needs no
  reset. Hold `KEY0`+`KEY1` for a second afterwards only to clear `LEDR1`/`LEDR2`.

To inspect one decision, pause in step mode for less than 5 s, or run with `--timeout 60`.

## If something fails

| Symptom | Do |
|---|---|
| `check` fails with link errors | Check the three adapter wires and the 3.3 V jumper, then reprogram |
| Everything on HEX is dark | The board was power-cycled: run `tools/demo.sh program` |
| SC2 window never opens | `powershell.exe "Get-Process SC2_x64 \| Stop-Process"`, then retry. Headless still works: `host/.venv/bin/python host/sc2_demo.py --port win:COM5` |
| SC2 window stays black (WSL log warns about hosts) | WSL is in NAT networking mode; `host/sc2fpga/winclient.py` detects this and uses the WSL gateway. If it still hangs, stop `SC2_x64` and retry |
| Board stops replying, VGA frozen | `SW8` is up (pause). Put it down |
| No board at all | `tools/demo.sh model 1` runs the same game with the Python reference. Say clearly that this is the software reference, not the FPGA. |

## Not yet demonstrated

- A measured real-time CLOSEST vs FOCUS comparison (only step mode is measured).

Checked on the board on November 30 (lab walkthrough): `check` 2496/2496 with all switches
down; `SW0` flipped to FOCUS partway through a live `watch` game; seed 4 in step mode with the
visible client scoring 12 (CLOSEST) and 47 (FOCUS), equal to the reference, with loops 0–216
identical line for line between runs.

Checked on the board on November 30 (second session, labelled bitstream): the V2 frame on a
real monitor; the `SW8` pause; `regroup_wins` in real time on the visible client; live
`KEY0`/`KEY1` Marine edits (9 → 16 → 1, board cap respected, 0 link errors,
`evidence/board_keys_game.txt`); a Roach add with `SW2` up; and the both-keys reset clearing
`LEDR1` without generating an edit (`evidence/board_keys_reset_probe.txt`).

Checked on the board on November 30: `hw_check` 2496/2496 with `SW0` up; the `lanchester`
set 1280/1280 with `SW1` up, with `SW3` and with `SW4`; FOCUS games identical to the model;
a corrupted packet lighting `LEDR1` with `01` on `HEX5:4` and the next packet processed.
