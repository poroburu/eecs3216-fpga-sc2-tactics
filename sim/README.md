# Simulation

`tb_sc2fpga.sv` drives the **top level through its UART pin**, the way the PC does. For
each vector it sets `SW0`, transmits the request serially, captures the reply from
`GPIO[1]`, and compares every byte with the reply computed by the independent Python
reference.

```bash
python3 host/gen_vectors.py        # regenerate sim/vectors/*.mem and host/vectors/*.jsonl
sim/run_verilator.sh               # all sets: directed (34), sc2_trace (182), random (1000),
                                   # lanchester (1780), lanchester_keys (8), then tb_lanchester
```

Verilator 5 is required. One user-space install that works:

```bash
curl -sL https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj bin/micromamba
./bin/micromamba create -y -p ~/.local/sc2fpga-sim -c conda-forge verilator gxx_linux-64 make
export PATH=~/.local/sc2fpga-sim/bin:$PATH
```

`run_sim.sh` runs the same testbench in Questa FSE on Windows. All five sets and `lanchester_unit` pass there too.
It needs the Questa Starter licence listed in the Windows user variable `SALT_LICENSE_SERVER`
(see [results](../docs/results.md)).

`tb_vga_frame.sv` sends every request in a vector file (V1 or V2, with `SW7:0` from the
`4pp` words), then captures the next 640×480 frame from `VGA_R/G/B` into a PPM;
`ppm2png.py` converts it to PNG. `sim/run_vga_frame.sh <vectors.mem> <out.png>` does both in
Questa. `docs/img/vga_sim_p0.png`/`p1.png` come from `frame_p0.mem`/`frame_p1.mem` (V1), and
`docs/img/vga_sim_fallback.png` and `vga_sim_corners.png` from `frame_fallback.mem` and `frame_corners.mem`; `sim/vga_legend.py` combines `vga_sim_v2.png` and `vga_sim_fallback.png` into the labelled `docs/img/vga_legend.png`. `docs/img/vga_sim_v2.png` comes from `frame_v2.mem` (Squad A attacking, Squad B regrouping), which
`host/gen_vectors.py` generates.

The vector format is one 12-bit hex word per line: `4pp` sets `SW7:0`, `1bb` is a request
byte, `2bb` is an expected reply byte, `300` runs the case, and `fff` ends the file.

## Host package unit tests

`sim/test_sc2fpga.py` tests the demo's `host/sc2fpga` package without SC2 or a board:
V1/V2 encode/decode round trips (including every reply flag and meta bit), CLOSEST and
FOCUS targeting properties on random snapshots, Lanchester FSM transitions (attack,
regroup, fallback, last stand, new-wave and reinforcement release, hysteresis, the
zero-enemy sync frame, threshold modes), the `model` transport, and a staleness check
that regenerates every vector set and compares it byte for byte with the committed
`sim/vectors/*.mem` and `host/vectors/*.jsonl`.

```bash
python3 -m unittest discover -s sim -p 'test_*.py' -v
python3 host/gen_vectors.py                              # refresh vectors after changing reference.py
```
