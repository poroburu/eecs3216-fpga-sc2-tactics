"""Tests for host/sc2fpga/scenario.py (layout loading and planning, no SC2 needed)."""
import json
import tempfile
import unittest
from pathlib import Path

from host.sc2fpga import scenario as sc
from test_tactics import U, P

ROOT = Path(__file__).resolve().parent.parent


def map_units(marine_x=41.33, roach_x=26.16, roach_y0=23.84):
    """The DefeatRoaches spawn as observed for seed 1: 9 Marines in a column, 4 Roaches in a column."""
    ms = [U(100 + k, P(marine_x, 22.2 + k)) for k in range(9)]
    rs = [U(200 + k, P(roach_x, roach_y0 + k), health=145) for k in range(4)]
    return ms, rs


class LayoutTests(unittest.TestCase):
    def test_committed_layouts_load(self):
        names = sorted(p.stem for p in (ROOT / "scenarios").glob("*.json"))
        self.assertEqual(names, ["both_weak", "regroup_wide", "regroup_wide_4", "regroup_wins", "reinforce", "safe_hold", "state_tour", "strong_a"])
        for n in names:
            lay = sc.Layout.load(ROOT / f"scenarios/{n}.json")
            self.assertEqual(lay.name, n)

    def test_new_comparison_layouts_plan_cleanly(self):
        for n in ("regroup_wide", "regroup_wide_4", "safe_hold"):
            lay = sc.Layout.load(ROOT / f"scenarios/{n}.json")
            for kw in ({}, dict(marine_x=27.5, roach_x=41.86), dict(roach_y0=29.0)):
                with self.subTest(n=n, kw=kw):
                    self.assertEqual(sc.plan(lay, *map_units(**kw)).problems(), [])
        self.assertEqual((sc.Layout.load(ROOT / "scenarios/safe_hold.json").reinforce_loop,
                          sc.Layout.load(ROOT / "scenarios/safe_hold.json").reinforce_n), (240, 3))

    def test_keys_reinforce_drops_the_timer_only(self):
        ref = sc.Layout.load(ROOT / "scenarios/safe_hold.json")
        keys = ref.manual_reinforce()
        self.assertEqual((ref.reinforce_loop, ref.reinforce_n), (240, 3))    # the recorded comparison keeps it
        self.assertEqual((keys.reinforce_loop, keys.reinforce_n), (None, 0))
        self.assertEqual((keys.roaches, keys.squad_a, keys.squad_b, keys.dy),
                         (ref.roaches, ref.squad_a, ref.squad_b, ref.dy))
        self.assertIn("KEY0", keys.screen_on)
        self.assertIn("KEY0", keys.expect)
        lay = sc.Layout.load(ROOT / "scenarios/state_tour.json")
        self.assertIs(lay.manual_reinforce(), lay)                           # no timer: unchanged

    def test_invalid_layouts_rejected(self):
        bad = [dict(roaches=5, squad_a=dict(n=3, dx=6), squad_b=dict(n=3, dx=14)),
               dict(roaches=4, squad_a=dict(n=5, dx=6), squad_b=dict(n=5, dx=14)),
               dict(roaches=4, squad_a=dict(n=0, dx=6), squad_b=dict(n=3, dx=14))]
        for d in bad:
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                json.dump(dict(name="bad", **d), f)
            with self.subTest(d=d), self.assertRaises(ValueError):
                sc.Layout.load(f.name)


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.lay = sc.Layout.load(ROOT / "scenarios/regroup_wins.json")   # 3 Roaches, A 3, B 5

    def test_trims_to_layout_and_never_kills_a_whole_side(self):
        ms, rs = map_units()
        p = sc.plan(self.lay, ms, rs)
        self.assertEqual(p.side, 1)
        self.assertEqual(len(p.roach_tags), 3)
        self.assertEqual(sorted(p.squad_of.values()), [0] * 3 + [1] * 5)
        self.assertEqual(len(p.kill), 1 + 1)                               # 1 Roach, 1 Marine
        self.assertTrue(set(p.kill).isdisjoint(p.squad_of) and set(p.kill).isdisjoint(p.roach_tags))
        self.assertEqual(p.problems(), [])

    def test_positions_relative_to_roaches_and_mirrored(self):
        ms, rs = map_units()
        right = sc.plan(self.lay, ms, rs)
        ms2, rs2 = map_units(marine_x=27.5, roach_x=41.86)
        left = sc.plan(self.lay, ms2, rs2)
        self.assertEqual(left.side, -1)
        ax_r = min(x for (x, _), t in zip(right.target.values(), right.target) if right.squad_of[t] == 0)
        ax_l = max(x for (x, _), t in zip(left.target.values(), left.target) if left.squad_of[t] == 0)
        self.assertAlmostEqual(ax_r - right.roach_c[0], self.lay.squad_a.dx)
        self.assertAlmostEqual(left.roach_c[0] - ax_l, self.lay.squad_a.dx)

    def test_deterministic(self):
        ms, rs = map_units()
        a, b = sc.plan(self.lay, ms, rs), sc.plan(self.lay, list(reversed(ms)), list(reversed(rs)))
        self.assertEqual((a.squad_of, a.target, a.kill, a.roach_tags), (b.squad_of, b.target, b.kill, b.roach_tags))

    def test_out_of_view_layout_reported(self):
        far = sc.Layout("far", 3, sc.SquadSpec(3, 6.5), sc.SquadSpec(5, 20.0))
        ms, rs = map_units()
        self.assertTrue(any("not pathable" in w or "outside" in w for w in sc.plan(far, ms, rs).problems()))


    def test_demo_layout_squads_apart_and_clean(self):
        """reinforce: per-squad dy puts A and B far apart (more than the 5-unit "together" radius
        plus a visible walk), every spot pathable, everything on the VGA."""
        lay = sc.Layout.load(ROOT / "scenarios/reinforce.json")
        ms, rs = map_units()
        p = sc.plan(lay, ms, rs)
        self.assertEqual(p.problems(), [])
        ca, cb = (sc._centroid([p.target[t] for t in p.target if p.squad_of[t] == q]) for q in (0, 1))
        self.assertGreater(((ca[0] - cb[0]) ** 2 + (ca[1] - cb[1]) ** 2) ** 0.5, 12)
        self.assertAlmostEqual(ca[1] - p.roach_c[1], lay.squad_a.dy, delta=0.25)   # 5 Marines: uneven last row


class GeometryTests(unittest.TestCase):
    def test_view_bounds_match_vga_render(self):
        # vga_render.sv: mx = 368 + x/2, my = 568 - y/2 in 1/16 units; map rows are y = 24..419
        self.assertEqual(sc.VIEW_X, (368 / 16, (368 + 639 // 2) / 16))
        self.assertEqual(sc.VIEW_Y, ((568 - 419 // 2) / 16, (568 - 24 // 2) / 16))

    def test_safe_dy_keeps_fallback_on_screen(self):
        for ry in [x / 10 for x in range(230, 330)]:
            dy = sc.safe_dy(ry, 0.5)
            c = (34.0, ry + dy)
            self.assertTrue(sc.in_view(sc.fallback_point(c, (26.0, ry))), ry)

    def test_fallback_point(self):
        self.assertEqual(sc.fallback_point((30, 28), (26, 25)), (36, 33.5))      # clamped to the arena
        self.assertEqual(sc.fallback_point((30, 25), (36, 25)), (24, 25))


if __name__ == "__main__":
    unittest.main()
