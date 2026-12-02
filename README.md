# FPGA Tactical Controller for StarCraft II Micro Scenarios

EECS 3216 course project, Fall 2026, Terasic DE10-Lite MAX 10.
Target: **Tier A, subject to instructor approval**.

The FPGA chooses attack targets in StarCraft II's **DefeatRoaches** mini-game.
A physical switch selects nearest-target or weakest-in-range focus fire; VGA
shows unit markers and target lines. A PC transports observations and applies
the returned orders. SC2 handles movement, pathing and combat.

## Status and updated proposal

The working FPGA-in-the-loop demo is included in this checkout. Start with
[how it works](docs/how-it-works.md) and the [executable runbook](docs/demo-runbook.md):
`tools/demo.sh preflight | program | check | watch | compare`.
[Recorded results](docs/results.md) cover the November 8 targeting baseline and, since
November 30, the two-squad Lanchester extension: scripted same-start comparisons with
regrouping on and off, and a calibration of the square law's constant. The
[evidence map](docs/report-evidence.md) links every proposal test to its evidence and lists
where the build deviates from the proposal. The
[November 12 operating runbook](docs/runbook.md) records that session's custom Windows/WSL
launch and native Linux operation.

**Status (November 30, 2026).** The two-squad Lanchester controller (PR #12) is
implemented: per-squad ATTACK / REGROUP / FALLBACK with a last stand, threshold modes, live
KEY unit edits and SW8 pause, with strength bars and squad states on VGA. It passes every
vector set in simulation and on the board: `hw_check` with `SW0` up, and the Lanchester set
with `SW1` up, cautious and reckless. Board FOCUS games and all 60 scripted-scenario runs
match the software model exactly. Still to record on the board: live KEY edits and the
`SW8` pause. Regrouping did not improve outcomes, on the board or the model
([results](docs/results.md#regrouping-on-vs-off-scripted-scenarios-model-and-board-november-30-2026)).

- [Updated one-page proposal PDF](docs/proposal/proposal.pdf)
- [Editable proposal](docs/proposal/proposal.tex)
- [Algorithm shortlist and scope rationale](docs/proposal/scope.md)
- [CPS feedback architecture](docs/architecture.md)
- [Schedule and realistic team allocation](docs/implementation-plan.md)
- [Eight-minute demo presentation](docs/demo.md)
- [Earlier diagnostic protocol](docs/diagnostic-protocol.md), [bring-up](docs/uart-bringup.md),
  [verification](docs/verification.md), and [Linux SDK smoke test](docs/sc2-linux.md)
- [Risks](docs/risks.md), [references](docs/references.md),
  [contribution workflow](CONTRIBUTING.md)

Retained PR evidence distinguishes board CLOSEST results from software FOCUS
results. Record matched board trials under both switches before claiming a
reproducible hardware outcome improvement. Core cycle predictability, concurrent
I/O/video and reference-matching outputs are the hardware demonstration; no
end-to-end CPU speedup is assumed.

## Scope

- DE10-Lite `10M50DAF484C7G`, custom SystemVerilog, 50 MHz processing clock.
- Custom UART RX/TX and parser/reply FSMs, 115200 baud, 8-N-1.
- Up to 16 records/side; Marine/Roach matchup, fixed integer ranking and ties.
- Three-stage distance/ranking pipeline, register records and VGA/HEX/LED output.
- Step-mode evaluation, eight game loops per decision; real-time mode is
  supplementary. SC2 native auto-targeting may occur between decisions.
- Versioned protocol/HP/reset/movement additions for the planned strength guard;
  one safe waypoint, no general path planning. Integration gate November 20.
- Defer mixed armies, spells, learning, search, reservations, kiting and external
  bot/map qualification. See the scope note for rationale and acceptance.

## Repository layout

- `rtl/`: demo UART, parser, target pipeline, reply, VGA and top level.
- `host/sc2fpga/`, `host/sc2_demo.py`: game adapter and independent demo reference.
- `sim/`: demo system tests and the earlier diagnostic's host/RTL tests.
- `quartus/sc2fpga/`: demo build; `quartus/uart_diagnostic.qpf`: earlier diagnostic.
- `rtl/diagnostic/`, `host/protocol.py`, `host/transport.py`: earlier transport
  contract, separate from the demo. These hosts/bitstreams are incompatible.
- `third_party/s2client-api`: optional pinned C++ Linux smoke-test SDK.
- `docs/`: proposal, architecture, runbook, evidence, risks and team plan.

Run `sim/run_verilator.sh` for the demo. For the earlier diagnostic run
`python3 -m unittest discover -s sim -p 'test_*.py' -v` and
`python3 sim/run_rtl.py` with Icarus Verilog 12. The diagnostic still returns
UNSUPPORTED for tactical requests; it is not the demo controller. Reusable new
scripts belong in `scripts/`; existing demo `tools/` paths are preserved.

## Course dates and credits

Proposal: **November 13, 2026, 23:59**. Live demo: **December 2 or 3** in your assigned lab
section, LAS 1004 (60 %). Final report, video and code zip: **Friday, December 4, 23:59** on eClass
(40 %); these dates replace the December 2 deadline in the project PDF. See the
[submission checklist](docs/submission.md).

Credit algorithm sources, SDK/library code, map assets and generated IP separately
from the team's implementation. See [references](docs/references.md). A license
for original code has not been selected; no game clients/assets are vendored here.
