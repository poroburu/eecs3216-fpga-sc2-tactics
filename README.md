# FPGA Tactical Controller for StarCraft II Micro Scenarios

EECS 3216 course project, Fall 2026. Terasic DE10-Lite (MAX 10 `10M50DAF484C7G`). Tier A.
Marlin Lachance (213885025), Vaughn Chan (219846914), Hafsa Manazir (219780428),
Vladislav Prasko (220741781).

The DE10-Lite decides, in hardware, which enemy each Marine shoots in StarCraft II
(`SW0`: nearest, or weakest in range), and in a two-squad mode whether each squad attacks,
regroups or falls back using Lanchester's square law (`SW1`). A PC relays game state and orders
over a UART link we built; the board draws its own view on VGA.

## Read in this order

1. [docs/walkthrough.md](docs/walkthrough.md): the design in the order data flows, what each
   member presents, likely questions. **Start here.**
2. [docs/demo.md](docs/demo.md): the lab demo, step by step, with commands.
3. Reference: [how-it-works.md](docs/how-it-works.md) (one decision with real bytes),
   [protocol.md](docs/protocol.md) (frame formats and rules), [results.md](docs/results.md)
   (every measurement), [report-evidence.md](docs/report-evidence.md) (proposal test → evidence,
   deviations), [submission.md](docs/submission.md) (grading checklist, report and video plan).

## Layout

| Folder | Contents |
|---|---|
| `rtl/` | The design: 14 SystemVerilog modules, all our own ([rtl/README.md](rtl/README.md)) |
| `quartus/` | Quartus project `sc2fpga/` and DE10-Lite pin assignments `common/de10_lite_pins.tcl` |
| `sim/` | Testbenches (`tb_sc2fpga`, `tb_lanchester`, `tb_vga_frame`), test vectors, host unit tests |
| `host/` | Python: game loop `sc2_demo.py`, board check `hw_check.py`, reference model `sc2fpga/reference.py` |
| `scenarios/` | Fixed two-squad starting layouts |
| `tools/` | `demo.sh` (one entry point for the demo), Quartus build/program, analysis scripts |
| `docs/` | The documents above, the proposal, board evidence and images |
| `archive/` | Earlier work not used by the design ([archive/README.md](archive/README.md)) |

## Commands

```bash
tools/demo.sh build         # Quartus compile (~2 min)
tools/demo.sh program       # load the bitstream (volatile)
tools/demo.sh check         # 2,996 frames over UART, compared byte for byte with the reference
sim/run_sim.sh              # the same vectors in Questa; sim/run_verilator.sh for Verilator
python3 -m unittest discover -s sim -p 'test_*.py'   # host unit tests
```

Python environment: `uv venv host/.venv && VIRTUAL_ENV=host/.venv uv pip install -r host/requirements.txt`.

To reproduce the report's Table 1 and Table 2 (with or without a board), follow
[docs/reproduce.md](docs/reproduce.md).

## Dates

Demo: December 2 or 3, assigned lab section, LAS 1004 (60 %). Report, video and code zip:
December 4, 23:59, eClass (40 %).

## Credits

All HDL, testbenches and host code are the group's own work, written with Claude (Anthropic) as a
coding assistant. External: the `burnysc2` Python library, DeepMind's DefeatRoaches map (PySC2),
and the sources in [docs/references.md](docs/references.md). No Quartus IP cores.
