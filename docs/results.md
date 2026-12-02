# Measured results — November 8, 2026

| Item | Version |
|---|---|
| Source | this repository at the commit that adds this file |
| Board | DE10-Lite (JTAG id `031050DD`, 10M50DA), USB-Blaster |
| UART adapter | FTDI FT232R USB-UART (`0403:6001`), COM5 |
| Quartus | Prime Lite 25.1std |
| Simulators | Verilator 5.054 and Questa FSE (Quartus 25.1std), same testbench |
| Game clients | SC2 Linux 4.10.0 (Base75689, headless) and Windows Base97563 (window) |
| SC2 API library | burnysc2 7.3.0 |

## Synthesis (Quartus, `quartus/sc2fpga`)

The current demo build is the two-squad Lanchester design from PR #12 with the labelled VGA
display (`rtl/vga_text.sv`), the December 1 VGA view fix (map scaled to 5/8 so the whole arena
clears the banner and bars) and the December 2 squad rules: REGROUP (when both squads regroup,
the smaller walks to the larger, which holds) and FALLBACK (retreat only while in Roach range, hold
once out of it, last stand when cornered; the smaller squad follows the larger one's retreat), and
enemy strength from Roach health (P_E = 4·M·ΣHP/145, which is 4·M² at full health). Compiled December 2, 2026; the full summary is in
[`evidence/sc2fpga-fit-and-timing-dec2-hp.txt`](evidence/sc2fpga-fit-and-timing-dec2-hp.txt). The Dec 2 build
before the health-based P_E was 20,546 LEs, +3.742 ns ([`dec2`](evidence/sc2fpga-fit-and-timing-dec2.txt)); the
December 1 build was 20,255 LEs, +3.471 ns ([`dec1`](evidence/sc2fpga-fit-and-timing-dec1.txt));
the November 30 labelled build 20,182 LEs, +3.376 ns.
**These are the numbers to quote on report page 4.** The unlabelled Nov 30 build
([`evidence/sc2fpga-fit-and-timing.txt`](evidence/sc2fpga-fit-and-timing.txt)) is superseded.

| Resource | Dec 2 (submitted build) | Nov 30 (Lanchester, no labels) | Nov 8 (targeting only) |
|---|---|---|---|
| Logic elements | **20,782 / 49,760 (42 %)** | 18,416 (37 %) | 15,847 (32 %); about 9,200 of these draw the target lines |
| Registers | 5,905 | 5,788 | 4,194 |
| Embedded multiplier 9-bit elements | 96 / 288 | 88 | 68 (4 for distances, 64 for 16 VGA target lines) |
| Memory bits | 280: two register delay chains (`rst_sync`, 198 bits; a VGA pipeline delay, 82 bits) that Quartus packed into M9K shift registers. No data is stored in RAM; the font ROM is logic | 229 | 0 (unit records are held in registers so the VGA renderer can read all 32 in parallel) |
| PLLs | 0 (VGA uses a 25 MHz pixel enable from the 50 MHz clock) | 0 | 0 |
| Pins | 121 / 360 | 121 | 121 |
| Timing at 50 MHz | setup slack **+3.076 ns** (slow 85 °C); worst hold slack +0.101 ns (fast 0 °C); no failing paths | +4.092 ns setup, +0.118 ns hold | +4.283 ns setup, +0.109 ns hold |

No critical warnings in the December 2 compile.

Where the logic goes (Fitter "Resource Utilization by Entity", December 2 build):

| Module | LEs | Registers | 9-bit multipliers |
|---|---|---|---|
| `vga_render` (incl. `vga_text` 697) | 14,025 (67 %) | 1,909 | 64: two 13-bit products per target line × 16 lines |
| `frame_rx` | 2,033 | 1,828: staging + committed copies of 32 unit records | 0 |
| `lanchester_ctrl` | 2,100 | 515 | 28: centroid reciprocal products and the A–B, A–Roach and B–Roach distances (the health-based P_E uses shift-adds, no multiplier) |
| top level (control FSM, display registers, HEX/LED) | 1,060 | 1,005 | 0 |
| `target_select` | 869 | 224 | 4: dx² and dy² |
| `frame_tx` | 404 | 260 | 0 |
| `key_ctrl`, `uart_rx`, `uart_tx`, `vga_timing`, `hex7seg` ×6 | 117, 68, 51, 39, 49 | 81, 35, 24, 20, 0 | 0 |

([`evidence/sc2fpga-vga-labels-fit-and-timing.txt`](evidence/sc2fpga-vga-labels-fit-and-timing.txt)).

## Correctness

Every result below is a byte-for-byte match of the full reply, including cycle count and
checksum, against `host/sc2fpga/reference.py`.

Board columns: November 8 with `SW0` = CLOSEST; November 30 with the current Lanchester
bitstream (18,416 LEs), logs in `docs/evidence/hw_check_*.txt`.

| Set | Verilator and Questa (through the UART pins) | Board over COM5 (`SW0` = CLOSEST) |
|---|---|---|
| Directed (34): ties, empty sets, range boundary, max coordinates, 16×16, all error codes, recovery | 34 / 34 | 34 / 34 (also with `SW0` = FOCUS: the full default check, 2496 / 2496 on Nov 30; 2951 / 2951 on Dec 2 with the new squad rules; 2976 / 2976 with the health-based P_E, `SW1` up, `evidence/hw_check_dec2_hp_strength.txt`) |
| SC2 trace (182): 91 recorded snapshots × 2 policies | 182 / 182 | 182 / 182 |
| Random (1,000): 515 with FOCUS in simulation | 1000 / 1000 | 1000 / 1000 |
| Lanchester (1,760 since the health-based P_E; 1,735 earlier on Dec 2; 1,280 before): V2 two-squad sequences, every switch mode, in-range retreat, safe hold, cornered and backstop last stand, wounded and over-145 HP Roaches, errors and recovery | 1760 / 1760 | Dec 2: 1760 / 1760 with `SW1` up, `SW0` = FOCUS. Nov 30 (old rules): 1280 / 1280 each with `SW1` down, `SW1` up, `SW1`+`SW3` and `SW1`+`SW4` |
| Lanchester keys (8): KEY edits and the both-keys reset (simulation only) | 8 / 8 | n/a |
| `tb_lanchester` (15 directed FSM checks) | pass | n/a |
| Mutation check: one corrupted expected byte | detected | n/a |

The VGA frame period in simulation is 16,800,000 ns, exactly 800 × 525 × 2 clocks
(59.52 Hz). The simulated frames are in `docs/img/`.

## Timing on the link

| Measure | Value |
|---|---|
| FPGA compute | `nF·nE + 2` clocks. 9 Marines × 4 Roaches = 38 clocks = 0.76 µs. Maximum 258 clocks = 5.16 µs |
| Round trip, PC → board → PC, through the PowerShell bridge | median 15.9 ms, p95 19.5 ms, max 34.6 ms (1,216 frames) |
| Real-time game, visible client | 52 decisions in a 28 s game, 0 link errors, median 16.7 ms |

The round trip is dominated by UART bytes (a 9 + 4 frame is 63 bytes, 5.5 ms) and USB and
bridge latency. It is not FPGA compute.

## Gameplay: DefeatRoaches, step mode, 8 loops per decision, seeds 1–10

| Controller | Score per seed (1–10) | Mean |
|---|---|---|
| **Board, SW0 = CLOSEST** | 12 72 37 12 13 12 22 22 72 47 | **32.1** |
| Python reference, CLOSEST (exploration sweep) | 12 72 37 12 13 12 22 22 72 47 | 32.1 |
| **Board, SW0 = FOCUS** (November 30) | 37 92 37 47 37 46 57 82 107 82 | **62.4** |
| Python reference, FOCUS (`--port model`, November 30) | 37 92 37 47 37 46 57 82 107 82 | 62.4 |

The board matched the reference **game for game** under both policies, including game length
and order count. For FOCUS all 1,102 decisions (snapshot, positions and targets) are
identical between board and model, with 0 link errors and a median round trip of 13.9 ms
(`docs/evidence/board_focus_games.jsonl`).

## Regrouping on vs off: scripted scenarios (model and board), December 2, 2026

Squad rules of December 2 (REGROUP: the smaller squad walks to the larger, which holds; FALLBACK:
leave attack range, then hold; last stand when cornered or after the in-range backstop). Same
starts, same seeds, `SW1` the only difference (`tools/compare_regroup.py --port model --seeds 10`;
raw rows in `docs/evidence/regroup_model.jsonl`). **The board (`--port win:COM5 --sw1 1`, `SW0`
up) gave exactly the same 30 `SW1`-on runs**: every wave result, score, length, together-loop and
survivor count identical, 0 link errors, 0 truncated steps, median round trip ≤ 23.3 ms, at most
26 FPGA cycles per decision. The `SW1`-off rows in `docs/evidence/regroup_board.jsonl` are the
November 30 board runs; `SW1` off forces ATTACK, so the rule change does not touch it, and the December 2 model gives the
same 30 off results. The layouts are described in `scenarios/README.md`. Every run stops when the
first wave is decided (`--first-wave-only`). FOCUS, tuned threshold.

| Layout | SW1 | Runs | Waves won | Survivors when together | Survivors at end | Score | Length (loops) | Runs with an off-screen rally point |
|---|---|---|---|---|---|---|---|---|
| `regroup_wins` | on | 10 | 2 | 7.6 (10/10) | 0.3 | 14.1 | 409 | 0 |
| `regroup_wins` | off | 10 | 10 | 7.6 (10/10) | 3.8 | 25.8 | 275 | 0 |
| `both_weak` | on | 10 | 0 | 5.8 (10/10) | 0.0 | -0.4 | 566 | 0 |
| `both_weak` | off | 10 | 0 | 5.6 (10/10) | 0.0 | -1.6 | 165 | 0 |
| `strong_a` | on | 10 | 9 | 6.1 (9/10) | 2.8 | 21.1 | 390 | 0 |
| `strong_a` | off | 10 | 8 | 6.1 (9/10) | 3.0 | 22.2 | 204 | 0 |

**Regrouping did not help on these layouts. On `regroup_wins` it clearly hurt**, with the same
2 of 10 waves as the November 30 controller. The proposal's headline test is "the weak squad
arrives with survivors and the combined force wins the wave". The first half holds: with `SW1` on,
the squads came together before engaging in every run, with 7.6 of 8 Marines on average. The
second half fails: they then lost 8 of 10 waves, against 0 of 10 with `SW1` off.

The cause is still a FALLBACK in the middle of the fight. Seed 2 (`regroup_wins`, decision log
replayed on the model):

1. the joined squads attack with 8 Marines (P_AB 64 against P_E 36);
2. at loop 160 they are down to 5 Marines (P 25 < 36) while the 3 Roaches have lost a third of
   their combined HP (272 of 415 left);
3. squad B falls back toward the arena corner; the Roaches follow, no one shoots for 56 loops;
4. the corner stops the retreat (cornered), so B turns to a **last stand** at loop 216, in a worse
   position, and loses all 5 Marines.

P_E counts Roaches, not their remaining HP, so a half-won fight looks hopeless. With `SW1` off the
same Marines kept shooting and won every time.

- `both_weak` behaves as designed (regroup, fall back, last stand or safe hold) and loses either
  way. In 2 runs (seeds 6 and 9) the squads got out of range and held safely until the map timer
  ended the round (about 1,850 loops), which is the intended safe hold, not a stall.
- `strong_a`: A attacks immediately in both modes, as intended. `SW1` on won one wave more
  (9 vs 8): seed 5 won with the joined squads where plain attack lost. Seed 8 never came together
  and held safely until the timer (1,592 loops).
- Off-screen rally points: none in any of the 30 `SW1`-on runs. Retreat points are clamped to the
  arena, which lies inside the VGA window.

Fix applied the same day: enemy strength from Roach health (next section, with the new results).

<details><summary>Per-run results (model; board identical for <code>SW1</code> on)</summary>

| Layout | Seed | SW1 | Wave | Score | Loops | Together at loop | Survivors together | Survivors end |
|---|---|---|---|---|---|---|---|---|
| `regroup_wins` | 1 | on | lost | 13 | 448 | 24 | 7 | 0 |
| `regroup_wins` | 1 | off | won | 26 | 272 | 24 | 7 | 4 |
| `regroup_wins` | 2 | on | lost | 13 | 448 | 24 | 8 | 0 |
| `regroup_wins` | 2 | off | won | 25 | 280 | 24 | 8 | 3 |
| `regroup_wins` | 3 | on | lost | 13 | 392 | 24 | 8 | 0 |
| `regroup_wins` | 3 | off | won | 26 | 272 | 24 | 8 | 4 |
| `regroup_wins` | 4 | on | lost | 3 | 304 | 24 | 7 | 0 |
| `regroup_wins` | 4 | off | won | 26 | 296 | 24 | 7 | 4 |
| `regroup_wins` | 5 | on | lost | 13 | 440 | 24 | 7 | 0 |
| `regroup_wins` | 5 | off | won | 26 | 272 | 24 | 7 | 4 |
| `regroup_wins` | 6 | on | lost | 13 | 416 | 24 | 8 | 0 |
| `regroup_wins` | 6 | off | won | 26 | 256 | 24 | 8 | 4 |
| `regroup_wins` | 7 | on | lost | 13 | 344 | 24 | 7 | 0 |
| `regroup_wins` | 7 | off | won | 26 | 272 | 24 | 7 | 4 |
| `regroup_wins` | 8 | on | won | 23 | 488 | 24 | 8 | 1 |
| `regroup_wins` | 8 | off | won | 25 | 280 | 24 | 8 | 3 |
| `regroup_wins` | 9 | on | lost | 13 | 416 | 24 | 8 | 0 |
| `regroup_wins` | 9 | off | won | 26 | 272 | 24 | 8 | 4 |
| `regroup_wins` | 10 | on | won | 24 | 392 | 24 | 8 | 2 |
| `regroup_wins` | 10 | off | won | 26 | 280 | 24 | 8 | 4 |
| `both_weak` | 1 | on | lost | -5 | 200 | 24 | 6 | 0 |
| `both_weak` | 1 | off | lost | 6 | 168 | 24 | 6 | 0 |
| `both_weak` | 2 | on | lost | 5 | 272 | 24 | 6 | 0 |
| `both_weak` | 2 | off | lost | -4 | 152 | 24 | 5 | 0 |
| `both_weak` | 3 | on | lost | -5 | 216 | 24 | 6 | 0 |
| `both_weak` | 3 | off | lost | -5 | 176 | 24 | 6 | 0 |
| `both_weak` | 4 | on | lost | -5 | 216 | 24 | 6 | 0 |
| `both_weak` | 4 | off | lost | -5 | 168 | 24 | 6 | 0 |
| `both_weak` | 5 | on | lost | -5 | 216 | 24 | 6 | 0 |
| `both_weak` | 5 | off | lost | -5 | 184 | 24 | 6 | 0 |
| `both_weak` | 6 | on | lost | 8 | 1872 | 24 | 6 | 0 |
| `both_weak` | 6 | off | lost | -5 | 176 | 24 | 6 | 0 |
| `both_weak` | 7 | on | lost | 5 | 400 | 24 | 6 | 0 |
| `both_weak` | 7 | off | lost | 5 | 168 | 24 | 6 | 0 |
| `both_weak` | 8 | on | lost | -5 | 240 | 24 | 6 | 0 |
| `both_weak` | 8 | off | lost | 6 | 168 | 24 | 6 | 0 |
| `both_weak` | 9 | on | lost | 8 | 1840 | 24 | 6 | 0 |
| `both_weak` | 9 | off | lost | -5 | 152 | 24 | 5 | 0 |
| `both_weak` | 10 | on | lost | -5 | 184 | 24 | 4 | 0 |
| `both_weak` | 10 | off | lost | -4 | 136 | 24 | 4 | 0 |
| `strong_a` | 1 | on | won | 27 | 272 | 24 | 6 | 3 |
| `strong_a` | 1 | off | won | 28 | 168 | 16 | 6 | 4 |
| `strong_a` | 2 | on | won | 28 | 224 | 16 | 5 | 3 |
| `strong_a` | 2 | off | won | 28 | 160 | 16 | 5 | 3 |
| `strong_a` | 3 | on | won | 27 | 208 | 24 | 8 | 5 |
| `strong_a` | 3 | off | won | 27 | 208 | 24 | 8 | 5 |
| `strong_a` | 4 | on | won | 27 | 192 | 24 | 8 | 5 |
| `strong_a` | 4 | off | won | 27 | 200 | 24 | 8 | 5 |
| `strong_a` | 5 | on | won | 28 | 272 | 16 | 4 | 2 |
| `strong_a` | 5 | off | lost | 17 | 288 | 16 | 4 | 0 |
| `strong_a` | 6 | on | won | 16 | 328 | 16 | 5 | 1 |
| `strong_a` | 6 | off | won | 17 | 184 | 16 | 5 | 2 |
| `strong_a` | 7 | on | won | 23 | 456 | 16 | 7 | 1 |
| `strong_a` | 7 | off | won | 25 | 248 | 16 | 7 | 3 |
| `strong_a` | 8 | on | lost | 0 | 1592 | – | – | 0 |
| `strong_a` | 8 | off | lost | 18 | 232 | – | – | 0 |
| `strong_a` | 9 | on | won | 27 | 216 | 16 | 8 | 5 |
| `strong_a` | 9 | off | won | 27 | 208 | 16 | 8 | 5 |
| `strong_a` | 10 | on | won | 8 | 144 | 16 | 4 | 3 |
| `strong_a` | 10 | off | won | 8 | 144 | 16 | 4 | 3 |

</details>

## Enemy strength from Roach health: regrouping on vs off, December 2, 2026

The fix for the mid-fight fallback above: P_E now counts the Roaches' health, not just their number.
Lanchester's fighting strength is firepower × hit points, so P_E = 4·M·ΣHP/145 (M Roaches
shooting, times their health in full-Roach units of 145 HP; each HP capped at 145). At full
health this is exactly 4·M², so every opening decision and demo number is unchanged; wounded
Roaches count for less. In hardware it is division-free: q = (ΣHP·113 + 1024) >> 11 (exactly 8·M
at full health, since 145·113 = 8·2048 + 1), then P_E = (M·q + 1) >> 1, with shift-adds and no
extra multiplier (build: 20,782 LEs, +3.076 ns; `hw_check` 2976/2976).

Same layouts, seeds and settings as above. **The board (`--sw1 1`) again gave exactly the same 30
`SW1`-on runs as the model**: 0 link errors, 0 truncated steps, median round trip ≤ 22.6 ms. The
`SW1`-off rows are unchanged (`SW1` off forces ATTACK). Raw rows:
`docs/evidence/regroup_model_hp.jsonl`, `docs/evidence/regroup_board_hp.jsonl`.

| Layout | SW1 | Runs | Waves won | Survivors when together | Survivors at end | Score | Length (loops) | Runs with an off-screen rally point |
|---|---|---|---|---|---|---|---|---|
| `regroup_wins` | on | 10 | 9 | 7.6 (10/10) | 2.2 | 23.2 | 324 | 0 |
| `regroup_wins` | off | 10 | 10 | 7.6 (10/10) | 3.8 | 25.8 | 275 | 0 |
| `both_weak` | on | 10 | 0 | 5.8 (10/10) | 0.0 | -0.4 | 566 | 0 |
| `both_weak` | off | 10 | 0 | 5.6 (10/10) | 0.0 | -1.6 | 165 | 0 |
| `strong_a` | on | 10 | 9 | 6.1 (9/10) | 3.2 | 21.5 | 338 | 0 |
| `strong_a` | off | 10 | 8 | 6.1 (9/10) | 3.0 | 22.2 | 204 | 0 |

- **`regroup_wins`: 2 → 9 of 10 waves won** with `SW1` on. The seed 2 situation above (5 Marines
  against 3 Roaches with 272 HP left) now gives P_E 23 ≤ 25, so the squads keep fighting instead
  of falling back; seed 2 is now won. Plain
  attack (`SW1` off) still wins 10 of 10 with more survivors (3.8 vs 2.2): in this layout the
  squads start only about 6.5 map units apart, so without regrouping they arrive almost together
  anyway, and the regroup walk only costs time. Regrouping no longer hurts much here, but this
  layout cannot show it helping.
- `both_weak`: unchanged, 0 of 10 either way (too weak even combined; the retreat and safe hold
  only delay the loss, two runs held until the map timer).
- `strong_a`: 9 vs 8 waves; A attacks at once in both modes, B joins.

<details><summary>Per-run results (model; board identical for <code>SW1</code> on)</summary>

| Layout | Seed | SW1 | Wave | Score | Loops | Together at loop | Survivors together | Survivors end |
|---|---|---|---|---|---|---|---|---|
| `regroup_wins` | 1 | on | won | 24 | 328 | 24 | 7 | 2 |
| `regroup_wins` | 1 | off | won | 26 | 272 | 24 | 7 | 4 |
| `regroup_wins` | 2 | on | won | 24 | 336 | 24 | 8 | 2 |
| `regroup_wins` | 2 | off | won | 25 | 280 | 24 | 8 | 3 |
| `regroup_wins` | 3 | on | lost | 13 | 392 | 24 | 8 | 0 |
| `regroup_wins` | 3 | off | won | 26 | 272 | 24 | 8 | 4 |
| `regroup_wins` | 4 | on | won | 24 | 344 | 24 | 7 | 2 |
| `regroup_wins` | 4 | off | won | 26 | 296 | 24 | 7 | 4 |
| `regroup_wins` | 5 | on | won | 24 | 320 | 24 | 7 | 2 |
| `regroup_wins` | 5 | off | won | 26 | 272 | 24 | 7 | 4 |
| `regroup_wins` | 6 | on | won | 26 | 288 | 24 | 8 | 4 |
| `regroup_wins` | 6 | off | won | 26 | 256 | 24 | 8 | 4 |
| `regroup_wins` | 7 | on | won | 24 | 344 | 24 | 7 | 2 |
| `regroup_wins` | 7 | off | won | 26 | 272 | 24 | 7 | 4 |
| `regroup_wins` | 8 | on | won | 25 | 280 | 24 | 8 | 3 |
| `regroup_wins` | 8 | off | won | 25 | 280 | 24 | 8 | 3 |
| `regroup_wins` | 9 | on | won | 23 | 312 | 24 | 8 | 2 |
| `regroup_wins` | 9 | off | won | 26 | 272 | 24 | 8 | 4 |
| `regroup_wins` | 10 | on | won | 25 | 296 | 24 | 8 | 3 |
| `regroup_wins` | 10 | off | won | 26 | 280 | 24 | 8 | 4 |
| `both_weak` | 1 | on | lost | -5 | 200 | 24 | 6 | 0 |
| `both_weak` | 1 | off | lost | 6 | 168 | 24 | 6 | 0 |
| `both_weak` | 2 | on | lost | 5 | 272 | 24 | 6 | 0 |
| `both_weak` | 2 | off | lost | -4 | 152 | 24 | 5 | 0 |
| `both_weak` | 3 | on | lost | -5 | 216 | 24 | 6 | 0 |
| `both_weak` | 3 | off | lost | -5 | 176 | 24 | 6 | 0 |
| `both_weak` | 4 | on | lost | -5 | 216 | 24 | 6 | 0 |
| `both_weak` | 4 | off | lost | -5 | 168 | 24 | 6 | 0 |
| `both_weak` | 5 | on | lost | -5 | 216 | 24 | 6 | 0 |
| `both_weak` | 5 | off | lost | -5 | 184 | 24 | 6 | 0 |
| `both_weak` | 6 | on | lost | 8 | 1872 | 24 | 6 | 0 |
| `both_weak` | 6 | off | lost | -5 | 176 | 24 | 6 | 0 |
| `both_weak` | 7 | on | lost | 5 | 400 | 24 | 6 | 0 |
| `both_weak` | 7 | off | lost | 5 | 168 | 24 | 6 | 0 |
| `both_weak` | 8 | on | lost | -5 | 240 | 24 | 6 | 0 |
| `both_weak` | 8 | off | lost | 6 | 168 | 24 | 6 | 0 |
| `both_weak` | 9 | on | lost | 8 | 1840 | 24 | 6 | 0 |
| `both_weak` | 9 | off | lost | -5 | 152 | 24 | 5 | 0 |
| `both_weak` | 10 | on | lost | -5 | 184 | 24 | 4 | 0 |
| `both_weak` | 10 | off | lost | -4 | 136 | 24 | 4 | 0 |
| `strong_a` | 1 | on | won | 28 | 160 | 24 | 6 | 4 |
| `strong_a` | 1 | off | won | 28 | 168 | 16 | 6 | 4 |
| `strong_a` | 2 | on | won | 28 | 160 | 16 | 5 | 3 |
| `strong_a` | 2 | off | won | 28 | 160 | 16 | 5 | 3 |
| `strong_a` | 3 | on | won | 27 | 208 | 24 | 8 | 5 |
| `strong_a` | 3 | off | won | 27 | 208 | 24 | 8 | 5 |
| `strong_a` | 4 | on | won | 27 | 192 | 24 | 8 | 5 |
| `strong_a` | 4 | off | won | 27 | 200 | 24 | 8 | 5 |
| `strong_a` | 5 | on | won | 28 | 272 | 16 | 4 | 2 |
| `strong_a` | 5 | off | lost | 17 | 288 | 16 | 4 | 0 |
| `strong_a` | 6 | on | won | 17 | 192 | 16 | 5 | 2 |
| `strong_a` | 6 | off | won | 17 | 184 | 16 | 5 | 2 |
| `strong_a` | 7 | on | won | 25 | 240 | 16 | 7 | 3 |
| `strong_a` | 7 | off | won | 25 | 248 | 16 | 7 | 3 |
| `strong_a` | 8 | on | lost | 0 | 1592 | – | – | 0 |
| `strong_a` | 8 | off | lost | 18 | 232 | – | – | 0 |
| `strong_a` | 9 | on | won | 27 | 216 | 16 | 8 | 5 |
| `strong_a` | 9 | off | won | 27 | 208 | 16 | 8 | 5 |
| `strong_a` | 10 | on | won | 8 | 144 | 16 | 4 | 3 |
| `strong_a` | 10 | off | won | 8 | 144 | 16 | 4 | 3 |

</details>

## Lanchester calibration: is K_ROACH = 4 right? November 30, 2026

N Marines fought M Roaches for N = 1–16, M = 1–8 and seeds 1–3: 384 fights
(`tools/lanchester_sweep.py`; raw rows in `docs/evidence/lanchester_sweep.jsonl`).

- **Setup:** the fights ran on Flat64 against a passive second player, with the groups 12 map
  units apart and the Marines using the reference FOCUS policy. DefeatRoaches can't be used,
  because its triggers fire as soon as more units are involved than the map spawned.
- **Outcomes:** every fight ended with one side wiped out, so there were no draws. The three seeds
  disagreed on only 2 of the 128 (N, M) pairs.

The board's rule is "attack when N² ≥ K·M²" with K = 4.

| K | Prediction correct |
|---|---|
| 4 (RTL, `>=`) | 92.4 % |
| 4 with a strict `>` (ties count as a loss) | 98.7 % |
| 4.4 (unit stats) | 98.7 % |
| 4.5 | 98.7 % |
| 4.60–4.65 (best fit) | 99.5 % |

| M Roaches | P_E = 4M^2 | Marines needed by K=4 (N >= 2M) | Observed crossover N | K consistent with crossover ((N-1)^2/M^2, N^2/M^2] | Marine wins by N (of 3 seeds) |
|---|---|---|---|---|---|
| 1 | 4 | 2 | 3 | (4.00, 9.00] | 1:0 2:0 3:3 4:3 5:3 6:3 7:3 8:3 9:3 10:3 11:3 12:3 13:3 14:3 15:3 16:3 |
| 2 | 16 | 4 | 5 | (4.00, 6.25] | 1:0 2:0 3:0 4:0 5:3 6:3 7:3 8:3 9:3 10:3 11:3 12:3 13:3 14:3 15:3 16:3 |
| 3 | 36 | 6 | 7 | (4.00, 5.44] | 1:0 2:0 3:0 4:0 5:0 6:0 7:3 8:3 9:3 10:3 11:3 12:3 13:3 14:3 15:3 16:3 |
| 4 | 64 | 8 | 9 | (4.00, 5.06] | 1:0 2:0 3:0 4:0 5:0 6:0 7:0 8:0 9:3 10:3 11:3 12:3 13:3 14:3 15:3 16:3 |
| 5 | 100 | 10 | 11 | (4.00, 4.84] | 1:0 2:0 3:0 4:0 5:0 6:0 7:0 8:0 9:0 10:0 11:2 12:3 13:3 14:3 15:3 16:3 |
| 6 | 144 | 12 | 13 | (4.00, 4.69] | 1:0 2:0 3:0 4:0 5:0 6:0 7:0 8:0 9:0 10:0 11:0 12:0 13:2 14:3 15:3 16:3 |
| 7 | 196 | 14 | 16 | (4.59, 5.22] | 1:0 2:0 3:0 4:0 5:0 6:0 7:0 8:0 9:0 10:0 11:0 12:0 13:0 14:0 15:0 16:3 |
| 8 | 256 | 16 | >16 | – | 1:0 2:0 3:0 4:0 5:0 6:0 7:0 8:0 9:0 10:0 11:0 12:0 13:0 14:0 15:0 16:0 |

The square law holds well, and for every M the crossover sits just above N = 2M. **At exactly
N = 2M the Marines lost every time**: all 8 values of M, all 3 seeds. That is exactly where the
`>=` comparison calls the fight a win. The tie accounts for all of K = 4's misses except
(11, 5), (13, 6) and (15, 7), where one seed of three was lost and the true constant (~4.6) shows.
K = 4 is therefore slightly optimistic for the Marines.

Two ways to correct it, both RTL changes left for after the demo (each needs new vectors, a
rebuild and a board check):

- compare with `>` instead of `>=` (one operator, 98.7 %);
- K = 4.5 as `(M² << 2) + (M² >> 1)` (shift-and-add, no multiplier, 98.7 %).

The 8-unit hysteresis margin already applies when re-entering ATTACK. In practice, then, the
board only misjudges the exact tie while it is already attacking.

## Known warnings and limits

- Quartus warnings are expected ones: the input-only UART RX pin, permanently enabled
  UART TX, unused `SW7..5`, decimal-point segments tied off, and a LogicLock licence
  notice. There are no critical warnings and no latches.
- Questa FSE needs the free Questa Starter licence generated for this PC's network adapter
  (fixed-node). Point the Windows user variable `SALT_LICENSE_SERVER` at the licence file.
  A licence made for an adapter the PC no longer has fails at checkout.
- `sc2_demo.py` caps snapshots at 16 units per side. DefeatRoaches never exceeded 10 Marines
  or 4 Roaches, and any capping is counted in `truncated_steps`.
