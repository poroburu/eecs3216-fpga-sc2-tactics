#!/usr/bin/env python3
"""Regrouping on vs off on the scripted scenarios: same starts, same seeds, SW1 the only difference.

Runs host/sc2_demo.py --scenario <layout> --first-wave-only for every layout x seed x SW1, then
prints a Markdown table (per layout and SW1: waves won, mean survivors when the squads first come
together, mean survivors at the end, mean score, mean length) and the per-run rows.

usage:
  host/.venv/bin/python tools/compare_regroup.py --port model --seeds 10        # Python reference
  host/.venv/bin/python tools/compare_regroup.py --port win:COM5 --seeds 10     # board: prompts for SW1
  host/.venv/bin/python tools/compare_regroup.py --report docs/evidence/regroup_model.jsonl   # table only
"""
from __future__ import annotations
import argparse, json, subprocess, sys, tempfile
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent.parent
LAYOUTS = ["regroup_wins", "both_weak", "strong_a", "regroup_wide", "regroup_wide_4", "safe_hold"]
# pre-registered on December 2, 2026 with their predictions in scenarios/README.md, before any run


def run(port, layout, sw1, seeds, py):
    with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as f:
        log = f.name
    cmd = [py, str(ROOT / "host/sc2_demo.py"), "--port", port, "--scenario", str(ROOT / f"scenarios/{layout}.json"),
           "--seed", "1", "--episodes", str(seeds), "--first-wave-only", "--quiet", "--log", log]
    if port == "model":
        cmd += ["--regroup", str(sw1)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    rows = [json.loads(l)["summary"] for l in open(log) if l.startswith('{"summary"')]
    for r in rows:
        r["sw1"] = sw1
    return rows


def fmt(v, d=1):
    return "–" if v is None else f"{v:.{d}f}"


def _m(rs, key, d=1):
    v = [r[key] for r in rs if r.get(key) is not None]
    return fmt(mean(v), d) if v else "–"


def report(rows):
    lays = [l for l in LAYOUTS if any(r["scenario"] == l for r in rows)]
    out = ["| Layout | SW1 | Runs | Won / held / lost | Survivors when together | Survivors at end | Marines lost before both squads in contact | Decisions with one squad fighting alone | Roaches killed | Roach HP dealt | Score | Length (loops) | Off-screen rally point |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for lay in lays:
        for sw1 in (1, 0):
            rs = [r for r in rows if r["scenario"] == lay and r["sw1"] == sw1]
            if not rs:
                continue
            tog = [r["survivors_together"] for r in rs if r["survivors_together"] is not None]
            whl = "/".join(str(sum(r["wave"] == w for r in rs)) for w in ("won", "held", "lost"))
            lbb = [r for r in rs if "lost_before_both" in r]
            out.append(f"| `{lay}` | {'on' if sw1 else 'off'} | {len(rs)} | {whl} | "
                       f"{fmt(mean(tog)) if tog else '–'} ({len(tog)}/{len(rs)}) | {fmt(mean(r['survivors_end'] for r in rs))} | "
                       f"{_m(rs, 'lost_before_both')} ({sum(r.get('lost_before_both') is not None for r in lbb)}/{len(lbb)}) | "
                       f"{_m(rs, 'solo_decisions')} | {_m(rs, 'roaches_killed')} | {_m(rs, 'roach_hp_dealt', 0)} | "
                       f"{fmt(mean(r['scenario_score'] for r in rs))} | {fmt(mean(r['wave_loops'] for r in rs), 0)} | "
                       f"{sum(r['rally_offscreen'] > 0 for r in rs)} |")
    g = lambda r, k: "–" if r.get(k) is None else r[k]
    out += ["", "| Layout | Seed | SW1 | Wave | Score | Loops | Together at loop | Survivors together | Survivors end | Contact A / B (loop) | Lost before both | Alone decisions | Roaches killed | States seen |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (LAYOUTS.index(r["scenario"]), r["seed"], -r["sw1"])):
        out.append(f"| `{r['scenario']}` | {r['seed']} | {'on' if r['sw1'] else 'off'} | {r['wave']} | {r['scenario_score']} | "
                   f"{r['wave_loops']} | {g(r, 'together_loop')} | {g(r, 'survivors_together')} | {r['survivors_end']} | "
                   f"{g(r, 'contact_a')} / {g(r, 'contact_b')} | {g(r, 'lost_before_both')} | {g(r, 'solo_decisions')} | "
                   f"{g(r, 'roaches_killed')} | {', '.join(r.get('states_seen') or []) or '–'} |")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default="model")
    ap.add_argument("--seeds", type=int, default=10, help="seeds 1..N")
    ap.add_argument("--layouts", nargs="+", default=LAYOUTS)
    ap.add_argument("--out", help="JSONL of per-run summaries (default docs/evidence/regroup_<port>.jsonl)")
    ap.add_argument("--sw1", type=int, choices=(0, 1), help="run one SW1 position only (default both)")
    ap.add_argument("--report", help="only print the table for an existing JSONL")
    ap.add_argument("--py", default=str(ROOT / "host/.venv/bin/python"))
    a = ap.parse_args()
    if a.report:
        print(report([json.loads(l) for l in open(a.report)]))
        return
    out = Path(a.out or ROOT / f"docs/evidence/regroup_{'model' if a.port == 'model' else 'board'}.jsonl")
    rows = []
    for sw1 in ((a.sw1,) if a.sw1 is not None else (1, 0)):
        if a.port != "model":
            input(f"Set SW1 {'UP (regroup on)' if sw1 else 'DOWN (regroup off)'}, SW0 up (FOCUS), SW3/SW4 down; Enter to start")
        for lay in a.layouts:
            print(f"{lay} SW1={sw1} seeds 1..{a.seeds}", file=sys.stderr)
            rows += run(a.port, lay, sw1, a.seeds, a.py)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    print(report(rows))
    bad = [r for r in rows if r.get("clean") is False]
    if bad:
        print(f"\nWARNING: {len(bad)} run(s) were not clean (player commands in the SC2 window, KEY edits or "
              f"switches flipped mid-run): " + ", ".join(f"{r['scenario']} seed {r['seed']} SW1={r['sw1']}" for r in bad)
              + ". Rerun them before using these numbers.", file=sys.stderr)


if __name__ == "__main__":
    main()
