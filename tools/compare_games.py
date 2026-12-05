#!/usr/bin/env python3
"""Compare two sc2_demo.py game logs (for example the board and the Python model) decision by decision.

Each log is the --log file of one `host/sc2_demo.py` run. Per game it checks the score, game length and
order count, and that every decision record (snapshot, unit positions, squad states, strengths,
targets, cycle count) is identical. Round-trip times, wall time and the port name are ignored.

usage: python3 tools/compare_games.py <board.jsonl> <model.jsonl>
"""
import json, sys

IGNORE_DECISION = {"rtt_ms"}
IGNORE_SUMMARY = {"port", "rtt_ms_median", "wall_s", "regroup"}


def games(path):
    """Split a log into games: (summary, [decision records])."""
    out, cur = [], []
    for line in open(path):
        d = json.loads(line)
        if "summary" in d:
            out.append((d["summary"], cur)); cur = []
        else:
            cur.append({k: v for k, v in d.items() if k not in IGNORE_DECISION})
    return out


a, b = games(sys.argv[1]), games(sys.argv[2])
if len(a) != len(b):
    sys.exit(f"different number of games: {len(a)} vs {len(b)}")
bad = decisions = 0
for (sa, da), (sb, db) in zip(a, b):
    diff = sorted(k for k in sa.keys() | sb.keys() if k not in IGNORE_SUMMARY and sa.get(k) != sb.get(k))
    first = next((i for i, (x, y) in enumerate(zip(da, db)) if x != y), None)
    if first is None and len(da) != len(db):
        first = min(len(da), len(db))
    decisions += len(da)
    ok = not diff and first is None
    bad += not ok
    print(f"seed {sa['seed']}: score {sa['score']} vs {sb['score']}, {len(da)} vs {len(db)} decisions: "
          + ("identical" if ok else f"DIFFER (summary fields {diff}, first differing decision {first})"))
print(f"mean score {sum(s['score'] for s, _ in a) / len(a):.1f} vs {sum(s['score'] for s, _ in b) / len(b):.1f}; "
      f"{decisions} decisions compared")
print("RESULT", "PASS" if not bad else "FAIL", f"{len(a) - bad}/{len(a)} games identical")
sys.exit(1 if bad else 0)
