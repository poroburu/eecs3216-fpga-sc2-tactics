"""SC2-independent pieces of the demo loop: squad assignment, reply -> order mapping, KEY unit edits.

Units are duck-typed: anything with ``tag``, ``position.x``, ``position.y`` (and ``is_idle`` /
``health`` where noted) works, so burnysc2 ``Unit`` objects and the test fakes are interchangeable.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Sequence

from .protocol import (
    Snapshot, Reply, MAX_UNITS, COORD_MAX, NO_TARGET, SQ_REGROUP, SQ_FALLBACK, SQ_HOLD, UNIT_ROACH, OP_ADD,
)

Q = 16                 # Q7.4 fixed point: 1/16 map unit
SPLIT_LOOPS = 32       # --split-demo: game loops spent pulling a fresh spawn apart
NEW_SPAWN_MIN = 4      # unexplained new Marines at or above this count are a fresh spawn, not reinforcements
HOLD_DEADBAND = 24     # 1.5 map units (Q7.4): HOLD points closer than this to the last HOLD point given, or
                       # to a Marine already holding, are not re-ordered. In HOLD the board reports the leading
                       # squad's live centroid; ordering every Marine onto it each step makes them jostle,
                       # which moves the centroid, which re-orders them: a slow creep. FALLBACK retreat
                       # points get no deadband: a short step (clamped at the arena edge) must still be
                       # taken, or the squad never reaches the corner and never makes its last stand.


def q(v: float) -> int:
    return max(0, min(COORD_MAX, round(v * Q)))


def _xy(u) -> tuple[float, float]:
    return (u.position.x, u.position.y)


class SquadAssigner:
    """Keeps every Marine in Squad A (0) or B (1) across steps.

    New Marines are reinforcements when the host itself created them with a KEY0 edit (they join the
    squad the edit was made for), or when fewer than ``NEW_SPAWN_MIN`` appear while a squad already
    exists (they top up the smaller squad).
    Otherwise they are a fresh spawn and are split by Y: upper half to A, lower half to B.
    """
    def __init__(self):
        self.squad_of: dict[int, int] = {}
        self.pending_adds = 0          # Marines requested via debug_create_unit, not yet seen
        self.pending_squad = None      # the squad they join (None: top up the smaller squad)

    def expect_added(self, n: int, squad: int | None = None):
        self.pending_adds += max(0, n)
        self.pending_squad = squad

    def _top_up(self, units):
        for u in units:
            sizes = [sum(1 for sq in self.squad_of.values() if sq == i) for i in (0, 1)]
            self.squad_of[u.tag] = 0 if sizes[0] <= sizes[1] else 1

    def assign(self, marines: Sequence[Any]) -> tuple[list[int], bool]:
        """Returns (squad per Marine, fresh_spawn). fresh_spawn starts the --split-demo manoeuvre."""
        alive = {m.tag for m in marines}
        self.squad_of = {tag: sq for tag, sq in self.squad_of.items() if tag in alive}
        unassigned = [m for m in marines if m.tag not in self.squad_of]
        fresh = False
        if unassigned and self.squad_of and self.pending_adds:
            k = min(self.pending_adds, len(unassigned))
            if self.pending_squad is None:
                self._top_up(unassigned[:k])
            else:
                for u in unassigned[:k]:
                    self.squad_of[u.tag] = self.pending_squad
            self.pending_adds -= k
            unassigned = unassigned[k:]
        if unassigned and len(unassigned) < NEW_SPAWN_MIN and self.squad_of:
            self._top_up(unassigned)
        elif unassigned:
            by_y = sorted(unassigned, key=lambda u: (-u.position.y, u.tag))
            half = len(by_y) // 2
            for idx, m in enumerate(by_y):
                self.squad_of[m.tag] = 0 if idx < half else 1
            fresh = len(unassigned) >= NEW_SPAWN_MIN
            self.pending_adds = 0
        return [self.squad_of[m.tag] for m in marines], fresh


def split_points(marines, squads) -> list[tuple[float, float]]:
    """--split-demo move targets: Squad A to y=32.5, Squad B to y=23, both 1.5 units left (x >= 24)."""
    return [(max(24.0, m.position.x - 1.5), 32.5 if sq == 0 else 23.0) for m, sq in zip(marines, squads)]


@dataclass
class Frame:
    """What the board sees this step, plus how Marines it cannot see map onto ones it can."""
    snapshot: Snapshot
    marines: list            # the (up to 16) Marines sent, in request order
    enemies: list            # the (up to 16) enemies sent, in request order
    extras: list = field(default_factory=list)        # Marines beyond MAX_UNITS
    extra_proxy: list[int] = field(default_factory=list)   # index into `marines` each extra copies
    truncated: bool = False


def build_frame(snap_id: int, reach: float, marines, enemies, squads=None, max_units: int = MAX_UNITS) -> Frame:
    """Quantise units into a request. Marines past ``max_units`` copy the decision of the nearest
    sent Marine in the same squad (any squad if theirs was not sent) instead of idling."""
    truncated = len(marines) > max_units or len(enemies) > max_units
    sent, extras = list(marines[:max_units]), list(marines[max_units:])
    sent_sq = None if squads is None else list(squads[:max_units])
    extra_sq = None if squads is None else list(squads[max_units:])
    en = list(enemies[:max_units])
    proxy = []
    for k, m in enumerate(extras):
        cands = [i for i in range(len(sent)) if sent_sq is None or sent_sq[i] == extra_sq[k]] or list(range(len(sent)))
        mx, my = _xy(m)
        proxy.append(min(cands, key=lambda i: ((_xy(sent[i])[0] - mx) ** 2 + (_xy(sent[i])[1] - my) ** 2, i)))
    snap = Snapshot(
        snap_id & 0xFF, min(65535, int((reach * Q) ** 2)),
        [(q(m.position.x), q(m.position.y)) for m in sent],
        [(q(e.position.x), q(e.position.y), min(255, int(e.health + e.shield))) for e in en],
        squads=sent_sq,
    )
    return Frame(snap, sent, en, extras, proxy, truncated)


@dataclass(frozen=True)
class Order:
    unit: Any
    kind: str                       # "move" or "attack"
    point: tuple[float, float] | None = None
    target: Any = None


def _decision(reply: Reply, sq: int | None, t: int):
    """(dedup key, kind, arg) for one Marine, or None for no order."""
    if reply.is_v2 and sq is not None:
        st = reply.state_a if sq == 0 else reply.state_b
        if st in (SQ_REGROUP, SQ_FALLBACK, SQ_HOLD):
            rx, ry = reply.rally_a if sq == 0 else reply.rally_b
            name = {SQ_REGROUP: "REGROUP", SQ_FALLBACK: "FALLBACK", SQ_HOLD: "HOLD"}[st]
            key = ("REGROUP", rx >> 3, ry >> 3) if st == SQ_REGROUP else (name, rx, ry)
            return key, "move", (rx / Q, ry / Q)
    if t == NO_TARGET:
        return None
    return ("ATK", t), "attack", t


def plan_orders(reply: Reply, frame: Frame, prev: dict) -> list[Order]:
    """Map a reply onto Marine orders, skipping ones already given (``prev`` is updated in place).
    REGROUP and ATTACK orders are re-issued to idle Marines; FALLBACK points are given once each.
    A HOLD point is given once on entering HOLD (replacing any retreat or attack still under way),
    then not again for a point within HOLD_DEADBAND of the last HOLD point, nor to a Marine already
    holding within HOLD_DEADBAND of the new point."""
    squads = frame.snapshot.squads
    units = list(frame.marines) + list(frame.extras)
    src = list(range(len(frame.marines))) + list(frame.extra_proxy)
    out = []
    for m, i in zip(units, src):
        d = _decision(reply, None if squads is None else squads[i], reply.targets[i])
        if d is None:
            continue
        key, kind, arg = d
        if kind == "attack":
            e = frame.enemies[arg]
            key = ("ATK", e.tag)
            if prev.get(m.tag) != key or m.is_idle:
                out.append(Order(m, "attack", target=e)); prev[m.tag] = key
        elif key[0] == "REGROUP":
            if prev.get(m.tag) != key or m.is_idle:
                out.append(Order(m, "move", point=arg)); prev[m.tag] = key
        elif key[0] == "FALLBACK":
            if prev.get(m.tag) != key:
                out.append(Order(m, "move", point=arg)); prev[m.tag] = key
        else:                                          # HOLD position
            last = prev.get(m.tag)
            holding = last is not None and last[0] == "HOLD"
            near_last = holding and max(abs(last[1] - key[1]), abs(last[2] - key[2])) < HOLD_DEADBAND
            mx, my = _xy(m)
            on_spot = holding and max(abs(q(mx) - key[1]), abs(q(my) - key[2])) < HOLD_DEADBAND
            if not near_last:
                if not on_spot:
                    out.append(Order(m, "move", point=arg))
                prev[m.tag] = key
    return out


@dataclass(frozen=True)
class Edit:
    roach: bool
    add: bool
    n: int                                  # units actually added/removed (0 = nothing to do)
    anchor: tuple[float, float] | None = None
    kill_tags: tuple = ()
    squad: int | None = None                # Marines added: the squad they join

    @property
    def label(self) -> str:
        unit = ("Roach" if self.n == 1 else "Roaches") if self.roach else ("Marine" if self.n == 1 else "Marines")
        return f"{'add' if self.add else 'remove'} {self.n} {unit}"


def plan_edit(reply: Reply, marines, enemies, max_units: int = MAX_UNITS, squads=None) -> Edit:
    """KEY0/KEY1 edits reported by the board: add units (never past ``max_units``), or remove the
    healthiest units (never the last one, which would end the round). Roaches are added at the
    Roaches' centroid. Marines join the smaller squad (A on a tie) and are added at its centroid;
    ``squads`` gives each Marine's squad (None: one group, added at the Marines' centroid)."""
    roach = reply.ev_unit == UNIT_ROACH
    group = list(enemies if roach else marines)
    if reply.ev_op == OP_ADD:
        n = max(0, min(reply.ev_cnt, max_units - len(group)))
        if n == 0 or not group:
            return Edit(roach, True, 0)
        squad = None
        if not roach and squads is not None:
            sizes = [sum(1 for q in squads if q == i) for i in (0, 1)]
            squad = 0 if sizes[0] <= sizes[1] else 1
            members = [m for m, q in zip(marines, squads) if q == squad]
            group = members or group          # an empty squad starts at the Marines' centroid
        anchor = (sum(u.position.x for u in group) / len(group), sum(u.position.y for u in group) / len(group))
        return Edit(roach, True, n, anchor=anchor, squad=squad)
    group.sort(key=lambda u: (-u.health, u.tag))
    n = max(0, min(reply.ev_cnt, len(group) - 1))
    return Edit(roach, False, n, kill_tags=tuple(u.tag for u in group[:n]))
