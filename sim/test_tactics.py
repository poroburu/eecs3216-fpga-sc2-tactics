"""Tests for host/sc2fpga/tactics.py and the SC2-free surface of host/sc2_demo.py."""
import importlib.util
import sys
import unittest
from dataclasses import dataclass
from pathlib import Path

from host.sc2fpga.protocol import Reply, OK, NO_TARGET, SQ_ATTACK, SQ_REGROUP, SQ_FALLBACK, SQ_HOLD, \
    UNIT_MARINE, UNIT_ROACH, OP_ADD, OP_REMOVE, MAX_UNITS
from host.sc2fpga.tactics import SquadAssigner, build_frame, plan_orders, plan_edit, split_points, Q

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class P:
    x: float
    y: float


@dataclass
class U:
    tag: int
    position: P
    health: float = 45
    shield: float = 0
    is_idle: bool = False


def marines(n, x=30.0, y=28.0, tag0=1, dy=0.5):
    return [U(tag0 + k, P(x, y + dy * k)) for k in range(n)]


def v2_reply(n, state_a=SQ_ATTACK, state_b=SQ_ATTACK, targets=None, rally_a=(480, 400), rally_b=(640, 400), **kw):
    return Reply(1, OK, 1, targets if targets is not None else [0] * n, 10, is_v2=True, regroup_en=1,
                 state_a=state_a, state_b=state_b, rally_a=rally_a, rally_b=rally_b, **kw)


class SquadAssignerTests(unittest.TestCase):
    def test_fresh_spawn_splits_by_y(self):
        a = SquadAssigner()
        ms = marines(9)
        sq, fresh = a.assign(ms)
        self.assertTrue(fresh)
        self.assertEqual(sq.count(0), 4)                               # upper half (by -y) -> A
        self.assertTrue(all(sq[i] == 0 for i in range(5, 9)))          # highest y are tags 6..9

    def test_small_reinforcement_tops_up_smaller_squad(self):
        a = SquadAssigner()
        ms = marines(9)
        a.assign(ms)
        sq, fresh = a.assign(ms + marines(2, tag0=100))
        self.assertFalse(fresh)
        self.assertEqual((sq.count(0), sq.count(1)), (6, 5))              # 4/5 -> 5/5 -> 6/5 (ties go to A)

    def test_key_add_of_four_or_more_is_not_a_fresh_spawn(self):
        a = SquadAssigner()
        ms = marines(8)
        a.assign(ms)
        a.expect_added(5)
        sq, fresh = a.assign(ms + marines(5, tag0=100))
        self.assertFalse(fresh, "KEY0 add must not re-trigger the split manoeuvre")
        self.assertEqual(sorted((sq.count(0), sq.count(1))), [6, 7])
        self.assertEqual(a.pending_adds, 0)

    def test_unexplained_wave_spawn_still_splits(self):
        a = SquadAssigner()
        ms = marines(8)
        a.assign(ms)
        sq, fresh = a.assign(ms + marines(6, tag0=100))
        self.assertTrue(fresh)

    def test_dead_units_forgotten(self):
        a = SquadAssigner()
        ms = marines(9)
        a.assign(ms)
        a.assign(ms[:3])
        self.assertEqual(set(a.squad_of), {1, 2, 3})

    def test_split_points(self):
        ms = [U(1, P(30, 28)), U(2, P(24.5, 28))]
        self.assertEqual(split_points(ms, [0, 1]), [(28.5, 32.5), (24.0, 23.0)])


class FrameTests(unittest.TestCase):
    def test_quantisation(self):
        fr = build_frame(257, 5.875, [U(1, P(30.0, 28.03))], [U(9, P(31, 28), health=144.6, shield=0)], [0])
        self.assertEqual(fr.snapshot.snap, 1)
        self.assertEqual(fr.snapshot.friends, [(480, 448)])
        self.assertEqual(fr.snapshot.enemies, [(496, 448, 144)])
        self.assertEqual(fr.snapshot.reach2, 8836)
        self.assertFalse(fr.truncated)

    def test_more_than_16_marines_copy_nearest_squadmate(self):
        ms = marines(20)
        squads = [0] * 10 + [1] * 10
        fr = build_frame(1, 5.875, ms, [U(99, P(35, 28))], squads)
        self.assertTrue(fr.truncated)
        self.assertEqual(len(fr.marines), MAX_UNITS)
        self.assertEqual([m.tag for m in fr.extras], [17, 18, 19, 20])
        self.assertEqual(fr.extra_proxy, [15, 15, 15, 15])             # nearest sent Squad B Marine
        orders = plan_orders(v2_reply(16), fr, {})
        self.assertEqual(len(orders), 20, "extras must not idle")
        self.assertTrue(all(o.kind == "attack" and o.target.tag == 99 for o in orders))

    def test_extra_whose_squad_was_not_sent_uses_any_marine(self):
        ms = marines(17)
        fr = build_frame(1, 5.875, ms, [U(99, P(35, 28))], [0] * 16 + [1])
        self.assertEqual(fr.extra_proxy, [15])


class OrderTests(unittest.TestCase):
    def setUp(self):
        self.ms = marines(4)
        self.en = [U(50, P(40, 28)), U(51, P(41, 28))]
        self.fr = build_frame(1, 5.875, self.ms, self.en, [0, 0, 1, 1])

    def test_attack_orders_and_dedup(self):
        prev = {}
        o = plan_orders(v2_reply(4, targets=[0, 1, NO_TARGET, 1]), self.fr, prev)
        self.assertEqual([(x.unit.tag, x.target.tag) for x in o], [(1, 50), (2, 51), (4, 51)])
        self.assertEqual(plan_orders(v2_reply(4, targets=[0, 1, NO_TARGET, 1]), self.fr, prev), [])
        self.ms[0].is_idle = True                                      # idle units get the order again
        self.assertEqual([x.unit.tag for x in plan_orders(v2_reply(4, targets=[0, 1, NO_TARGET, 1]), self.fr, prev)], [1])

    def test_regroup_and_fallback_moves(self):
        prev = {}
        o = plan_orders(v2_reply(4, state_a=SQ_REGROUP, state_b=SQ_FALLBACK), self.fr, prev)
        self.assertEqual([(x.kind, x.point) for x in o],
                         [("move", (480 / Q, 400 / Q))] * 2 + [("move", (640 / Q, 400 / Q))] * 2)
        for m in self.ms:
            m.is_idle = True
        o = plan_orders(v2_reply(4, state_a=SQ_REGROUP, state_b=SQ_FALLBACK), self.fr, prev)
        self.assertEqual([x.unit.tag for x in o], [1, 2], "REGROUP re-issued to idle units, FALLBACK given once")

    def test_fallback_hold_point_deadband(self):
        """Holding out of range, the hold point (a live centroid) drifts a little each step: no new
        orders for that, and none for Marines already standing on it. A retreat step (6 units) passes."""
        ms = marines(4, x=20.0, y=20.0, dy=0.25)                      # all within 1.5 units of (20, 20)
        far = marines(2, x=24.0, y=20.0, tag0=10)
        fr = build_frame(1, 5.875, ms + far, self.en, [0] * 6)
        hold = lambda x, y: v2_reply(6, state_a=SQ_HOLD, rally_a=(round(x * Q), round(y * Q)))
        prev = {}
        for m in ms:
            prev[m.tag] = ("HOLD", q20 := round(20.0 * Q), q20)       # already holding there
        o = plan_orders(hold(20.0, 20.0), fr, prev)
        self.assertEqual([x.unit.tag for x in o], [10, 11], "Marines already holding on the point get no order")
        self.assertEqual(plan_orders(hold(20.5, 20.25), fr, prev), [], "a small drift is not re-ordered")
        self.assertEqual(plan_orders(hold(21.25, 20.0), fr, prev), [], "nor several small drifts in a row")
        o = plan_orders(hold(14.0, 20.0), fr, prev)                    # the hold point jumps: everyone moves
        self.assertEqual(len(o), 6)
        self.assertTrue(all(x.point == (14.0, 20.0) for x in o))

    def test_fallback_to_hold_cancels_retreat(self):
        """FALLBACK -> HOLD: a Marine that has just crossed out of range onto the hold point is still
        walking to the old retreat point, so it gets the hold move (which stops it there)."""
        m = marines(1, x=31.0, y=28.0)
        fr = build_frame(1, 5.875, m, self.en, [0])
        prev = {}
        plan_orders(v2_reply(1, state_a=SQ_FALLBACK, rally_a=(36 * Q, 28 * Q)), fr, prev)
        o = plan_orders(v2_reply(1, state_a=SQ_HOLD, rally_a=(31 * Q, 28 * Q)), fr, prev)
        self.assertEqual([(x.kind, x.point) for x in o], [("move", (31.0, 28.0))])

    def test_short_fallback_step_is_taken(self):
        """A retreat point clamped at the arena edge can be only ~1 unit from the last one: still ordered,
        so the squad reaches the corner (and its last stand) instead of stopping short."""
        m = marines(1, x=40.6, y=33.5)
        fr = build_frame(1, 5.875, m, self.en, [0])
        prev = {}
        plan_orders(v2_reply(1, state_a=SQ_FALLBACK, rally_a=(round(40.6 * Q), round(33.5 * Q))), fr, prev)
        o = plan_orders(v2_reply(1, state_a=SQ_FALLBACK, rally_a=(round(41.5 * Q), round(33.5 * Q))), fr, prev)
        self.assertEqual(len(o), 1)

    def test_attack_to_hold_moves_every_marine(self):
        """ATTACK -> HOLD: Marines standing on the hold point are still attacking, so all get the move."""
        ms = marines(4, x=20.0, y=20.0, dy=0.25)
        fr = build_frame(1, 5.875, ms, self.en, [0] * 4)
        prev = {}
        plan_orders(v2_reply(4, targets=[0] * 4), fr, prev)                         # attacking
        o = plan_orders(v2_reply(4, state_a=SQ_HOLD, rally_a=(320, 320)), fr, prev)  # hold at (20, 20)
        self.assertEqual([(x.unit.tag, x.kind) for x in o], [(m.tag, "move") for m in ms])
        self.assertEqual(plan_orders(v2_reply(4, state_a=SQ_HOLD, rally_a=(322, 320)), fr, prev), [])

    def test_v1_reply_ignores_squads(self):
        fr = build_frame(1, 5.875, self.ms, self.en, None)
        r = Reply(1, OK, 0, [1, 1, 0, 0], 10)
        self.assertEqual([x.target.tag for x in plan_orders(r, fr, {})], [51, 51, 50, 50])


class EditTests(unittest.TestCase):
    def test_add_marines_at_centroid_capped(self):
        ms = [U(1, P(10, 20)), U(2, P(20, 30))]
        e = plan_edit(v2_reply(2, ev_unit=UNIT_MARINE, ev_op=OP_ADD, ev_cnt=3), ms, [])
        self.assertEqual((e.add, e.roach, e.n, e.anchor, e.label), (True, False, 3, (15.0, 25.0), "add 3 Marines"))
        e = plan_edit(v2_reply(2, ev_unit=UNIT_MARINE, ev_op=OP_ADD, ev_cnt=7), marines(14), [])
        self.assertEqual(e.n, 2)

    def test_add_marines_join_the_smaller_squad_at_its_centroid(self):
        ms = [U(1, P(10, 20)), U(2, P(12, 20)), U(3, P(30, 30)), U(4, P(30, 32)), U(5, P(32, 31))]
        e = plan_edit(v2_reply(2, ev_unit=UNIT_MARINE, ev_op=OP_ADD, ev_cnt=3), ms, [], squads=[0, 0, 1, 1, 1])
        self.assertEqual((e.squad, e.anchor, e.n), (0, (11.0, 20.0), 3))     # A (2) is smaller than B (3)
        e = plan_edit(v2_reply(2, ev_unit=UNIT_MARINE, ev_op=OP_ADD, ev_cnt=1), ms[:4], [], squads=[0, 0, 1, 1])
        self.assertEqual((e.squad, e.anchor), (0, (11.0, 20.0)))             # tie: A
        e = plan_edit(v2_reply(2, ev_unit=UNIT_MARINE, ev_op=OP_ADD, ev_cnt=1), ms[2:], [], squads=[1, 1, 1])
        self.assertEqual((e.squad, e.anchor), (0, (92 / 3, 31.0)))           # empty A starts at the group

    def test_key_add_joins_the_requested_squad(self):
        a = SquadAssigner()
        ms = marines(8)
        sq, _ = a.assign(ms)
        a.expect_added(3, 1)
        sq, fresh = a.assign(ms + marines(3, tag0=100))
        self.assertFalse(fresh)
        self.assertEqual(sq[-3:], [1, 1, 1])

    def test_remove_roaches_healthiest_first_never_last(self):
        en = [U(5, P(0, 0), health=10), U(6, P(0, 0), health=145), U(7, P(0, 0), health=90)]
        e = plan_edit(v2_reply(1, ev_unit=UNIT_ROACH, ev_op=OP_REMOVE, ev_cnt=7), [], en)
        self.assertEqual((e.n, e.kill_tags, e.label), (2, (6, 7), "remove 2 Roaches"))
        e = plan_edit(v2_reply(1, ev_unit=UNIT_ROACH, ev_op=OP_REMOVE, ev_cnt=1), [], en[:1])
        self.assertEqual(e.n, 0)


class DemoModuleTests(unittest.TestCase):
    def test_sc2_demo_imports_without_sc2(self):
        spec = importlib.util.spec_from_file_location("sc2_demo_under_test", ROOT / "host/sc2_demo.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertNotIn("sc2.bot_ai", sys.modules)
        a = mod.parse_args(["--port", "model", "--two-squads", "--seed", "4"])
        self.assertEqual((a.port, a.two_squads, a.seed, a.timeout), ("model", True, 4, 5.0))
        rec = mod.log_record(8, build_frame(1, 5.875, marines(1), [U(9, P(31, 28))], [0]).snapshot,
                             v2_reply(1, last_a=True), 0.001)
        self.assertEqual((rec["targets"], rec["last_a"], rec["mode"], rec["squads"]), ([0], True, "TUNED", [0]))


if __name__ == "__main__":
    unittest.main()
