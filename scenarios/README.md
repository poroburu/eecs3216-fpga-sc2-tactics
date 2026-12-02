# Scripted two-squad scenarios

Fixed starting layouts for the Lanchester squad demo on Blizzard's `DefeatRoaches` mini-game.
`host/sc2_demo.py --scenario <file>` loads one, rebuilds the map's opening wave to match, and
then hands control to the board (or `--port model`) as usual. With a fixed `--seed` every run
repeats decision for decision.

```bash
# model, SW1 on / off, first wave only
host/.venv/bin/python host/sc2_demo.py --port model --scenario scenarios/regroup_wins.json --seed 1 --regroup 1 --first-wave-only
host/.venv/bin/python host/sc2_demo.py --port model --scenario scenarios/regroup_wins.json --seed 1 --regroup 0 --first-wave-only
# board (SW1 sets regrouping on the board)
tools/demo.sh scenario regroup_wins 1
```

`screen.on` / `screen.off` in each file is the plain-language text shown in the SC2 window during
setup and the countdown (SW1 up / down); `expect` keeps the numbers for the terminal. In real time
(`tools/demo.sh scenario`) the squads walk into place first, then the countdown runs with them
standing still, so everything that moves after GO is the board's decision. Step-mode runs (the
recorded comparisons) have no countdown.

Each run prints the layout and its expected behaviour first, and ends with a `RESULT` banner
(wave won or lost, survivors, time). The per-run summary (`EPISODE {...}`, also the last line of the
log) has `player_input` (unit commands given in the SC2 window, not by the bot), `switch_changes`
and `clean`. `tools/compare_regroup.py` warns about any run that is not clean.

| File | Roaches (P_E) | Squad A (P_A, dx) | Squad B (P_B, dx) | Intended behaviour |
|---|---|---|---|---|
| `regroup_wins.json` | 3 (36) | 3 (9), 6.0 | 5 (25), 12.5 | A is too weak alone and regroups with B; together (64) they attack |
| `both_weak.json` | 4 (64) | 3 (9), 6.0 | 3 (9), 12.5 | regroup, still too weak combined (36): fall back out of range; cornered (or after 56 decisions): last stand |
| `strong_a.json` | 3 (36) | 6 (36), 6.0 | 3 (9), 12.5 | A attacks at once; B regroups towards A |

`state_tour.json` (3 + 3 Marines, apart and out of range, vs 4 Roaches) is the second demo
layout: REGROUP, then FALLBACK into a safe hold, then KEY0 reinforcements make both squads ATTACK
(see `docs/demo.md` step 3). It is not in the comparison either.

`regroup_demo.json` is for the lab demo only and is **not** part of the recorded comparison
(`tools/compare_regroup.py` runs the three layouts above). In those three the squads start 6.5
units apart, already close to the 5-unit "together" radius, so a regroup lasts one decision. The
demo layout uses a per-squad `dy` (a squad's own y offset from the Roach centroid, overriding the
layout `dy`) to start A at (dx 7, dy −3.5), out of Roach range, and B at (dx 15.5, dy +7.2), about
14 units away: on seed 1 both squads REGROUP (A, the smaller, walks; B holds) for 9 decisions,
then attack together. It is checked
for seed 1 only (other seeds spawn the Roaches elsewhere and some spots fall off the arena).

`dx` is the distance (map units) from the Roach centroid towards the side the Marines spawned
on. Squads stand in 3-row columns, 0.8 units apart, offset `dy` (0.5) in y from the Roaches.

## How a layout is built

DefeatRoaches decides rounds with triggers on the units *it* spawned:

- every map-spawned Marine dead → the episode ends (Defeat), even if debug-created Marines are alive;
- every map-spawned Roach dead → a new wave: 4 fresh Roaches and +5 Marines, survivors re-created.

So creating replacements with `debug_create_unit` and then killing the originals ends the round
immediately (checked on seed 1: killing the 9 original Marines with 3 debug Marines alive gave
Defeat on the next step). Layouts therefore use the original units only:

1. On the first step the host keeps the `roaches` Roaches nearest the spawned group's centroid and
   the first `squad_a.n + squad_b.n` Marines (by tag), and removes the rest with `debug_kill_unit`.
   At most 9 Marines and 4 Roaches, and never a whole side.
2. The kept Marines walk to their positions. The Roaches never move, so positions are measured
   from the kept Roaches' centroid and mirrored to the side the map spawned the Marines on (the
   map picks the side per seed: seed 1 Marines right, seeds 2–4 left).
3. When every Marine is within 0.5 units of its spot, the host sends a **zero-enemy V2 sync
   frame**, which resets the board's Lanchester state (`prev_ne`, `fb_cnt`, `last_*`), and the
   first real decision follows. Every `--two-squads` episode now starts with this frame.

Score and length in the scenario summary are measured from that moment. The kills in step 1
change the map score (−1 per Marine, +10 per Roach), so `scenario_score` subtracts it.
With `--first-wave-only` the host leaves once the layout's Roaches are dead (`won`) or no
Marine is left (`lost`).

## Staying on the VGA map

`rtl/vga_render.sv` draws a fixed window: x 20.0–44.9, y 19.8–35.2 map units since December 1
(x 23.0–42.94, y 22.44–34.75 before, which the planner still uses, so recorded layouts don't change). The planner
checks that both squads' start positions, Squad A's fallback point and the regrouped squads'
fallback point fall inside it, and prints `WARNING` lines (also in the episode summary as
`setup_warnings`) when they do not. The y offset is chosen per seed so the 6-unit FALLBACK step
in y stays inside the window.

Since December 2 the board clamps FALLBACK retreat points to the arena (x 23.5–41.5,
y 21.5–33.5), which the VGA shows entirely, so rally points stay on screen. `rally_offscreen` in
the summary counts decisions with a REGROUP/FALLBACK rally point outside the VGA window; it was
non-zero in the November 30 comparison, when retreat points were not clamped and the VGA window
was smaller.

## Per-episode summary fields

`wave` (won/lost), `wave_loops`, `scenario_score`, `together_loop` and `survivors_together`
(first decision the board reported the squads within 5 units), `survivors_end` (Marines alive at
the last decision before the wave was decided), `rally_offscreen`, `setup_warnings`.
