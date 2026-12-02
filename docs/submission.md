# Demo and final submission checklist

Mapped to the course director's November 28, 2026 announcement. Demo: December 2 or 3 in the
assigned lab section, LAS 1004 (60 %). Report, video and code zip: Friday, December 4, 23:59 on
eClass (40 %). Tier A, so the mark is out of 100 %.

Submitted build: commit `2ff8e13`, recompiled December 1, 2026.
`sc2fpga.sof` SHA-256 `47d4e4df187afb0f3934d546464e1ec8272ed7a2b7de3c8e223adf879635f635`.

## Part 1: lab demonstration (60 %)

Before you call the TA, have the board wired, `tools/demo.sh program` done, `tools/demo.sh check`
passing, and **Quartus open on the `sc2fpga` compilation report** (Flow Summary tab).

### Working features (35 %): proposal §4 tests

Follow [demo-runbook.md](demo-runbook.md). Each proposal test and where it is shown:

| Proposal §4 test | Show live |
|---|---|
| SW0 CLOSEST vs FOCUS, matches the Python reference | Runbook steps 2–3 (live game, flip SW0), step 5 (`check` 2496/2496) |
| Squads attack / regroup / hold (Lanchester) | A scripted scenario with SW1 up, e.g. `regroup_wins` ([scenarios](../scenarios/README.md)) |
| Same-start fights, SW1 on vs off | Quote the 60-run board result ([results.md](results.md)); regrouping did not help. Say so plainly |
| VGA bars and squad colours match while paused | SW8 up: bars freeze; read the P values against the host log |
| Corrupted packet: LEDR1, HEX5:4 = `01`, next packet OK | Send the bad-checksum frame (see [runbook.md](runbook.md)) with SW9 down |
| HEX3:0 cycles per decision | SW9 down: shows `nF·nE + 2` |

### Reset and input reliability (10 %): add this to the script

The eight-minute script does not show reset on its own. Add a 30-second segment:

1. Mid-game, or right after the corrupted packet (LEDR1 lit, HEX5:4 = `01`):
   hold **KEY0 + KEY1 for about 1 s**.
2. Show the result: LEDR1 clears, HEX shows zeros, VGA unit markers disappear (counts reset to 0),
   squad states return to ATTACK, and the next frame is processed normally.
3. Say what is reset: `por | key_rst` goes through a 3-flop synchronizer to every FSM (UART RX/TX,
   frame parser, reply FSM, target pipeline, Lanchester squad FSMs, key debouncer) and the
   sticky error/overrun flags (`rtl/sc2fpga_top.sv:135`). The VGA modules without a reset hold
   pipeline registers only.
4. Show input robustness: switches go through 2-flop synchronizers; keys are debounced (20 ms).
   A single KEY0 tap adds exactly one unit, and the reset chord never adds or removes one
   (`rtl/key_ctrl.sv`). Toggling SW0 or SW1 mid-game never stalls the link.

Evidence already on file: `evidence/board_keys_reset_probe.txt`.

### Design walkthrough and team questions (15 %)

- About one minute on the architecture: [how-it-works.md](how-it-works.md) block diagram, then the
  Quartus Flow Summary (numbers below).
- **Each member gets one or two questions about the module they designed and simulated.** Git
  history shows the RTL was written almost entirely by the lead; one commit is by Vaughn Chan.
  Before the demo each member must be able to give a truthful account of their own module and its
  testbench. Decide with the team who answers for what, matching the proposal roles:

  | Member | Proposal role | Module to prepare | Simulation to explain |
  |---|---|---|---|
  | Marlin Lachance | lead, squad FSMs | `lanchester_ctrl.sv`, `target_select.sv` | `tb_lanchester.sv`, `tb_sc2fpga.sv` |
  | Vaughn Chan | UART/VGA testing, strength display | `vga_render.sv`, `vga_text.sv` | `tb_vga_frame.sv` |
  | Hafsa Manazir | documentation | *to decide*: e.g. `uart_rx.sv` / `uart_tx.sv` | `tb_sc2fpga.sv` driving the UART pins (`run_sim.sh`) |
  | Vladislav Prasko | two-squad scenario, integration | *to decide*: e.g. `key_ctrl.sv`, `frame_rx.sv` | `tb_sc2fpga.sv` with `lanchester_keys` and the `p*_bad_*` directed vectors |

  `sim/tb_uart.sv` and `sim/tb_packet.sv` test the earlier diagnostic design, not this one.
  Don't present them as tests of the demo modules.

  Likely questions: what each state of the FSM does; why the input is synchronized; how the
  checksum or error path recovers; why there is no PLL (25 MHz pixel enable); why the Lanchester
  step became sequential (−33.7 ns slack combinational vs +3.376 ns for the whole design now).

- Claude was disclosed as coding assistant and commit co-author in the proposal. The course grades
  only original HDL the group wrote. Keep that disclosure, and don't claim more authorship than
  the history supports.

### Deviations to explain (the announcement allows a working alternative with an explanation)

Taken from [report-evidence.md](report-evidence.md#deviations-from-the-proposal): KEY0 reset became
the KEY0+KEY1 chord; the KEY1 pause became SW8; the hold state became FALLBACK with a last stand;
the square lookup and multiplier became a sequential datapath for timing.

## Part 2: report, video, zip (40 %)

### 4-page report: follow the page layout exactly

| Page | Marks | Content | Sources in this repo |
|---|---|---|---|
| 1 | 6 % (with p. 2) | Title, **Tier A**, all four full names and student numbers | proposal header |
| 2 | | Abstract (goals, approach, results); introduction that **separates original modules from external sources** | list below |
| 3 | 10 % | Block diagram, FSM state diagrams (UART/reply FSM, Lanchester squad FSM), combinational vs sequential blocks, simulations run before hardware. Use exact hardware terms, never "AI" | [architecture.md](architecture.md), [how-it-works.md](how-it-works.md), [verification.md](verification.md), `img/vga_sim_v2.png` |
| 4 | 8 % | Test outcomes, **exact Quartus numbers below**, challenges and fixes | [results.md](results.md), [report-evidence.md](report-evidence.md) |

**Original:** every module in `rtl/` (`uart_rx`, `uart_tx`, `frame_rx`, `frame_tx`, `target_select`,
`lanchester_ctrl`, `key_ctrl`, `vga_timing`, `vga_render`, `vga_text`, `font_rom` (glyphs drawn in
`tools/gen_font.py`), `hex7seg`, `sc2fpga_top`, `sc2fpga_pkg`), the testbenches in `sim/`, and the
host bridge and reference model in `host/sc2fpga/`.
**External:** no Quartus IP cores (no PLL, ADC or RAM IP); `burnysc2` Python library; the
DefeatRoaches map (PySC2); `third_party/s2client-api` (optional smoke test only); Claude
(Anthropic) as coding assistant.

**Page 4 resource numbers, from the submitted build (`2ff8e13`, Quartus Prime Lite 25.1std,
10M50DAF484C7G):**

| Metric | Value |
|---|---|
| Logic elements | 20,182 / 49,760 (41 %) |
| Combinational functions | 19,237 |
| Dedicated logic registers | 5,900 |
| Memory bits | 280 / 1,677,312 (< 1 %) |
| Embedded multiplier 9-bit elements | 88 / 288 (31 %) |
| PLLs | 0 / 4 |
| Pins | 121 / 360 |
| Fmax constraint / setup slack | 50 MHz / +3.376 ns (slow 85 °C); hold +0.134 ns |

The course deducts marks if the synthesized design uses fewer resources than the report claims.
If any RTL changes before submission, recompile with `tools/qbuild.sh quartus/sc2fpga sc2fpga` and
update this table and page 4.

Challenges worth reporting: combinational Lanchester timing (−33.7 ns → sequential); the wave-2
stall that led to FALLBACK and the last stand; map triggers that count only spawned units, which
led to scripted layouts; the black SC2 window under WSL NAT; and the honest negative result that
regrouping did not help, with its cause.

### Video (8 %): 2–3 minutes, physical board in frame

Shot list (about 2:40), with spoken commentary or captions:

1. 0:00–0:15: board, UART adapter wiring, VGA monitor; one sentence on what the FPGA decides.
2. 0:15–0:35: **reset**: KEY0+KEY1 hold; LEDs and HEX clear; VGA blanks.
3. 0:35–1:10: live game with SW0 down (CLOSEST), then flip to FOCUS; target lines change on VGA.
4. 1:10–1:40: SW1 up, scripted two-squad scenario: squad states and strength bars change.
5. 1:40–2:00: SW8 pause, then read the bars; KEY0/KEY1 add and remove a unit.
6. 2:00–2:20: corrupted packet: LEDR1 and HEX5:4 `01`, then recovery without reset.
7. 2:20–2:40: HEX3:0 cycle count and the Quartus summary; close.

If the file is too big for eClass, upload it unlisted (YouTube, YorkU OneDrive, or Google Drive
with anyone-with-link access), put `video_link.txt` in the zip, and put the link in the report.

### Code zip (8 %)

Name: `213885025_219846914_219780428_220741781_project.zip`. Must contain the report PDF, video
(or `video_link.txt`), HDL (`rtl/`), pin assignments (`quartus/sc2fpga/sc2fpga.qsf`,
`quartus/common/de10_lite_pins.tcl`, `sc2fpga.sdc`), testbenches (`sim/`), and supporting files
(`host/`, `scenarios/`, `tools/`, `docs/`). Build it with `tools/package_submission.sh`.
