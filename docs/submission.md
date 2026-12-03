# Demo and final submission checklist

Mapped to the course director's November 28, 2026 announcement. Demo: December 2 or 3 in the
assigned lab section, LAS 1004 (60 %). Report, video and code zip: Friday, December 4, 23:59 on
eClass (40 %). Tier A, so the mark is out of 100 %.

Submitted build: December 2, 2026, with the VGA view fix and the new REGROUP / FALLBACK / last-stand
rules. `sc2fpga.sof` SHA-256 `514b10fcdbfacf3746502346eaa43783610205775092f3dc66fb073784d6997c`.
On the board: `hw_check` 2996/2996 and `badframe` PASS.

## Part 1: lab demonstration (60 %)

The demo script is [demo.md](demo.md), ordered by the marking scheme, with who talks at each step.
Each member's part and likely questions are in [walkthrough.md](walkthrough.md#7-what-each-member-presents).

| Marked item | Demo step |
|---|---|
| Working features (35 %): SW0 CLOSEST/FOCUS | 2 (live game), 6 (`check` 2996/2996) |
| Squads attack / regroup / fall back; VGA bars while paused | 3 (`reinforce`, `SW8`) |
| Same-start fights, SW1 on vs off | 3: quote the 60-run board result; regrouping did not help |
| Corrupted packet → LEDR1, HEX5:4 = 01, next packet OK | 4 (`tools/demo.sh badframe`, checked on the board Dec 1) |
| HEX3:0 cycles per decision | 2 |
| Reset and input reliability (10 %) | 5 |
| Design walkthrough and questions (15 %) | 1, 7, 8 |

Claude was disclosed as coding assistant and commit co-author in the proposal. The instructor's
answer (Nov 4): help is allowed, but every member must understand everything and be ready to
answer any question. Answer truthfully about who did what.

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
| 3 | 10 % | Block diagram, FSM state diagrams (UART/reply FSM, Lanchester squad FSM), combinational vs sequential blocks, simulations run before hardware. Use exact hardware terms, never "AI" | [walkthrough.md](walkthrough.md) §2 and §6, [how-it-works.md](how-it-works.md); VGA figure `img/vga_legend.png` (see below) |
| 4 | 8 % | Test outcomes, **exact Quartus numbers below**, challenges and fixes | [results.md](results.md), [report-evidence.md](report-evidence.md) |

**Original:** every module in `rtl/` (`uart_rx`, `uart_tx`, `frame_rx`, `frame_tx`, `target_select`,
`lanchester_ctrl`, `key_ctrl`, `vga_timing`, `vga_render`, `vga_text`, `font_rom` (glyphs drawn in
`tools/gen_font.py`), `hex7seg`, `sc2fpga_top`, `sc2fpga_pkg`), the testbenches in `sim/`, and the
host bridge and reference model in `host/sc2fpga/`.
**External:** no Quartus IP cores (no PLL, ADC or RAM IP); `burnysc2` Python library; the
DefeatRoaches map (PySC2); Claude (Anthropic) as coding assistant. `archive/` (earlier diagnostic,
bring-up, SDK smoke test) is left out of the zip.

**VGA legend figure (page 3).** Use [`img/vga_legend.png`](img/vga_legend.png) as a full-width figure
in the VGA paragraph, and refer to it in the text ("Fig. 2 shows how to read the display"). Suggested caption:

> Fig. 2. VGA output, simulated from the `VGA_R/G/B` pins (640×480 at 60 Hz). (a) Squad A attacks
> while squad B regroups on it; the magenta crosshair is B's rally point. (b) Both squads are
> together but weaker than the Roaches (P_AB = 36 < P_E = 64) and in their range, so both fall
> back to one shared retreat point, the cyan crosshair, kept inside the arena. Numbered elements
> are explained in the key.

If page space is tight, use panel (a) alone and keep the full key in the walkthrough
([walkthrough.md](walkthrough.md#reading-the-vga-screen)). The same numbers work as captions in the video.

**Page 4 resource numbers, from the submitted build (December 2, Quartus Prime Lite 25.1std,
10M50DAF484C7G):**

| Metric | Value |
|---|---|
| Logic elements | 20,794 / 49,760 (42 %) |
| Combinational functions | 19,844 |
| Dedicated logic registers | 5,905 |
| Memory bits | 280 / 1,677,312 (< 1 %) |
| Embedded multiplier 9-bit elements | 96 / 288 (33 %) |
| PLLs | 0 / 4 |
| Pins | 121 / 360 |
| Fmax constraint / setup slack | 50 MHz / +3.004 ns (slow 85 °C); hold +0.113 ns (fast 0 °C) |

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
