"""Scripted two-squad layouts on DefeatRoaches (see scenarios/README.md).

DefeatRoaches ends the episode when every *map-spawned* Marine has died and starts a new wave when
every map-spawned Roach has died; units made with debug_create_unit do not count towards either.
Killing the originals after creating replacements therefore ends the round at once. Layouts are
instead built from the original units: surplus Marines and Roaches are removed with debug kills
(never all of either side), and the kept Marines walk to their squad positions before the first
decision. The Roaches never move, so positions are given relative to the Roach centroid and mirrored
to whichever side the map spawned the Marines on for that seed.
"""
from __future__ import annotations
import json
from dataclasses import dataclass, field, replace
from pathlib import Path

MAP_MARINES, MAP_ROACHES = 9, 4
# Planning window: the VGA view before December 1 (x = 23 + px/32, y = 35.5 - py/32). The VGA now shows
# x 20.0-44.9, y 19.8-35.2, a superset; keeping the old window keeps the recorded layouts unchanged.
VIEW_X = (23.0, 42.9375)
VIEW_Y = (22.4375, 34.75)
VGA_X, VGA_Y = (20.0, 44.9), (19.8, 35.2)        # window vga_render draws since Dec 1 (whole arena); used
                                                  # for the start/fallback checks. VIEW_* (the old window)
                                                  # still sets safe_dy, so recorded layouts keep their spots
PATH_X, PATH_Y = (22.5, 42.5), (20.5, 34.5)      # pathable DefeatRoaches arena, with half a unit of margin
FALLBACK_STEP = 6.0                               # reference.FALLBACK_STEP / 16
GRID = 0.8                                        # spacing of the 3-row squad formation


@dataclass(frozen=True)
class SquadSpec:
    n: int
    dx: float           # distance from the Roach centroid towards the Marine spawn side
    dy: float | None = None   # optional y offset from the Roach centroid for this squad only (else the layout's dy)


@dataclass(frozen=True)
class Layout:
    name: str
    roaches: int
    squad_a: SquadSpec
    squad_b: SquadSpec
    dy: float = 0.5     # |y offset| from the Roach centroid; the sign is chosen to keep FALLBACK on screen
    description: str = ""
    expect: str = ""
    screen_on: str = ""     # plain-language expectation shown in the SC2 window, SW1 on / off
    screen_off: str = ""
    reinforce_loop: int | None = None   # scheduled reinforcement, identical with SW1 on and off: at this
    reinforce_n: int = 0                # many game loops after the start, add reinforce_n Marines to the
                                        # smaller squad (tie: A) at its centroid, as a KEY0 press would
    keys: dict = field(default_factory=dict)   # live-demo texts when KEY0 replaces the timer: description, expect, on, off

    @staticmethod
    def load(path: str | Path) -> "Layout":
        d = json.loads(Path(path).read_text())
        lay = Layout(d["name"], int(d["roaches"]), SquadSpec(**d["squad_a"]), SquadSpec(**d["squad_b"]),
                     float(d.get("dy", 0.5)), d.get("description", ""), d.get("expect", ""),
                     d.get("screen", {}).get("on", ""), d.get("screen", {}).get("off", ""),
                     d.get("reinforce", {}).get("loop"), int(d.get("reinforce", {}).get("n", 0)),
                     dict(d.get("keys", {})))
        lay.validate()
        return lay

    def manual_reinforce(self) -> "Layout":
        """The same layout without the scheduled reinforcement: the presenter adds Marines with KEY0.
        Uses the layout's `keys` texts, if any, so the screen does not promise a timed arrival."""
        if self.reinforce_loop is None:
            return self
        k = self.keys
        return replace(self, reinforce_loop=None, reinforce_n=0, description=k.get("description", self.description),
                       expect=k.get("expect", self.expect),
                       screen_on=k.get("on", self.screen_on), screen_off=k.get("off", self.screen_off))

    def validate(self):
        if not 1 <= self.roaches <= MAP_ROACHES:
            raise ValueError(f"{self.name}: roaches must be 1..{MAP_ROACHES} (map-spawned units only)")
        if self.squad_a.n < 1 or self.squad_b.n < 0 or self.squad_a.n + self.squad_b.n > MAP_MARINES:
            raise ValueError(f"{self.name}: need 1..{MAP_MARINES} Marines in total, squad A non-empty")
        if self.reinforce_loop is not None and not (self.reinforce_loop > 0 and 1 <= self.reinforce_n <= 7):
            raise ValueError(f"{self.name}: reinforce needs loop > 0 and n 1..7")


def in_view(p) -> bool:
    """On the VGA map (the window vga_render draws since December 1)."""
    return VGA_X[0] <= p[0] <= VGA_X[1] and VGA_Y[0] <= p[1] <= VGA_Y[1]


ARENA_X, ARENA_Y = (23.5, 41.5), (21.5, 33.5)    # reference.ARENA_* / 16: retreat points stay inside


def _away(c: float, e: float, lo: float, hi: float) -> float:
    if c > e:
        return max(c, hi) if c + FALLBACK_STEP > hi else c + FALLBACK_STEP
    if c < e:
        return min(c, lo) if c - FALLBACK_STEP < lo else c - FALLBACK_STEP
    return c


def fallback_point(c, e):
    """First retreat point of a squad in Roach range (reference.retreat_point in map units)."""
    return (_away(c[0], e[0], *ARENA_X), _away(c[1], e[1], *ARENA_Y))


def formation(n: int, cx: float, cy: float, side: int) -> list[tuple[float, float]]:
    """n positions in 3-row columns centred on (cx, cy); extra columns extend away from the Roaches."""
    return [(cx + side * GRID * (k // 3), cy + GRID * (k % 3 - 1)) for k in range(n)]


def _centroid(pts):
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def safe_dy(roach_y: float, dy: float) -> float:
    """Signed y offset of the squads from the Roach centroid such that the 6-unit FALLBACK step in y
    (towards +y when above the Roaches, -y when below) still lands inside the VGA view."""
    hi = VIEW_Y[1] - FALLBACK_STEP          # highest centroid y that may step up
    lo = VIEW_Y[0] + FALLBACK_STEP          # lowest centroid y that may step down
    if roach_y + dy <= hi:
        return dy
    if roach_y < hi:
        return (hi - roach_y) / 2
    if roach_y - dy >= lo:
        return -dy
    return -(roach_y - lo) / 2


@dataclass
class Plan:
    side: int                                   # +1: Marines spawned at larger x than the Roaches
    roach_c: tuple[float, float]
    squad_of: dict[int, int] = field(default_factory=dict)        # kept Marine tag -> squad
    target: dict[int, tuple[float, float]] = field(default_factory=dict)
    roach_tags: tuple = ()
    kill: list[int] = field(default_factory=list)
    checks: dict[str, tuple[float, float]] = field(default_factory=dict)   # points that must be on screen

    def problems(self) -> list[str]:
        out = [f"{k} {p[0]:.2f},{p[1]:.2f} outside the VGA view" for k, p in self.checks.items() if not in_view(p)]
        out += [f"Marine {t} target {p[0]:.2f},{p[1]:.2f} not pathable" for t, p in self.target.items()
                if not (PATH_X[0] <= p[0] <= PATH_X[1] and PATH_Y[0] <= p[1] <= PATH_Y[1])]
        return out


def plan(layout: Layout, marines, roaches) -> Plan:
    """Decide which original units to keep, where the Marines go, and what must stay on screen."""
    roaches = sorted(roaches, key=lambda u: u.tag)
    marines = sorted(marines, key=lambda u: u.tag)
    rc_all = _centroid([(u.position.x, u.position.y) for u in roaches])
    mc = _centroid([(u.position.x, u.position.y) for u in marines])
    side = 1 if mc[0] >= rc_all[0] else -1
    # keep the Roaches nearest the centroid of the spawned group (ties by tag)
    keep_r = sorted(roaches, key=lambda u: ((u.position.x - rc_all[0]) ** 2 + (u.position.y - rc_all[1]) ** 2, u.tag))
    keep_r = sorted(keep_r[:layout.roaches], key=lambda u: u.tag)
    rc = _centroid([(u.position.x, u.position.y) for u in keep_r])
    dy = safe_dy(rc[1], layout.dy)
    p = Plan(side, rc, roach_tags=tuple(u.tag for u in keep_r))
    p.kill = [u.tag for u in roaches if u not in keep_r]
    pos = {}
    k = 0
    for sq, spec in ((0, layout.squad_a), (1, layout.squad_b)):
        if spec.n == 0:
            continue
        pts = formation(spec.n, rc[0] + side * spec.dx, rc[1] + (dy if spec.dy is None else spec.dy), side)
        pos[sq] = pts
        for pt in pts:
            p.squad_of[marines[k].tag] = sq
            p.target[marines[k].tag] = pt
            k += 1
    p.kill += [u.tag for u in marines[k:]]
    for sq, pts in pos.items():
        p.checks[f"squad {'AB'[sq]} start"] = _centroid(pts)
    # Squad A falls back alone only if B is gone; B alone only if A was wiped out before they met.
    if len(pos) == 1:
        p.checks["squad A FALLBACK"] = fallback_point(_centroid(pos[0]), rc)
    else:
        both = pos[0] + pos[1]
        mid = _centroid(both)
        p.checks["regrouped FALLBACK"] = fallback_point(mid, rc)
    return p
