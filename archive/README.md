# Archive: not part of the submitted design

Earlier work kept for the record. None of this is compiled, simulated or run by the demo,
and none of it needs to be understood for the lab demonstration. Paths inside these files
still refer to their old locations (commit `2ff8e13` has them in place), so the scripts
here are not expected to run as they are.

| Folder | What it was |
|---|---|
| `uart-diagnostic/` | The first, more general UART packet contract and its RTL (`packet_rx`, `packet_tx`, diagnostic UART), host codec, testbenches and evidence (November 1–8). Replaced by the simpler demo protocol in `docs/protocol.md`. |
| `bringup/` | Board bring-up: UART loopback with HEX echo, and the GPIO pin finder used to locate the adapter pins. |
| `explore/` | Python experiments on DefeatRoaches used to choose the targeting rules. |
| `sc2-sdk/` | Optional C++ SC2 SDK smoke test (Blizzard `s2client-api` submodule) and its Linux notes. The demo uses the Python `burnysc2` library instead. |
| `planning/` | Superseded planning documents: scoping, team plan, risks, the November 12 runbooks, and the earlier eight-minute demo script. `docs/demo.md` replaces the last two. |
