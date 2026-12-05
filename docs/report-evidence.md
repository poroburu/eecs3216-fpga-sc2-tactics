# Final-report evidence map and deviations from the proposal

This maps every test in the proposal's "Concrete Specifications and Testable Features"
section ([`proposal/main.tex`](proposal/main.tex), §5) to its evidence, and lists where the
build differs from the proposal. Status as of November 30, 2026. The board-side items in the
"still to record" column need the DE10-Lite and can't be produced in simulation.

## Proposal tests → evidence

| Proposal test | Evidence | Status |
|---|---|---|
| **Targeting decisions match a Python reference** (SW0 CLOSEST / FOCUS) | Simulation: all five vector sets byte-exact in Verilator (CI) and Questa (`sim/run_sim.sh`): directed 34, sc2_trace 182, random 1000, lanchester 1735, lanchester_keys 8. Board: `hw_check` 2496/2496 with SW0 = FOCUS, SW1 down (`evidence/hw_check_focus_sw1_down.txt`); CLOSEST and FOCUS games both match the reference game for game over seeds 1–10, FOCUS with all 1,102 decisions identical ([results.md](results.md#gameplay-defeatroaches-step-mode-8-loops-per-decision-seeds-110)). Host unit tests: `sim/test_sc2fpga.py` | Done |
| **Squad attack / regroup / fall back / last stand decisions match the reference** | `lanchester` vectors (1760 cases, all switch modes) and `sim/tb_lanchester.sv` (15 directed checks) pass in simulation; FSM unit tests in `sim/test_sc2fpga.py`. Board, Dec 2 rules: `hw_check` 2951/2951 with SW1 up (`evidence/hw_check_dec2_squad_rules.txt`); earlier rules: 1280/1280 with SW1 up, SW1+SW3 and SW1+SW4 (`evidence/hw_check_lanchester_*.txt`) | Done |
| **Same-start fights, regrouping on vs off (SW1)** | Scripted layouts ([scenarios/README.md](../scenarios/README.md)), 3 layouts × 10 seeds × SW1 on/off on `--port model`: [results.md](results.md#regrouping-on-vs-off-scripted-scenarios-model-and-board-november-30-2026), raw `evidence/regroup_model.jsonl`. The board gave the identical 60 runs (`evidence/regroup_board.jsonl`). Regrouping did **not** help (2/10 vs 10/10 waves on `regroup_wins`); cause analysed there | Done |
| **VGA: bars match reported strengths, Marine colours match squad states, while paused** | Simulated frames from the `VGA_R/G/B` pins (`sim/tb_vga_frame.sv`): [`img/vga_sim_p0.png`](img/vga_sim_p0.png), [`img/vga_sim_p1.png`](img/vga_sim_p1.png), and the V2 frame [`img/vga_sim_v2.png`](img/vga_sim_v2.png), and units on every edge of the arena [`img/vga_sim_corners.png`](img/vga_sim_corners.png) (all visible since the December 1 view fix; before it the bottom ~2 map units were hidden under the bars) with labelled bars (P values in decimal) and squad states in the banner. The labelled bitstream (20,182 LEs, +3.376 ns) passed `hw_check` 2496/2496 on the board on November 30 (`evidence/hw_check_vga_labels.txt`). **On a real monitor (Dell, November 30):** the V2 frame sent over UART shows the same banner, bar values (36 / 9 / 81 / 36), squad glyphs and threshold marker as the simulated frame of that build ([`img/vga_board_v2.jpg`](img/vga_board_v2.jpg); since the Dec 2 health-based P_E the same frame shows P_E 26, so retake the photo); with SW8 up the drawing freezes and resumes on release | Done |
| **UART: corrupted packet → LEDR1 lights, HEX5:4 show the error code, next packet processed without reset** | Simulation: directed cases `p*_bad_checksum`, `p*_bad_count_*`, `p*_bad_range`, `p*_timeout` each followed by `p*_recover`; V2 `bad_checksum`/`bad_squad` followed by `after_errors`, all byte-exact through the UART pins. **Board, November 30:** a good frame (OK), then the same frame with its checksum flipped: reply `BAD_CHECKSUM`, LEDR1 lit and HEX5:4 showing `01` (observed by the operator, SW9 down); the next good frame returned OK without a reset. **Dec 1:** repeated with `tools/demo.sh badframe` on the submitted build (`evidence/board_badframe.txt`) | Done (a photo for the report is still worth taking) |
| **Cycle count per decision on HEX3:0** | `cycles` in every reply equals `nF·nE + 2` (reference `expected_cycles`), checked byte-exact in all vector sets | Shown on HEX3:0 in the proposal view (SW9 down); see the note below |
| **Timing and resources** | Rebuilt from source on December 4 with identical numbers ([`evidence/table1-rebuild-dec4.txt`](evidence/table1-rebuild-dec4.txt); steps in [reproduce.md](reproduce.md)). Quartus fit and timing for the submitted build (December 2, squad rules with HOLD and the reserve rule): [`evidence/sc2fpga-fit-and-timing-dec2-reserve.txt`](evidence/sc2fpga-fit-and-timing-dec2-reserve.txt) (20,794 LEs, 5,905 registers, 280 memory bits, 96 multipliers, 0 PLLs, +3.004 ns setup slack at 50 MHz, no critical warnings) | — |
| **Lanchester law itself** (K_ROACH = 4) | 384-fight sweep: [results.md](results.md#lanchester-calibration-is-k_roach--4-right-november-30-2026), raw `evidence/lanchester_sweep.jsonl` | — |

**HEX3:0 counts target selection only.** The value is `nF·nE + 2` clocks from `start` until
the last Marine–Roach pair leaves the ranking pipeline (`rtl/target_select.sv`). In V2 the
sequential Lanchester step (`rtl/lanchester_ctrl.sv`) runs after that and is not included;
the issue tracker estimates about 21 more cycles. Both are well under 1 µs; the serial link
dominates the round trip (milliseconds).

## Deviations from the proposal

| Proposal | Build | Why |
|---|---|---|
| KEY0 resets squad states and error flags | **KEY0 adds** one unit of the SW2 type; **KEY0 + KEY1 held ~1 s** resets (plus a power-on reset) | The keys became live unit editing for the demo (the board reports presses in spare V2 reply bits and the host applies them with SC2 debug commands) |
| KEY1 pauses the game (board holds its reply) | **SW8** pauses; **KEY1 removes** one unit of the SW2 type | A switch holds the pause without a finger on it; KEY1 was needed for remove |
| SW1 turns regrouping on/off | as proposed; **SW2** selects the KEY unit (Marine/Roach), **SW3** cautious (attack only at 2× enemy strength), **SW4** reckless (0.5×), **SW9** HEX debug view | Threshold modes added to show the comparison's sensitivity |
| "Reengage … else hold back" | **FALLBACK**: retreat out of Roach range (8 map units from their centre), then hold there safely until reinforcements (KEY0) make the squads strong enough; a committed **last-stand ATTACK** when cornered against the arena edge while still in range, or after 56 decisions retreating in range as a backstop; a new wave or reinforcements cancel it | The first version held in place, in range, and stalled (the "wave-2 stall"); the Nov 30 version retreated a fixed 6 units and gave up after 28 decisions. The Dec 2 rules separate "get out of range" from "cornered: fight" |
| VGA test "while paused (KEY1)" | while paused with **SW8** | follows the control change |
| Square lookup table and multiplier for P = kN² | Sequential datapath; K_ROACH = 4 is a shift | Timing: the combinational version had −33.7 ns slack; the sequential one has +4.09 ns |
| Proposed two-squad variant of DefeatRoaches | Scripted layouts built from the map's own units ([scenarios/README.md](../scenarios/README.md)) | The map's triggers count only the units it spawned, so debug-created replacements end the round |
| Success: "the combined force wins the wave, vs. regrouping off" | Measured: the squads do arrive with survivors, but lose more waves with regrouping on | Mid-fight FALLBACK when P drops below P_E, because P_E ignores Roach HP ([results.md](results.md)) |
