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
one walks to the other, which holds: the one in Roach range, otherwise the smaller), FALLBACK
(retreat only while in Roach range, last stand when cornered; the smaller squad follows the larger
one's retreat), HOLD (out of range and too weak, or in reserve while the other squad wins alone),
and enemy strength from Roach health (P_E = 4·M·ΣHP/145, which is 4·M² at full health). Compiled
December 2, 2026: 20,794 LEs, +3.004 ns setup / +0.113 ns hold slack, `hw_check` 2996/2996 (read from the console; that run's log was not saved, so rerun
`tools/demo.sh check --log docs/evidence/hw_check_submitted.txt` to keep one, see [reproduce.md](reproduce.md)); the
full summary is in
[`evidence/sc2fpga-fit-and-timing-dec2-reserve.txt`](evidence/sc2fpga-fit-and-timing-dec2-reserve.txt).
Earlier Dec 2 builds: separate HOLD state 20,764 LEs, +3.848 ns
([`dec2-hold`](evidence/sc2fpga-fit-and-timing-dec2-hold.txt)); health-based P_E
([`dec2-hp`](evidence/sc2fpga-fit-and-timing-dec2-hp.txt)); before it 20,546 LEs, +3.742 ns ([`dec2`](evidence/sc2fpga-fit-and-timing-dec2.txt)); the
December 1 build was 20,255 LEs, +3.471 ns ([`dec1`](evidence/sc2fpga-fit-and-timing-dec1.txt));
the November 30 labelled build 20,182 LEs, +3.376 ns.
Rebuilt from source on December 4 with `tools/qbuild.sh` (same numbers, bit for bit in the
summary): [`evidence/table1-rebuild-dec4.txt`](evidence/table1-rebuild-dec4.txt).
**These are the numbers to quote on report page 4.** The unlabelled Nov 30 build
([`evidence/sc2fpga-fit-and-timing.txt`](evidence/sc2fpga-fit-and-timing.txt)) is superseded.

| Resource | Dec 2 (submitted build) | Nov 30 (Lanchester, no labels) | Nov 8 (targeting only) |
|---|---|---|---|
| Logic elements | **20,794 / 49,760 (42 %)** | 18,416 (37 %) | 15,847 (32 %); about 9,200 of these draw the target lines |
| Registers | 5,905 | 5,788 | 4,194 |
| Embedded multiplier 9-bit elements | 96 / 288 | 88 | 68 (4 for distances, 64 for 16 VGA target lines) |
| Memory bits | 280: two register delay chains (`rst_sync`, 198 bits; a VGA pipeline delay, 82 bits) that Quartus packed into M9K shift registers. No data is stored in RAM; the font ROM is logic | 229 | 0 (unit records are held in registers so the VGA renderer can read all 32 in parallel) |
| PLLs | 0 (VGA uses a 25 MHz pixel enable from the 50 MHz clock) | 0 | 0 |
| Pins | 121 / 360 | 121 | 121 |
| Timing at 50 MHz | setup slack **+3.004 ns** (slow 85 °C); worst hold slack +0.113 ns (fast 0 °C); no failing paths | +4.092 ns setup, +0.118 ns hold | +4.283 ns setup, +0.109 ns hold |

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
| Lanchester (1,780 since the reserve rule; 1,760 with the health-based P_E; 1,735 earlier on Dec 2; 1,280 before): V2 two-squad sequences, every switch mode, in-range retreat, safe hold, reserve hold, in-range squad walks back, cornered and backstop last stand, wounded and over-145 HP Roaches, errors and recovery | 1780 / 1780 | Dec 2: 1780 / 1780 with `SW1` up, `SW0` = FOCUS. Nov 30 (old rules): 1280 / 1280 each with `SW1` down, `SW1` up, `SW1`+`SW3` and `SW1`+`SW4` |
| Lanchester keys (8): KEY edits and the both-keys reset (simulation only) | 8 / 8 | n/a |
| `tb_lanchester` (19 directed FSM checks) | pass | n/a |
| Mutation check: one corrupted expected byte | detected | n/a |

The VGA frame period in simulation is 16,800,000 ns, exactly 800 × 525 × 2 clocks
(59.52 Hz). The simulated frames are in `docs/img/`.

## Timing on the link

| Measure | Value |
|---|---|
| FPGA compute | `nF·nE + 2` clocks. 9 Marines × 4 Roaches = 38 clocks = 0.76 µs. Maximum 258 clocks = 5.16 µs |
| Round trip, PC → board → PC, through the PowerShell bridge, V2 frames (Dec 2, health-based P_E build, the last logged `hw_check`) | median 17.1 ms, p95 31.4 ms, max 70.8 ms (2,976 frames, `evidence/hw_check_dec2_hp_strength.txt`) |
| Same, V1 frames (November 8, targeting-only build) | median 15.9 ms, p95 19.5 ms, max 34.6 ms (1,216 frames) |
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

## What SW1 is for, tested: six layouts with predictions written first, December 2, 2026

SW1's intent is to avoid fighting piecemeal: a squad too weak alone joins the other before engaging
(REGROUP); when even together they are too weak, they leave Roach range and hold safely (FALLBACK)
until reinforcements make them strong enough. Three new layouts were added to test this, and the
predictions for all six were written down and committed (`scenarios/README.md`, commit `c1de64c`)
before any run. Settings as above (FOCUS, tuned threshold, seeds 1–10, first wave only). New
measures: **held** (the map timer ended the round with Marines holding safely; these runs were
counted as lost before), Marines lost before both squads were in contact, decisions with exactly
one squad in contact (a Marine within attack reach of a living Roach), Roaches killed and HP dealt.

**Board:** all 60 `SW1`-on runs identical to the model, run for run (0 link errors, 0 truncated
steps, median round trip ≤ 24.4 ms, every run clean): `docs/evidence/sw1_board.jsonl`. `SW1`-off
rows are from the model (`docs/evidence/sw1_model.jsonl`); `SW1` off forces ATTACK, and on November
30 the board matched the model for all 30 off runs.

| Layout | SW1 | Runs | Won / held / lost | Survivors when together | Survivors at end | Marines lost before both squads in contact | Decisions with one squad fighting alone | Roaches killed | Roach HP dealt | Score | Length (loops) | Off-screen rally point |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `regroup_wins` | on | 10 | 9/0/1 | 7.6 (10/10) | 2.2 | 1.0 (10/10) | 5.1 | 2.9 | 413 | 23.2 | 324 | 0 |
| `regroup_wins` | off | 10 | 10/0/0 | 7.6 (10/10) | 3.8 | 1.0 (10/10) | 5.0 | 3.0 | 426 | 25.8 | 275 | 0 |
| `both_weak` | on | 10 | 0/2/8 | 5.8 (10/10) | 0.8 | 1.1 (10/10) | 8.7 | 0.4 | 142 | -0.4 | 566 | 0 |
| `both_weak` | off | 10 | 0/0/10 | 5.6 (10/10) | 0.0 | 1.6 (10/10) | 5.1 | 0.3 | 159 | -1.6 | 165 | 0 |
| `strong_a` | on | 10 | 9/1/0 | 6.1 (9/10) | 3.5 | 0.6 (9/10) | 4.1 | 2.7 | 239 | 21.5 | 338 | 0 |
| `strong_a` | off | 10 | 8/0/2 | 6.1 (9/10) | 3.0 | 0.7 (9/10) | 4.0 | 2.8 | 247 | 22.2 | 204 | 0 |
| `regroup_wide` | on | 10 | 9/0/1 | 7.6 (10/10) | 2.4 | 1.0 (10/10) | 6.8 | 2.9 | 409 | 23.2 | 346 | 0 |
| `regroup_wide` | off | 10 | 9/0/1 | 7.0 (10/10) | 2.3 | 1.2 (10/10) | 7.1 | 2.9 | 411 | 23.4 | 338 | 0 |
| `regroup_wide_4` | on | 10 | 0/1/9 | 6.6 (10/10) | 0.5 | 1.2 (9/10) | 9.5 | 0.9 | 215 | 3.4 | 481 | 0 |
| `regroup_wide_4` | off | 10 | 0/0/10 | 6.3 (10/10) | 0.0 | 1.3 (10/10) | 7.6 | 1.8 | 319 | 12.0 | 337 | 0 |
| `safe_hold` | on | 10 | 7/0/3 | 6.0 (10/10) | 2.0 | 0.0 (10/10) | 1.6 | 3.6 | 558 | 30.2 | 621 | 0 |
| `safe_hold` | off | 10 | 0/0/10 | 6.0 (10/10) | 0.0 | 0.1 (10/10) | 3.0 | 0.9 | 215 | 4.5 | 206 | 0 |

Against the predictions:

- **`safe_hold`: prediction met.** With `SW1` on the squads regrouped, fell back out of range and
  held without losing a Marine until the reinforcement (+3 Marines at loop 240, the same in both
  settings), then attacked with 9 and **won 7 of 10**. With `SW1` off all 6 charged 4 Roaches and
  were wiped out by about loop 200 (**0 of 10**), before help arrived. This is the clearest
  evidence for SW1: not fighting a battle you can't win yet.
- **`regroup_wide` (3 + 5, 9 units apart): prediction not met.** No meaningful difference: 9 of 10
  waves either way, 6.8 vs 7.1 decisions with one squad alone, 1.0 vs 1.2 Marines lost before both
  were in contact.
- **`regroup_wide_4` (3 + 4): prediction not met.** Both settings lose (0 of 10 won; one `SW1`-on
  run held until the timer). With `SW1` on the squads killed fewer Roaches (0.9 vs 1.8): 7 Marines
  (49 vs 36) have little margin, so after a casualty or two P_AB drops below the still-healthy
  Roaches' P_E and they fall back mid-fight, ending in a last stand (every lost `SW1`-on run).
- Controls: `regroup_wins` 9 vs 10 won, `both_weak` 0 won either way (`SW1` on: 2 held), `strong_a`
  9 (+1 held) vs 8.

**Why regrouping across a gap did not help (seed 1 decision log):** Squad A starts at 6 map units,
inside the Roaches' notice, so they follow it as it walks back to B (Roach centroid x 27.2 → 32.5
between loops 80 and 120). The squads do meet, but the Roaches arrive with them and A, in front,
takes the first hits. A's first contact is at loop 8 and B's at loop 64–72 in both settings. A
regroup only avoids piecemeal fighting if the weak squad can move before the enemy engages it,
which these layouts (built on the map's own spawn, Roaches near the Marines) do not allow.

<details><summary>Per-run results (model; board identical for <code>SW1</code> on)</summary>

| Layout | Seed | SW1 | Wave | Score | Loops | Together at loop | Survivors together | Survivors end | Contact A / B (loop) | Lost before both | Alone decisions | Roaches killed | States seen |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `regroup_wins` | 1 | on | won | 24 | 328 | 24 | 7 | 2 | 8 / 48 | 1 | 5 | 3 | ATTACK, REGROUP |
| `regroup_wins` | 1 | off | won | 26 | 272 | 24 | 7 | 4 | 8 / 48 | 1 | 5 | 3 | ATTACK |
| `regroup_wins` | 2 | on | won | 24 | 336 | 24 | 8 | 2 | 8 / 48 | 1 | 5 | 3 | ATTACK, REGROUP |
| `regroup_wins` | 2 | off | won | 25 | 280 | 24 | 8 | 3 | 8 / 48 | 1 | 5 | 3 | ATTACK |
| `regroup_wins` | 3 | on | lost | 13 | 392 | 24 | 8 | 0 | 8 / 48 | 1 | 5 | 2 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `regroup_wins` | 3 | off | won | 26 | 272 | 24 | 8 | 4 | 8 / 48 | 1 | 5 | 3 | ATTACK |
| `regroup_wins` | 4 | on | won | 24 | 344 | 24 | 7 | 2 | 8 / 48 | 1 | 5 | 3 | ATTACK, REGROUP |
| `regroup_wins` | 4 | off | won | 26 | 296 | 24 | 7 | 4 | 8 / 48 | 1 | 5 | 3 | ATTACK |
| `regroup_wins` | 5 | on | won | 24 | 320 | 24 | 7 | 2 | 8 / 48 | 1 | 5 | 3 | ATTACK, REGROUP |
| `regroup_wins` | 5 | off | won | 26 | 272 | 24 | 7 | 4 | 8 / 48 | 1 | 5 | 3 | ATTACK |
| `regroup_wins` | 6 | on | won | 26 | 288 | 24 | 8 | 4 | 8 / 56 | 1 | 6 | 3 | ATTACK, REGROUP |
| `regroup_wins` | 6 | off | won | 26 | 256 | 24 | 8 | 4 | 8 / 48 | 1 | 5 | 3 | ATTACK |
| `regroup_wins` | 7 | on | won | 24 | 344 | 24 | 7 | 2 | 8 / 48 | 1 | 5 | 3 | ATTACK, REGROUP |
| `regroup_wins` | 7 | off | won | 26 | 272 | 24 | 7 | 4 | 8 / 48 | 1 | 5 | 3 | ATTACK |
| `regroup_wins` | 8 | on | won | 25 | 280 | 24 | 8 | 3 | 8 / 48 | 1 | 5 | 3 | ATTACK, REGROUP |
| `regroup_wins` | 8 | off | won | 25 | 280 | 24 | 8 | 3 | 8 / 48 | 1 | 5 | 3 | ATTACK |
| `regroup_wins` | 9 | on | won | 23 | 312 | 24 | 8 | 2 | 8 / 48 | 1 | 5 | 3 | ATTACK, REGROUP |
| `regroup_wins` | 9 | off | won | 26 | 272 | 24 | 8 | 4 | 8 / 48 | 1 | 5 | 3 | ATTACK |
| `regroup_wins` | 10 | on | won | 25 | 296 | 24 | 8 | 3 | 8 / 48 | 1 | 5 | 3 | ATTACK, REGROUP |
| `regroup_wins` | 10 | off | won | 26 | 280 | 24 | 8 | 4 | 8 / 48 | 1 | 5 | 3 | ATTACK |
| `both_weak` | 1 | on | lost | -5 | 200 | 24 | 6 | 0 | 8 / 88 | 1 | 8 | 0 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `both_weak` | 1 | off | lost | 6 | 168 | 24 | 6 | 0 | 8 / 56 | 2 | 6 | 1 | ATTACK |
| `both_weak` | 2 | on | lost | 5 | 272 | 24 | 6 | 0 | 8 / 104 | 1 | 11 | 1 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `both_weak` | 2 | off | lost | -4 | 152 | 24 | 5 | 0 | 8 / 48 | 2 | 5 | 0 | ATTACK |
| `both_weak` | 3 | on | lost | -5 | 216 | 24 | 6 | 0 | 8 / 104 | 0 | 8 | 0 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `both_weak` | 3 | off | lost | -5 | 176 | 24 | 6 | 0 | 8 / 48 | 1 | 5 | 0 | ATTACK |
| `both_weak` | 4 | on | lost | -5 | 216 | 24 | 6 | 0 | 8 / 64 | 1 | 7 | 0 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `both_weak` | 4 | off | lost | -5 | 168 | 24 | 6 | 0 | 8 / 48 | 1 | 5 | 0 | ATTACK |
| `both_weak` | 5 | on | lost | -5 | 216 | 24 | 6 | 0 | 8 / 88 | 1 | 10 | 0 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `both_weak` | 5 | off | lost | -5 | 184 | 24 | 6 | 0 | 8 / 48 | 0 | 5 | 0 | ATTACK |
| `both_weak` | 6 | on | held | 8 | 1872 | 24 | 6 | 4 | 8 / 80 | 1 | 9 | 1 | FALLBACK, REGROUP |
| `both_weak` | 6 | off | lost | -5 | 176 | 24 | 6 | 0 | 8 / 48 | 2 | 5 | 0 | ATTACK |
| `both_weak` | 7 | on | lost | 5 | 400 | 24 | 6 | 0 | 8 / 72 | 1 | 8 | 1 | ATTACK, FALLBACK, REGROUP |
| `both_weak` | 7 | off | lost | 5 | 168 | 24 | 6 | 0 | 8 / 48 | 2 | 5 | 1 | ATTACK |
| `both_weak` | 8 | on | lost | -5 | 240 | 24 | 6 | 0 | 8 / 104 | 2 | 10 | 0 | ATTACK, FALLBACK, REGROUP |
| `both_weak` | 8 | off | lost | 6 | 168 | 24 | 6 | 0 | 8 / 48 | 2 | 5 | 1 | ATTACK |
| `both_weak` | 9 | on | held | 8 | 1840 | 24 | 6 | 4 | 8 / 96 | 1 | 9 | 1 | FALLBACK, REGROUP |
| `both_weak` | 9 | off | lost | -5 | 152 | 24 | 5 | 0 | 8 / 48 | 1 | 5 | 0 | ATTACK |
| `both_weak` | 10 | on | lost | -5 | 184 | 24 | 4 | 0 | 8 / 56 | 2 | 7 | 0 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `both_weak` | 10 | off | lost | -4 | 136 | 24 | 4 | 0 | 8 / 48 | 3 | 5 | 0 | ATTACK |
| `strong_a` | 1 | on | won | 28 | 160 | 24 | 6 | 4 | 8 / 56 | 0 | 5 | 3 | ATTACK, REGROUP |
| `strong_a` | 1 | off | won | 28 | 168 | 16 | 6 | 4 | 8 / 48 | 0 | 5 | 3 | ATTACK |
| `strong_a` | 2 | on | won | 28 | 160 | 16 | 5 | 3 | 8 / 48 | 0 | 5 | 3 | ATTACK, REGROUP |
| `strong_a` | 2 | off | won | 28 | 160 | 16 | 5 | 3 | 8 / 40 | 0 | 4 | 3 | ATTACK |
| `strong_a` | 3 | on | won | 27 | 208 | 24 | 8 | 5 | 8 / 48 | 0 | 5 | 3 | ATTACK, REGROUP |
| `strong_a` | 3 | off | won | 27 | 208 | 24 | 8 | 5 | 8 / 48 | 0 | 5 | 3 | ATTACK |
| `strong_a` | 4 | on | won | 27 | 192 | 24 | 8 | 5 | 8 / 48 | 1 | 5 | 3 | ATTACK, REGROUP |
| `strong_a` | 4 | off | won | 27 | 200 | 24 | 8 | 5 | 8 / 48 | 1 | 5 | 3 | ATTACK |
| `strong_a` | 5 | on | won | 28 | 272 | 16 | 4 | 2 | 8 / 56 | 0 | 5 | 3 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `strong_a` | 5 | off | lost | 17 | 288 | 16 | 4 | 0 | 8 / 56 | 1 | 3 | 2 | ATTACK |
| `strong_a` | 6 | on | won | 17 | 192 | 16 | 5 | 2 | 8 / 40 | 1 | 3 | 3 | ATTACK, REGROUP |
| `strong_a` | 6 | off | won | 17 | 184 | 16 | 5 | 2 | 8 / 48 | 1 | 5 | 3 | ATTACK |
| `strong_a` | 7 | on | won | 25 | 240 | 16 | 7 | 3 | 8 / 48 | 2 | 5 | 3 | ATTACK, REGROUP |
| `strong_a` | 7 | off | won | 25 | 248 | 16 | 7 | 3 | 8 / 48 | 2 | 5 | 3 | ATTACK |
| `strong_a` | 8 | on | held | 0 | 1592 | – | – | 3 | – / – | – | 0 | 0 | ATTACK, FALLBACK |
| `strong_a` | 8 | off | lost | 18 | 232 | – | – | 0 | – / 56 | – | 0 | 2 | ATTACK |
| `strong_a` | 9 | on | won | 27 | 216 | 16 | 8 | 5 | 8 / 48 | 0 | 5 | 3 | ATTACK, REGROUP |
| `strong_a` | 9 | off | won | 27 | 208 | 16 | 8 | 5 | 8 / 48 | 0 | 5 | 3 | ATTACK |
| `strong_a` | 10 | on | won | 8 | 144 | 16 | 4 | 3 | 8 / 56 | 1 | 3 | 3 | ATTACK, REGROUP |
| `strong_a` | 10 | off | won | 8 | 144 | 16 | 4 | 3 | 8 / 56 | 1 | 3 | 3 | ATTACK |
| `regroup_wide` | 1 | on | won | 26 | 312 | 48 | 8 | 4 | 8 / 72 | 1 | 7 | 3 | ATTACK, REGROUP |
| `regroup_wide` | 1 | off | won | 25 | 312 | 48 | 7 | 3 | 8 / 64 | 1 | 7 | 3 | ATTACK |
| `regroup_wide` | 2 | on | won | 26 | 304 | 48 | 8 | 4 | 8 / 64 | 1 | 7 | 3 | ATTACK, REGROUP |
| `regroup_wide` | 2 | off | won | 24 | 352 | 40 | 7 | 2 | 8 / 64 | 1 | 7 | 3 | ATTACK |
| `regroup_wide` | 3 | on | won | 24 | 376 | 48 | 8 | 2 | 8 / 72 | 1 | 8 | 3 | ATTACK, REGROUP |
| `regroup_wide` | 3 | off | won | 25 | 304 | 40 | 8 | 3 | 8 / 64 | 1 | 7 | 3 | ATTACK |
| `regroup_wide` | 4 | on | won | 25 | 320 | 40 | 7 | 3 | 8 / 64 | 1 | 7 | 3 | ATTACK, REGROUP |
| `regroup_wide` | 4 | off | won | 24 | 368 | 40 | 7 | 2 | 8 / 64 | 1 | 7 | 3 | ATTACK |
| `regroup_wide` | 5 | on | won | 23 | 408 | 40 | 7 | 1 | 8 / 72 | 1 | 8 | 3 | ATTACK, REGROUP |
| `regroup_wide` | 5 | off | won | 26 | 296 | 48 | 7 | 4 | 8 / 72 | 1 | 8 | 3 | ATTACK |
| `regroup_wide` | 6 | on | won | 24 | 320 | 40 | 8 | 3 | 8 / 64 | 1 | 6 | 3 | ATTACK, REGROUP |
| `regroup_wide` | 6 | off | won | 23 | 416 | 48 | 7 | 1 | 8 / 64 | 2 | 7 | 3 | ATTACK |
| `regroup_wide` | 7 | on | won | 25 | 304 | 40 | 7 | 3 | 8 / 64 | 1 | 7 | 3 | ATTACK, REGROUP |
| `regroup_wide` | 7 | off | won | 24 | 344 | 40 | 7 | 2 | 8 / 64 | 1 | 7 | 3 | ATTACK |
| `regroup_wide` | 8 | on | lost | 13 | 384 | 40 | 7 | 0 | 8 / 64 | 1 | 4 | 2 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `regroup_wide` | 8 | off | lost | 13 | 352 | 40 | 6 | 0 | 8 / 64 | 2 | 7 | 2 | ATTACK |
| `regroup_wide` | 9 | on | won | 23 | 416 | 40 | 8 | 1 | 8 / 64 | 1 | 7 | 3 | ATTACK, REGROUP |
| `regroup_wide` | 9 | off | won | 24 | 344 | 40 | 7 | 2 | 8 / 64 | 1 | 7 | 3 | ATTACK |
| `regroup_wide` | 10 | on | won | 23 | 320 | 40 | 8 | 3 | 8 / 64 | 1 | 7 | 3 | ATTACK, REGROUP |
| `regroup_wide` | 10 | off | won | 26 | 296 | 40 | 7 | 4 | 8 / 64 | 1 | 7 | 3 | ATTACK |
| `regroup_wide_4` | 1 | on | lost | 4 | 344 | 40 | 7 | 0 | 8 / 64 | 1 | 9 | 1 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `regroup_wide_4` | 1 | off | lost | 14 | 400 | 40 | 7 | 0 | 8 / 64 | 1 | 7 | 2 | ATTACK |
| `regroup_wide_4` | 2 | on | lost | 4 | 272 | 48 | 7 | 0 | 8 / 64 | 1 | 7 | 1 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `regroup_wide_4` | 2 | off | lost | 4 | 288 | 40 | 6 | 0 | 8 / 72 | 1 | 8 | 1 | ATTACK |
| `regroup_wide_4` | 3 | on | lost | 4 | 328 | 40 | 7 | 0 | 8 / 64 | 1 | 11 | 1 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `regroup_wide_4` | 3 | off | lost | 14 | 368 | 40 | 7 | 0 | 8 / 72 | 1 | 8 | 2 | ATTACK |
| `regroup_wide_4` | 4 | on | held | -2 | 1856 | 48 | 6 | 5 | 8 / – | – | 9 | 0 | FALLBACK, REGROUP |
| `regroup_wide_4` | 4 | off | lost | 14 | 296 | 40 | 6 | 0 | 8 / 72 | 2 | 8 | 2 | ATTACK |
| `regroup_wide_4` | 5 | on | lost | 4 | 368 | 40 | 6 | 0 | 8 / 88 | 2 | 10 | 1 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `regroup_wide_4` | 5 | off | lost | 14 | 368 | 40 | 6 | 0 | 8 / 64 | 1 | 7 | 2 | ATTACK |
| `regroup_wide_4` | 6 | on | lost | 4 | 320 | 40 | 7 | 0 | 8 / 64 | 1 | 8 | 1 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `regroup_wide_4` | 6 | off | lost | 14 | 360 | 40 | 6 | 0 | 8 / 72 | 2 | 8 | 2 | ATTACK |
| `regroup_wide_4` | 7 | on | lost | 4 | 320 | 40 | 6 | 0 | 8 / 112 | 2 | 13 | 1 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `regroup_wide_4` | 7 | off | lost | 14 | 296 | 40 | 6 | 0 | 8 / 64 | 1 | 7 | 2 | ATTACK |
| `regroup_wide_4` | 8 | on | lost | 4 | 360 | 40 | 6 | 0 | 8 / 80 | 1 | 8 | 1 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `regroup_wide_4` | 8 | off | lost | 4 | 288 | 40 | 5 | 0 | 8 / 64 | 2 | 7 | 1 | ATTACK |
| `regroup_wide_4` | 9 | on | lost | 4 | 328 | 40 | 7 | 0 | 8 / 64 | 1 | 10 | 1 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `regroup_wide_4` | 9 | off | lost | 14 | 368 | 40 | 7 | 0 | 8 / 72 | 1 | 8 | 2 | ATTACK |
| `regroup_wide_4` | 10 | on | lost | 4 | 312 | 40 | 7 | 0 | 8 / 64 | 1 | 10 | 1 | ATTACK, FALLBACK, LAST STAND, REGROUP |
| `regroup_wide_4` | 10 | off | lost | 14 | 336 | 40 | 7 | 0 | 8 / 72 | 1 | 8 | 2 | ATTACK |
| `safe_hold` | 1 | on | lost | 12 | 696 | 8 | 6 | 0 | 320 / 320 | 0 | 10 | 2 | ATTACK, FALLBACK, LAST STAND |
| `safe_hold` | 1 | off | lost | 6 | 200 | 8 | 6 | 0 | 32 / 56 | 0 | 3 | 1 | ATTACK |
| `safe_hold` | 2 | on | won | 36 | 576 | 8 | 6 | 3 | 304 / 304 | 0 | 0 | 4 | ATTACK, FALLBACK |
| `safe_hold` | 2 | off | lost | 6 | 200 | 8 | 6 | 0 | 32 / 56 | 0 | 3 | 1 | ATTACK |
| `safe_hold` | 3 | on | won | 35 | 576 | 8 | 6 | 4 | 280 / 296 | 0 | 2 | 4 | ATTACK, FALLBACK |
| `safe_hold` | 3 | off | lost | 6 | 200 | 8 | 6 | 0 | 32 / 56 | 0 | 3 | 1 | ATTACK |
| `safe_hold` | 4 | on | lost | 24 | 616 | 8 | 6 | 0 | 312 / 312 | 0 | 0 | 3 | ATTACK, FALLBACK |
| `safe_hold` | 4 | off | lost | 5 | 208 | 8 | 6 | 0 | 32 / 56 | 1 | 3 | 1 | ATTACK |
| `safe_hold` | 5 | on | won | 33 | 688 | 8 | 6 | 1 | 312 / 312 | 0 | 0 | 4 | ATTACK, FALLBACK |
| `safe_hold` | 5 | off | lost | -4 | 200 | 8 | 6 | 0 | 32 / 56 | 0 | 3 | 0 | ATTACK |
| `safe_hold` | 6 | on | won | 35 | 600 | 8 | 6 | 3 | 312 / 312 | 0 | 0 | 4 | ATTACK, FALLBACK |
| `safe_hold` | 6 | off | lost | 5 | 208 | 8 | 6 | 0 | 32 / 56 | 0 | 3 | 1 | ATTACK |
| `safe_hold` | 7 | on | won | 35 | 568 | 8 | 6 | 3 | 280 / 296 | 0 | 2 | 4 | ATTACK, FALLBACK |
| `safe_hold` | 7 | off | lost | 6 | 200 | 8 | 6 | 0 | 32 / 56 | 0 | 3 | 1 | ATTACK |
| `safe_hold` | 8 | on | lost | 23 | 672 | 8 | 6 | 0 | 304 / 304 | 0 | 0 | 3 | ATTACK, FALLBACK |
| `safe_hold` | 8 | off | lost | 5 | 208 | 8 | 6 | 0 | 32 / 56 | 0 | 3 | 1 | ATTACK |
| `safe_hold` | 9 | on | won | 34 | 624 | 8 | 6 | 2 | 312 / 312 | 0 | 0 | 4 | ATTACK, FALLBACK |
| `safe_hold` | 9 | off | lost | 5 | 232 | 8 | 6 | 0 | 32 / 56 | 0 | 3 | 1 | ATTACK |
| `safe_hold` | 10 | on | won | 35 | 592 | 8 | 6 | 4 | 288 / 304 | 0 | 2 | 4 | ATTACK, FALLBACK |
| `safe_hold` | 10 | off | lost | 5 | 208 | 8 | 6 | 0 | 32 / 56 | 0 | 3 | 1 | ATTACK |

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

## December 2 (after the runs above): separate HOLD state, steadier holding

- **HOLD is its own squad state** (`SQ_HOLD = 2'd3`, teal on the VGA). Before, FALLBACK covered
  both retreating in range and holding position out of range. Now FALLBACK means retreat (in
  range) and HOLD means stand safely (out of range, Roaches leashed); HOLD returns to FALLBACK if
  they come back into range. Rally points and every ATTACK/REGROUP decision are unchanged; only
  the reported state code differs, so in the runs above every "FALLBACK" out of range would now
  read HOLD. Build: 20,764 LEs, +3.848 ns setup / +0.090 ns hold slack
  (`evidence/sc2fpga-fit-and-timing-dec2-hold.txt`); `hw_check` 2976/2976 on the board; Verilator
  all five vector sets and `tb_lanchester` (new check `hold_to_fallback`) pass.
- **Host: HOLD and FALLBACK orders are handled separately** (`tactics.py`). The hold point is the
  leading squad's live centroid; re-ordering every Marine onto it each decision made them jostle
  and creep towards the Roaches (seen after a KEY0 Marine changed which squad leads), so a HOLD
  point is given once on entering HOLD (which also cancels a retreat still under way) and not
  again for drifts under 1.5 map units (`HOLD_DEADBAND`). FALLBACK retreat points are ordered every
  time they change, however short the step, so a squad backed against the arena edge reaches the
  corner and makes its last stand. (A first version applied the deadband to FALLBACK too; both
  reviewers found it stopped squads short of the corner and let Marines walk past the hold point.)
- **The comparison above used the old host.** Re-run with the current host, model, `SW1` on,
  seeds 1–10 (`evidence/sw1_model_dec2_host.jsonl`): `safe_hold` 9/0/1 (was 7/0/3),
  `regroup_wide_4` 0/3/7 (was 0/1/9), `both_weak` 0/0/10 (was 0/2/8: every squad now retreats
  to the corner and makes its last stand); `regroup_wins`, `strong_a` and `regroup_wide` unchanged
  (9/0/1, 9/1/0, 9/0/1). The `SW1`-off rows do not depend on this (SW1 off is ATTACK only), so
  `safe_hold` on vs off is now 9 vs 0 and the conclusions above stand. The table and the
  pre-registration are kept as recorded; the board has not yet re-run these.
- **Reserve and walk-back rules** (FSM, RTL and reference). A weak squad out of Roach range whose
  partner is strong enough on its own (at the partner's current threshold) now HOLDs in reserve
  instead of walking over; and when both squads regroup, the one in Roach range walks back to the
  safe one (before, the larger squad always held, even under fire without shooting). Same four
  states, no protocol or VGA change. Build: 20,794 LEs, +3.004 ns setup / +0.113 ns hold
  (`evidence/sc2fpga-fit-and-timing-dec2-reserve.txt`); `hw_check` 2996/2996 on the board
  (20 new directed vectors); `tb_lanchester` 19 checks. Model re-run, `SW1` on, seeds 1–10
  (`evidence/sw1_model_dec2_reserve.jsonl`): every layout's won/held/lost is the same as the
  host re-run above; in `strong_a` A has usually lost Marines by the first decision, so B still
  regroups. The new demo layout `reinforce` (formerly `regroup_demo`) shows the rules: A attacks
  alone, B waits in reserve, a KEY0 Roach makes A fall back to B, then both attack.
- **Live demo** (`tools/demo.sh scenario`) skips the timed `safe_hold` reinforcement
  (`--keys-reinforce`): the presenter adds Marines with KEY0. Roaches added with KEY0 count towards
  the wave, so the run does not end while they are alive. The comparison runs are unaffected.

## Known warnings and limits

- Quartus warnings are expected ones: the input-only UART RX pin, permanently enabled
  UART TX, unused `SW7..5`, decimal-point segments tied off, and a LogicLock licence
  notice. There are no critical warnings and no latches.
- Questa FSE needs the free Questa Starter licence generated for this PC's network adapter
  (fixed-node). Point the Windows user variable `SALT_LICENSE_SERVER` at the licence file.
  A licence made for an adapter the PC no longer has fails at checkout.
- `sc2_demo.py` caps snapshots at 16 units per side. DefeatRoaches never exceeded 10 Marines
  or 4 Roaches, and any capping is counted in `truncated_steps`.
