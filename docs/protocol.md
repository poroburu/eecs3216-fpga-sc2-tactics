# Host ↔ FPGA contract

This contract is for `quartus/sc2fpga/sc2fpga.qpf` and `host/sc2fpga/`.
Sections up to [Errors](#errors) describe V1 (targeting only). The two-squad Lanchester
extension (PR #12) adds V2 frames, described in [V2: two squads](#v2-two-squads-lanchester).

This is the whole specification of what the FPGA computes. Three files implement it
independently:

- `rtl/` is the hardware.
- `host/sc2fpga/reference.py` is the software reference used to check the hardware.
- `host/sc2fpga/protocol.py` is the encoder/decoder.

## Link

UART at 115200 baud, 8-N-1, LSB first.

| Signal | DE10-Lite pin | Adapter |
|---|---|---|
| FPGA RX | `GPIO[0]` = PIN_V10 (header pin 1) | FT232R TXD |
| FPGA TX | `GPIO[1]` = PIN_W10 (header pin 2) | FT232R RXD |
| Ground | header pin 12 (or 30) | GND |

See [UART bring-up](../archive/uart-diagnostic/docs/uart-bringup.md) for wire colours, the full JP1 map and
the 5 V/3.3 V pins to avoid.

The pins were found on November 8, 2026 with `archive/bringup/pinfind`, a safe pin-discovery
bitstream. The adapter is COM5 on Windows.

The PC sends one request and waits for one reply. The board never transmits on its own.

## Request frame (PC → FPGA)

| Bytes | Field | Rule |
|---|---|---|
| 1 | `A5` | sync |
| 1 | `snap` | snapshot id, echoed in the reply |
| 1 | `nF` | friendly count, 0–16 |
| 1 | `nE` | enemy count, 0–16 |
| 2 | `reach2` | big-endian, squared attack reach in Q.4 units² |
| 4·nF | `x_hi x_lo y_hi y_lo` | friendly positions |
| 5·nE | `x_hi x_lo y_hi y_lo hp` | enemy positions and HP (0–255) |
| 1 | `chk` | 8-bit sum of every byte after `A5` and before `chk` |

Coordinates are unsigned **Q7.4**: 1 LSB = 1/16 map unit, valid range 0–2047. The
largest frame (16 + 16 units) is 151 bytes, which takes 13.1 ms at 115200 baud.

## Reply frame (FPGA → PC)

| Bytes | Field |
|---|---|
| 1 | `5A` sync |
| 1 | `snap` (copied from the request) |
| 1 | `status` (see below) |
| 1 | `policy` used: 0 = CLOSEST, 1 = FOCUS (this is `SW0`) |
| 1 | `n` (= `nF` on success, 0 on error) |
| n | `target[i]`: enemy index 0..nE−1 for friendly unit i, or `FF` = none |
| 2 | `cycles` (big-endian) |
| 1 | `chk` (8-bit sum of every byte after `5A`) |

`cycles` is the number of 50 MHz clocks the datapath took. It is exactly
`nF·nE + 2`, or 1 if either count is 0. The maximum is 258 clocks (5.16 µs).

## The rule

For every friendly unit `i`, the target is the enemy `j` with the smallest key:

```
d2 = (x_i − x_j)² + (y_i − y_j)²          exact integer, no rounding
in = d2 ≤ reach2

CLOSEST (SW0 = 0): key = (d2, j)
FOCUS   (SW0 = 1): key = (0, hp_j, d2, j)   if in range
                   key = (1, 0,    d2, j)   if out of range
```

Keys compare left to right. So FOCUS means:

1. Prefer any enemy in range over any enemy out of range.
2. Among in-range enemies, take the lowest HP.
3. If HP ties, take the nearest.
4. If distance also ties, take the lowest index.

If nothing is in range, FOCUS falls back to the nearest enemy. With `nE = 0`, every
target is `FF`. Because the index is the last field, every input has exactly one
correct answer.

## Errors

| Status | HEX2 | Name | When |
|---|---|---|---|
| 0 | `0` | OK | |
| 1 | `1` | BAD_CHECKSUM | `chk` does not match |
| 2 | `2` | BAD_COUNT | `nF` or `nE` > 16 (reply sent as soon as that byte arrives) |
| 3 | `3` | TIMEOUT | more than 10 ms gap between bytes inside a frame |
| 4 | `4` | BAD_RANGE | a coordinate high byte > 7, which means a value > 2047 (checksum must be good) |

Error rules:

- An error reply carries the `snap` received so far (0 if none) and `n = 0`.
- A frame is copied into the working registers only after its checksum and fields pass.
  A bad frame never changes the result shown on HEX or VGA.
- After an error the parser hunts for the next `A5` (or `A6`). The host waits about 30 ms and
  flushes its input before sending again.
- A frame that completes while the FPGA is still computing, replying or paused (`SW8`) is
  dropped, and the sticky overrun LED (`LEDR2` since PR #12) lights. The host does this only
  after a pause outlasts its `--timeout` ([details](../archive/planning/demo-runbook.md#pausing-with-sw8)).

## V2: two squads (Lanchester)

Same link, checksum and error codes; the sync byte selects the version. Field-by-field
encoders are in `host/sc2fpga/protocol.py`, the FSM in `rtl/lanchester_ctrl.sv` and its
reference in `reference.py` (`LanchesterState`).

```
Request : A6 | snap | nF | nE | reach2_hi | reach2_lo | nF x {x_hi,x_lo,y_hi,y_lo,squad}
             | nE x {x_hi,x_lo,y_hi,y_lo,hp} | chk                      squad: 0 = A, 1 = B
Reply   : 5B | snap | status | flags | n | n x target | meta | rally_a(4) | rally_b(4)
             | p_a(2) | p_b(2) | p_ab(2) | p_e(2) | cycles(2) | chk     (25 + n bytes)
  flags = {last_b, last_a, ev_op, ev_unit, reckless, cautious, regroup_en, policy}
          bits 7:4 are 0 in error replies, and the 17 bytes from meta to p_e are 0
  meta  = {ev_cnt[2:0], together, state_b[1:0], state_a[1:0]}   state: 0 ATTACK, 1 REGROUP, 2 FALLBACK, 3 HOLD
  ev_*  = KEY edits since the previous V2 OK reply: ev_unit 0 Marine / 1 Roach,
          ev_op 0 add / 1 remove, ev_cnt 0 = none, else 1..7 presses (one kind at a time)
  rally = REGROUP: the other squad's centroid (if both regroup, the larger squad gets its own
          centroid and holds; equal sizes: B holds); FALLBACK: the retreat point (in Roach
          range); HOLD: the squad's own centroid (out of range); a follower gets its leader's
```

Per squad, with N its Marines, M the Roaches, P = N², P_AB = (N_A + N_B)², and
P_E = 4·M·ΣHP/145 with each Roach's HP capped at 145 (= 4·M² at full health). Division-free in
hardware: q = (ΣHP·113 + 1024) >> 11 (exactly 8·M at full health, since 145·113 = 8·2048 + 1), then
P_E = (M·q + 1) >> 1:

- threshold P_T = P_E (tuned), 2·P_E (`SW3` cautious) or P_E/2 (`SW4` reckless);
- `together` when both squads exist and their centroids are within 5 map units;
- ATTACK if the strength in use (P_AB when together, else the squad's own P) is at least
  P_T, plus 8 when the squad is not already attacking (hysteresis);
- otherwise REGROUP if apart and the other squad exists (if both regroup, the smaller walks to
  the larger, which holds), else too weak: FALLBACK if in Roach range, HOLD if out of it;
- FALLBACK (centroid within 8 map units of the Roach centroid): retreat. The retreat point is
  6 map units further away in x and y (recomputed every decision), clamped to the arena
  (x 23.5–41.5, y 21.5–33.5). Once out of range the squad enters HOLD;
- HOLD (out of range: the Roaches are leashed): hold position at the squad's centroid, safely,
  however long, waiting for reinforcements; back to FALLBACK if the Roaches come within range.
  If both squads are too weak, the smaller follows the larger (equal sizes: B leads), and the
  leader's position decides FALLBACK or HOLD for both;
- last stand (ATTACK with `last` set) when the squad is still in range and the clamped retreat
  point is within 1 map unit of it on both axes (cornered, nowhere further to go), or after 56
  decisions in a row retreating in range as a backstop. It is kept until a new wave (more
  Roaches than the previous frame) or reinforcements for that squad;
- `SW1` down, no Roaches, or an empty squad: ATTACK. A frame with no Roaches also clears
  the FSM, which is why the host sends one at the start of every two-squad episode.
