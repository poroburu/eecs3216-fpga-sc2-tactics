#!/usr/bin/env python3
"""Empirical check of the Lanchester square law the board uses (P = k*N^2, K_MARINE 1, K_ROACH 4).

Runs N Marines vs M Roaches fights on Flat64 against a passive second player (DefeatRoaches' own
triggers would fire as soon as more units than the map spawned are involved). Many fights run one
after another in a single game per seed: spawn both groups 12 units apart in the open middle of the
map, let the Marines fight with the reference FOCUS policy, record the winner, clear the field,
repeat. Host-only: no board needed.

usage: host/.venv/bin/python tools/lanchester_sweep.py [--seeds 1 2 3] [--n 1 16] [--m 1 8]
       [--out docs/evidence/lanchester_sweep.jsonl]
       python3 tools/lanchester_sweep.py --report docs/evidence/lanchester_sweep.jsonl

The square law predicts the Marines win when N^2 >= K*M^2 (the same comparison the board makes
before attacking). The report gives that prediction's accuracy for K = 4, the K values with the
best accuracy, and the observed crossover (fewest Marines that win in most seeds) for each M.
"""
from __future__ import annotations
import argparse, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "host"))
from sc2fpga.reference import select_targets                       # noqa: E402
from sc2fpga.protocol import NO_TARGET, FOCUS                       # noqa: E402
from sc2fpga.tactics import build_frame                             # noqa: E402

CENTER = (44.0, 42.0)
GAP = 12.0                      # Marine column to Roach column, map units
MAX_LOOPS = 2200                # per fight (~98 s game time); longer counts as a draw


def parse():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--n", type=int, nargs=2, default=[1, 16], metavar=("MIN", "MAX"))
    ap.add_argument("--m", type=int, nargs=2, default=[1, 8], metavar=("MIN", "MAX"))
    ap.add_argument("--map", default="Flat64")
    ap.add_argument("--out", default="docs/evidence/lanchester_sweep.jsonl")
    ap.add_argument("--report", help="print the analysis of an existing sweep JSONL and exit")
    return ap.parse_args()


def accuracy(rows, k):
    ok = sum((r["n"] ** 2 >= k * r["m"] ** 2) == (r["winner"] == "marines") for r in rows)
    return ok / len(rows)


def report(path):
    rows = [json.loads(l) for l in open(path)]
    decisive = [r for r in rows if r["winner"] in ("marines", "roaches")]
    seeds = sorted({r["seed"] for r in rows})
    ks = [round(1 + 0.05 * i, 2) for i in range(181)]           # 1.00 .. 10.00
    acc = {k: accuracy(decisive, k) for k in ks}
    best = max(acc.values())
    best_ks = [k for k in ks if acc[k] == best]
    out = [f"{len(rows)} fights ({len(decisive)} decisive) over seeds {seeds}, "
           f"N {min(r['n'] for r in rows)}-{max(r['n'] for r in rows)}, M {min(r['m'] for r in rows)}-{max(r['m'] for r in rows)}",
           "", f"- K = 4 (RTL): prediction correct in {100 * acc[4.0]:.1f}% of decisive fights",
           f"- best K: {best_ks[0]:.2f}-{best_ks[-1]:.2f} ({100 * best:.1f}%)",
           f"- K = 4.4 (unit stats): {100 * acc[4.4]:.1f}%", "",
           "| M Roaches | P_E = 4M^2 | Marines needed by K=4 (N >= 2M) | Observed crossover N | K consistent with crossover ((N-1)^2/M^2, N^2/M^2] | Marine wins by N (of %d seeds) |" % len(seeds),
           "|---|---|---|---|---|---|"]
    for m in sorted({r["m"] for r in rows}):
        rm = [r for r in rows if r["m"] == m]
        wins = {n: sum(r["winner"] == "marines" for r in rm if r["n"] == n) for n in sorted({r["n"] for r in rm})}
        cross = next((n for n, w in wins.items() if 2 * w > len(seeds) and all(2 * wins[k] > len(seeds) for k in wins if k > n)), None)
        bar = " ".join(f"{n}:{w}" for n, w in wins.items())
        out.append(f"| {m} | {4 * m * m} | {2 * m} | {cross if cross else '>' + str(max(wins))} | "
                   f"{f'({(cross - 1) ** 2 / (m * m):.2f}, {cross * cross / (m * m):.2f}]' if cross else '–'} | {bar} |")
    return "\n".join(out)


def column(n, x, y, dx):
    return [(x + dx * (k // 4), y + (k % 4 - 1.5)) for k in range(n)]


def run_seed(seed, fights, out):
    os.environ["SC2_WSL_DETECT"] = "0"
    os.environ.setdefault("SC2PATH", str(Path.home() / "StarCraftII"))
    from sc2 import maps
    from sc2.bot_ai import BotAI
    from sc2.data import Race
    from sc2.ids.unit_typeid import UnitTypeId as T
    from sc2.main import run_game
    from sc2.player import Bot
    from sc2.position import Point2

    class Passive(BotAI):
        async def on_start(self):
            self.client.game_step = 8

        async def on_step(self, it):
            pass

    class Sweep(BotAI):
        def __init__(self):
            super().__init__()
            self.queue, self.cur, self.phase, self.prev = list(fights), None, "clear", {}

        async def on_start(self):
            self.client.game_step = 8
            await self.client.debug_show_map()

        def fighters(self):
            return (sorted(self.units(T.MARINE), key=lambda u: u.tag),
                    sorted(self.enemy_units(T.ROACH), key=lambda u: u.tag))

        async def on_step(self, it):
            ms, rs = self.fighters()
            loop = self.state.game_loop
            if self.phase == "clear":
                if ms or rs:
                    await self.client.debug_kill_unit([u.tag for u in ms + rs])
                    return
                if not self.queue:
                    await self.client.leave()
                    return
                n, m = self.queue.pop(0)
                self.cur = dict(seed=seed, n=n, m=m, start=loop)
                await self.client.debug_create_unit([
                    *[[T.MARINE, 1, Point2(p), 1] for p in column(n, CENTER[0] - GAP / 2, CENTER[1], -0.8)],
                    *[[T.ROACH, 1, Point2(p), 2] for p in column(m, CENTER[0] + GAP / 2, CENTER[1], 0.9)]])
                self.phase, self.prev = "spawn", {}
                return
            if self.phase == "spawn":
                if len(ms) == self.cur["n"] and len(rs) == self.cur["m"]:
                    self.phase, self.cur["start"] = "fight", loop
                return
            # fight
            if not ms or not rs or loop - self.cur["start"] > MAX_LOOPS:
                winner = "draw" if ms and rs else "marines" if ms else "roaches" if rs else "both_dead"
                self.cur.update(winner=winner, loops=loop - self.cur["start"], marines_left=len(ms),
                                roaches_left=len(rs), roach_hp_left=int(sum(r.health for r in rs)))
                out.write(json.dumps(self.cur) + "\n"); out.flush()
                print(f"seed {seed} N={self.cur['n']:2d} M={self.cur['m']} -> {winner:8s} "
                      f"({len(ms)} Marines, {len(rs)} Roaches left, {self.cur['loops']} loops)")
                self.phase = "clear"
                return
            reach = ms[0].ground_range + ms[0].radius + rs[0].radius
            fr = build_frame(0, reach, ms, rs)
            for mu, t in zip(fr.marines, select_targets(fr.snapshot, FOCUS)):
                if t == NO_TARGET:
                    continue
                e = fr.enemies[t]
                if self.prev.get(mu.tag) != e.tag or mu.is_idle:
                    mu.attack(e); self.prev[mu.tag] = e.tag

    run_game(maps.get(args.map), [Bot(Race.Terran, Sweep()), Bot(Race.Zerg, Passive())],
             realtime=False, random_seed=seed)


if __name__ == "__main__":
    args = parse()
    if args.report:
        print(report(args.report))
        sys.exit(0)
    fights = [(n, m) for m in range(args.m[0], args.m[1] + 1) for n in range(args.n[0], args.n[1] + 1)]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open(args.out, "w") as out:
        for s in args.seeds:
            run_seed(s, fights, out)
    print(f"{len(fights) * len(args.seeds)} fights in {time.time() - t0:.0f} s -> {args.out}")
