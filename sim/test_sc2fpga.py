"""Unit tests for the demo's host package (host/sc2fpga): protocol, targeting, Lanchester FSM, vectors.

Run from the repo root:  python3 -m unittest discover -s sim -p 'test_*.py' -v
"""
import random
import tempfile
import unittest
from pathlib import Path

from host.sc2fpga.protocol import (
    Snapshot, Reply, encode_request, decode_request, encode_reply, decode_reply, reply_length, checksum,
    REQ_SYNC, REQ_SYNC_V2, MAX_UNITS, COORD_MAX, NO_TARGET, CLOSEST, FOCUS,
    OK, BAD_CHECKSUM, BAD_COUNT, TIMEOUT, BAD_RANGE, SQ_ATTACK, SQ_REGROUP, SQ_FALLBACK, SQ_HOLD,
)
from host.sc2fpga.reference import (
    select_targets, expected_cycles, expected_reply, reply_for_bytes, threshold, LanchesterState,
    K_MARINE, K_ROACH, HYST_MARGIN, FB_TIMEOUT, FALLBACK_STEP, ARENA_Y,
)
from host.sc2fpga.transport import Model
from host.sc2fpga import vectors

ROOT = Path(__file__).resolve().parent.parent
REACH2 = vectors.REACH2


def rand_snapshot(rng, v2=False, nf=None, ne=None, spread=None):
    nf = rng.randint(0, MAX_UNITS) if nf is None else nf
    ne = rng.randint(0, MAX_UNITS) if ne is None else ne
    spread = spread or rng.choice([20, 200, COORD_MAX])
    cx, cy = rng.randint(0, COORD_MAX), rng.randint(0, COORD_MAX)
    pt = lambda: (min(COORD_MAX, max(0, cx + rng.randint(-spread, spread))),
                  min(COORD_MAX, max(0, cy + rng.randint(-spread, spread))))
    hp_pool = [rng.randint(0, 255) for _ in range(3)]
    return Snapshot(rng.randint(0, 255), rng.choice([REACH2, rng.randint(0, 65535)]),
                    [pt() for _ in range(nf)], [(*pt(), rng.choice(hp_pool)) for _ in range(ne)],
                    squads=[rng.randint(0, 1) for _ in range(nf)] if v2 else None)


def rand_v2_reply(rng, status=OK):
    n = rng.randint(0, MAX_UNITS)
    u = lambda: rng.randint(0, 65535)
    return Reply(
        snap=rng.randint(0, 255), status=status, policy=rng.randint(0, 1),
        targets=[rng.choice([NO_TARGET, rng.randint(0, 15)]) for _ in range(n)], cycles=u(),
        is_v2=True, regroup_en=rng.randint(0, 1), cautious=rng.randint(0, 1), reckless=rng.randint(0, 1),
        state_a=rng.randint(0, 3), state_b=rng.randint(0, 3), together=bool(rng.randint(0, 1)),
        rally_a=(u(), u()), rally_b=(u(), u()), p_a=u(), p_b=u(), p_ab=u(), p_e=u(),
        last_a=bool(rng.randint(0, 1)), last_b=bool(rng.randint(0, 1)),
        ev_unit=rng.randint(0, 1), ev_op=rng.randint(0, 1), ev_cnt=rng.randint(0, 7),
    )


class ProtocolTests(unittest.TestCase):
    def test_request_round_trip_v1_v2(self):
        rng = random.Random(1)
        for k in range(300):
            s = rand_snapshot(rng, v2=bool(k & 1))
            raw = encode_request(s)
            self.assertEqual(raw[0], REQ_SYNC_V2 if s.is_v2 else REQ_SYNC)
            self.assertEqual(len(raw), 7 + (5 if s.is_v2 else 4) * len(s.friends) + 5 * len(s.enemies))
            self.assertEqual(raw[-1], checksum(raw[1:-1]))
            self.assertEqual(decode_request(raw), s)

    def test_v1_reply_round_trip(self):
        rng = random.Random(2)
        for _ in range(200):
            n = rng.randint(0, MAX_UNITS)
            r = Reply(rng.randint(0, 255), rng.randint(0, 4), rng.randint(0, 1),
                      [rng.randint(0, 255) for _ in range(n)], rng.randint(0, 65535))
            raw = encode_reply(r)
            self.assertEqual(len(raw), reply_length(n))
            self.assertEqual(decode_reply(raw), r)

    def test_v2_ok_reply_round_trip_all_flag_and_meta_bits(self):
        rng = random.Random(3)
        for _ in range(500):
            r = rand_v2_reply(rng)
            raw = encode_reply(r)
            self.assertEqual(len(raw), reply_length(len(r.targets), v2=True))
            self.assertEqual(decode_reply(raw), r)

    def test_v2_flag_and_meta_bit_positions(self):
        r = Reply(9, OK, 1, [0], 7, is_v2=True, regroup_en=1, cautious=0, reckless=1,
                  last_a=True, last_b=False, ev_unit=1, ev_op=0, ev_cnt=5,
                  state_a=SQ_FALLBACK, state_b=SQ_REGROUP, together=True)
        raw = encode_reply(r)
        self.assertEqual(raw[3], 0b0101_1011)                      # {last_b,last_a,ev_op,ev_unit,reck,caut,rg,pol}
        self.assertEqual(raw[6], (5 << 5) | (1 << 4) | (SQ_REGROUP << 2) | SQ_FALLBACK)

    def test_v2_error_reply_clears_event_bits_and_trailer(self):
        rng = random.Random(4)
        for status in (BAD_CHECKSUM, BAD_COUNT, TIMEOUT, BAD_RANGE):
            r = rand_v2_reply(rng, status)
            r.targets = []
            raw = encode_reply(r)
            self.assertEqual(raw[3] >> 4, 0)
            self.assertEqual(raw[5:5 + 17], bytes(17))                 # n = 0: trailer starts after n
            d = decode_reply(raw)
            self.assertEqual((d.status, d.policy, d.regroup_en, d.cautious, d.reckless, d.ev_cnt),
                             (status, r.policy, r.regroup_en, r.cautious, r.reckless, 0))

    def test_decode_reply_rejects_corruption(self):
        good = encode_reply(rand_v2_reply(random.Random(5)))
        bad_chk = bytearray(good); bad_chk[-1] ^= 1
        bad_sync = bytearray(good); bad_sync[0] = 0x00
        for b in (bytes(bad_chk), bytes(bad_sync), good[:-1], good + b"\x00"):
            with self.assertRaises(ValueError):
                decode_reply(b)


class TargetingTests(unittest.TestCase):
    def check_properties(self, s):
        for policy in (CLOSEST, FOCUS):
            targets = select_targets(s, policy)
            self.assertEqual(len(targets), len(s.friends))
            for (fx, fy), t in zip(s.friends, targets):
                if not s.enemies:
                    self.assertEqual(t, NO_TARGET)
                    continue
                d2 = [(fx - ex) ** 2 + (fy - ey) ** 2 for ex, ey, _ in s.enemies]
                in_range = [j for j, d in enumerate(d2) if d <= s.reach2]
                if policy == CLOSEST or not in_range:
                    best = min(d2)
                    self.assertEqual(d2[t], best)
                    self.assertEqual(t, d2.index(best), "distance ties go to the lowest index")
                else:
                    self.assertIn(t, in_range)
                    hp = min(s.enemies[j][2] for j in in_range)
                    self.assertEqual(s.enemies[t][2], hp, "FOCUS picks the lowest-HP enemy in range")
                    tied = [j for j in in_range if s.enemies[j][2] == hp]
                    self.assertEqual(t, min(tied, key=lambda j: (d2[j], j)), "HP ties: nearest, then lowest index")

    def test_random_snapshots(self):
        rng = random.Random(6)
        for _ in range(2000):
            self.check_properties(rand_snapshot(rng))

    def test_deterministic_ties(self):
        s = Snapshot(1, REACH2, [(500, 500)], [(520, 500, 90), (480, 500, 90), (500, 520, 90)])
        self.assertEqual(select_targets(s, CLOSEST), [0])
        self.assertEqual(select_targets(s, FOCUS), [0])
        self.assertEqual(select_targets(s, FOCUS), select_targets(s, FOCUS))

    def test_range_boundary_is_inclusive(self):
        s = Snapshot(1, 94 ** 2, [(500, 500)], [(594, 500, 100), (500, 595, 10)])
        self.assertEqual(select_targets(s, FOCUS), [0])                 # 95 away is out of range despite lower HP

    def test_cycles(self):
        self.assertEqual(expected_cycles(Snapshot(0, 0, [(0, 0)] * 3, [])), 1)
        self.assertEqual(expected_cycles(Snapshot(0, 0, [], [(0, 0, 0)])), 1)
        self.assertEqual(expected_cycles(Snapshot(0, 0, [(0, 0)] * 3, [(0, 0, 0)] * 4)), 3 * 4 + 2)


def two_squads(na, ay, nb, by, ne, x=400, enemy=(900, 520), snap=1):
    fr = [(x + 6 * (k % 3), ay + 6 * (k // 3)) for k in range(na)] + \
         [(x + 6 * (k % 3), by + 6 * (k // 3)) for k in range(nb)]
    en = [(enemy[0] + 10 * k, enemy[1], 145) for k in range(ne)]
    return Snapshot(snap, REACH2, fr, en, squads=[0] * na + [1] * nb)


APART, NEAR = (520, 360), (450, 430)       # squad centroids ~10 vs ~1.25 map units apart


def in_range(na, nb, ne):
    """Squads together, Roaches about 7 map units away (in range), room to retreat (not cornered)."""
    return two_squads(na, NEAR[0], nb, NEAR[1], ne, x=500, enemy=(600, 440))


class LanchesterTests(unittest.TestCase):
    def setUp(self):
        self.lc = LanchesterState()

    def step(self, snap, regroup_en=1, cautious=0, reckless=0):
        from host.sc2fpga.reference import _centroid
        self.lc_centroid_a = _centroid([f for f, q in zip(snap.friends, snap.squads) if q == 0])
        self.lc_centroid_b = _centroid([f for f, q in zip(snap.friends, snap.squads) if q == 1])
        return self.lc.step(snap, FOCUS, regroup_en, cautious, reckless)

    def test_strengths(self):
        r = self.step(two_squads(5, NEAR[0], 3, NEAR[1], 4))
        self.assertEqual((r.p_a, r.p_b, r.p_ab, r.p_e), (25 * K_MARINE, 9 * K_MARINE, 64 * K_MARINE, 16 * K_ROACH))

    def test_strong_squads_attack(self):
        r = self.step(two_squads(6, APART[0], 6, APART[1], 3))     # 36 >= 36 each
        self.assertEqual((r.state_a, r.state_b, r.together), (SQ_ATTACK, SQ_ATTACK, False))

    def test_weak_and_apart_regroup_equal_sizes_a_walks_b_holds(self):
        r = self.step(two_squads(5, APART[0], 5, APART[1], 4))     # 25 < 64 alone, 100 combined
        self.assertEqual((r.state_a, r.state_b), (SQ_REGROUP, SQ_REGROUP))
        self.assertEqual(r.rally_a[1] // 10, APART[1] // 10)       # A walks to B's centroid
        self.assertEqual(r.rally_b[1] // 10, APART[1] // 10)       # B holds at its own centroid

    def test_regroup_smaller_squad_walks_to_larger(self):
        r = self.step(two_squads(5, APART[0], 3, APART[1], 4))     # A 5 > B 3
        self.assertEqual((r.state_a, r.state_b), (SQ_REGROUP, SQ_REGROUP))
        self.assertEqual(r.rally_a[1] // 10, APART[0] // 10)       # A (larger) holds
        self.assertEqual(r.rally_b[1] // 10, APART[0] // 10)       # B walks to A
        self.lc.reset()
        r = self.step(two_squads(3, APART[0], 5, APART[1], 4))     # A 3 < B 5
        self.assertEqual(r.rally_a[1] // 10, APART[1] // 10)       # A walks to B
        self.assertEqual(r.rally_b[1] // 10, APART[1] // 10)       # B holds

    def test_reserve_holds_while_partner_wins_alone(self):
        r = self.step(two_squads(6, APART[0], 3, APART[1], 3))     # A 36 >= 36 attacks; B 9, safe: reserve
        self.assertEqual((r.state_a, r.state_b), (SQ_ATTACK, SQ_HOLD))
        self.assertEqual(r.rally_b[1] // 10, APART[1] // 10)       # B holds at its own centroid

    def test_regroup_towards_attacking_squad_when_in_range(self):
        # Roaches 6 units from B: B is in range, so it joins the attacking A rather than holding
        r = self.step(two_squads(6, 500, 3, 400, 3, x=500, enemy=(500, 304)))
        self.assertEqual((r.state_a, r.state_b), (SQ_ATTACK, SQ_REGROUP))
        self.assertEqual(r.rally_b, self.lc_centroid_a)

    def test_both_regroup_the_squad_in_range_walks(self):
        # A (5) in range, B (3) safe, both too weak alone: A walks to B although it is larger
        self.step(two_squads(5, 440, 3, 200, 0, x=500, enemy=(600, 440)))
        r = self.step(two_squads(5, 440, 3, 200, 3, x=500, enemy=(600, 440)))   # 25, 9 < 36
        self.assertEqual((r.state_a, r.state_b), (SQ_REGROUP, SQ_REGROUP))
        self.assertEqual(r.rally_a, self.lc_centroid_b)            # A (in range) walks to B
        self.assertEqual(r.rally_b, self.lc_centroid_b)            # B (safe) holds

    def test_together_and_strong_enough_attack(self):
        self.step(two_squads(5, APART[0], 5, APART[1], 4))
        r = self.step(two_squads(5, NEAR[0], 5, NEAR[1], 4))
        self.assertTrue(r.together)
        self.assertEqual((r.state_a, r.state_b), (SQ_ATTACK, SQ_ATTACK))

    def test_too_weak_combined_in_range_retreats_away_from_enemy(self):
        # Roaches 7 map units to the +x side (in range). B (4) is larger, so it leads: one step to -x,
        # and to -y away from the Roaches, clamped to the arena edge. A (3) follows B's retreat.
        r = self.step(two_squads(3, NEAR[0], 4, NEAR[1], 4, x=500, enemy=(600, 440)))   # 49 < 64
        self.assertEqual((r.state_a, r.state_b), (SQ_FALLBACK, SQ_FALLBACK))
        cb = self.lc_centroid_b
        self.assertEqual(r.rally_b, (cb[0] - FALLBACK_STEP, ARENA_Y[0]))
        self.assertEqual(r.rally_a, r.rally_b)
        self.assertFalse(r.last_a)

    def test_fallback_out_of_range_holds(self):
        r = self.step(two_squads(3, NEAR[0], 4, NEAR[1], 4))       # Roaches 30 units away
        self.assertEqual(r.state_a, SQ_HOLD)
        self.assertEqual(r.rally_b, self.lc_centroid_b)             # leader B stays put
        self.assertEqual(r.rally_a, r.rally_b)                      # A joins it

    def test_hold_and_fallback_are_separate_states(self):
        # Out of range: HOLD at the leader's centroid. Roaches close in: FALLBACK (retreat point,
        # counting towards the backstop). Out of range again (leashed): back to HOLD, count cleared.
        r = self.step(two_squads(3, NEAR[0], 4, NEAR[1], 4))                        # Roaches 30 units away
        self.assertEqual((r.state_a, r.state_b), (SQ_HOLD, SQ_HOLD))
        self.assertEqual(r.rally_b, self.lc_centroid_b)
        r = self.step(in_range(3, 4, 4))
        self.assertEqual((r.state_a, r.state_b), (SQ_FALLBACK, SQ_FALLBACK))
        self.assertNotEqual(r.rally_b, self.lc_centroid_b)
        self.assertEqual(self.lc.sq[0].fb_cnt, 1)
        r = self.step(two_squads(3, NEAR[0], 4, NEAR[1], 4))
        self.assertEqual((r.state_a, r.state_b, self.lc.sq[0].fb_cnt), (SQ_HOLD, SQ_HOLD, 0))

    def test_retreat_point_follows_the_squad(self):
        first = self.step(two_squads(3, NEAR[0], 4, NEAR[1], 4, x=500, enemy=(600, 440))).rally_a
        later = self.step(two_squads(3, NEAR[0], 4, NEAR[1], 4, x=490, enemy=(600, 440))).rally_a
        self.assertEqual(later[0], first[0] - 10)

    def test_cornered_in_range_last_stand(self):
        # squads against the -x / +y corner, Roaches 4-6 units away: nowhere further to go
        r = self.step(two_squads(3, 540, 4, 540, 4, x=380, enemy=(440, 440)))
        self.assertEqual((r.state_a, r.last_a, r.state_b, r.last_b), (SQ_ATTACK, True, SQ_ATTACK, True))

    def test_last_stand_after_timeout_in_range(self):
        states = [self.step(in_range(3, 4, 4)) for _ in range(FB_TIMEOUT)]   # in range, never cornered
        self.assertTrue(all(r.state_a == SQ_FALLBACK for r in states[:-1]))
        self.assertEqual((states[-1].state_a, states[-1].last_a), (SQ_ATTACK, True))
        r = self.step(in_range(2, 4, 4))                           # casualties do not cancel it
        self.assertEqual((r.state_a, r.last_a), (SQ_ATTACK, True))

    def test_holding_out_of_range_is_safe(self):
        for _ in range(3 * FB_TIMEOUT):
            r = self.step(two_squads(3, NEAR[0], 4, NEAR[1], 4))   # Roaches 30 units away
        self.assertEqual((r.state_a, r.last_a, r.state_b, r.last_b), (SQ_HOLD, False, SQ_HOLD, False))
        self.assertEqual(self.lc.sq[0].fb_cnt, 0)

    def test_reinforcements_while_holding_attack(self):
        self.step(two_squads(3, NEAR[0], 3, NEAR[1], 4))           # 36 < 64, out of range: HOLD
        r = self.step(two_squads(4, NEAR[0], 4, NEAR[1], 4))       # 64 < 64 + 8: still holding
        self.assertEqual(r.state_a, SQ_HOLD)
        r = self.step(two_squads(5, NEAR[0], 4, NEAR[1], 4))       # 81 >= 72: both attack
        self.assertEqual((r.state_a, r.state_b), (SQ_ATTACK, SQ_ATTACK))

    def _into_last_stand(self):
        for _ in range(FB_TIMEOUT):
            r = self.step(in_range(3, 4, 4))
        self.assertTrue(r.last_a and r.last_b)

    def test_new_wave_releases_last_stand(self):
        self._into_last_stand()
        r = self.step(in_range(3, 4, 5))
        self.assertEqual((r.state_a, r.last_a), (SQ_FALLBACK, False))

    def test_reinforcement_releases_last_stand(self):
        self._into_last_stand()
        r = self.step(in_range(4, 4, 4))                           # A grows 3 -> 4: re-evaluated from ATTACK
        self.assertFalse(r.last_a)
        self.assertEqual(r.state_a, SQ_ATTACK)                     # 64 >= 64, no hysteresis when leaving ATTACK
        self.assertTrue(r.last_b)                                  # B did not grow

    def test_hysteresis(self):
        self.step(two_squads(3, NEAR[0], 4, NEAR[1], 4))           # HOLD (out of range)
        r = self.step(two_squads(4, NEAR[0], 4, NEAR[1], 4))       # 64 == P_E but needs P_E + margin
        self.assertEqual(r.state_a, SQ_HOLD)
        r = self.step(two_squads(4, NEAR[0], 5, NEAR[1], 4))       # 81 >= 72
        self.assertEqual(r.state_a, SQ_ATTACK)
        r = self.step(two_squads(4, NEAR[0], 4, NEAR[1], 4))       # in ATTACK, 64 >= 64 holds
        self.assertEqual(r.state_a, SQ_ATTACK)
        self.assertEqual(HYST_MARGIN, 8)

    def test_sw1_off_and_zero_enemy_sync(self):
        r = self.step(two_squads(3, NEAR[0], 4, NEAR[1], 4), regroup_en=0)
        self.assertEqual((r.state_a, r.state_b), (SQ_ATTACK, SQ_ATTACK))
        self._into_last_stand()
        r = self.step(two_squads(3, NEAR[0], 4, NEAR[1], 0))       # zero-enemy sync clears FSM state
        self.assertEqual((r.state_a, r.last_a, self.lc.sq[0].fb_cnt, self.lc.prev_ne), (SQ_ATTACK, False, 0, 0))
        r = self.step(two_squads(3, NEAR[0], 4, NEAR[1], 4))
        self.assertEqual((r.state_a, r.last_a), (SQ_HOLD, False))

    def test_threshold_modes(self):
        self.assertEqual([threshold(64, c, k) for c, k in ((0, 0), (1, 0), (0, 1), (1, 1))], [64, 128, 32, 128])
        r = self.step(two_squads(5, NEAR[0], 5, NEAR[1], 4), cautious=1)
        self.assertEqual(r.state_a, SQ_HOLD)
        lc = LanchesterState()
        r = lc.step(two_squads(3, NEAR[0], 4, NEAR[1], 4), FOCUS, 1, 0, 1)
        self.assertEqual(r.state_a, SQ_ATTACK)

    def test_empty_squad_attacks_and_rallies_on_self(self):
        r = self.step(two_squads(3, NEAR[0], 0, 0, 4))
        self.assertEqual(r.state_b, SQ_ATTACK)
        self.assertEqual(r.state_a, SQ_HOLD)                   # no partner to regroup with


class TransportTests(unittest.TestCase):
    def test_model_matches_reference_over_a_sequence(self):
        rng = random.Random(7)
        m, ref = Model(policy=1, regroup_en=1), LanchesterState()
        for _ in range(200):
            s = rand_snapshot(rng, v2=True, spread=200)
            rep, _ = m.query(s)
            self.assertEqual(rep, ref.step(s, 1, 1))

    def test_reply_for_bytes_errors(self):
        good = encode_request(Snapshot(0x21, REACH2, [(500, 500)], [(510, 500, 145)], squads=[0]))
        bad = bytearray(good); bad[-1] ^= 1
        self.assertEqual(reply_for_bytes(bytes(bad), 1).status, BAD_CHECKSUM)
        self.assertEqual(reply_for_bytes(good[:7], 1).status, TIMEOUT)
        self.assertEqual(reply_for_bytes(bytes([REQ_SYNC_V2, 1, 17]), 1).status, BAD_COUNT)
        self.assertIsNone(reply_for_bytes(b"\x00\x01", 1))
        self.assertEqual(reply_for_bytes(b"\x00" + good, 1).status, OK)    # leading noise skipped
        r = expected_reply(Snapshot(1, REACH2, [(COORD_MAX + 1, 0)], [(0, 0, 0)]), 0)
        self.assertEqual(r.status, BAD_RANGE)


class VectorStalenessTests(unittest.TestCase):
    """The committed vectors must equal what host/gen_vectors.py produces from reference.py."""
    def test_committed_vectors_are_current(self):
        sets = {"directed": vectors.directed(),
                "sc2_trace": vectors.trace_cases(ROOT / "host/vectors/trace_focus_seed3.jsonl"),
                "random": vectors.random_cases(1000),
                "lanchester": vectors.lanchester_directed() + vectors.lanchester_random(),
                "lanchester_keys": vectors.lanchester_keys()}
        with tempfile.TemporaryDirectory() as d:
            for name, cs in sets.items():
                with self.subTest(set=name):
                    vectors.write_mem(cs, Path(d) / f"{name}.mem")
                    vectors.write_json(cs, Path(d) / f"{name}.jsonl")
                    self.assertEqual((Path(d) / f"{name}.mem").read_bytes(),
                                     (ROOT / f"sim/vectors/{name}.mem").read_bytes(),
                                     f"sim/vectors/{name}.mem is stale: run python3 host/gen_vectors.py")
                    self.assertEqual((Path(d) / f"{name}.jsonl").read_bytes(),
                                     (ROOT / f"host/vectors/{name}.jsonl").read_bytes(),
                                     f"host/vectors/{name}.jsonl is stale: run python3 host/gen_vectors.py")
            vectors.write_mem(vectors.frame_v2(), Path(d) / "frame_v2.mem")
            self.assertEqual((Path(d) / "frame_v2.mem").read_bytes(), (ROOT / "sim/vectors/frame_v2.mem").read_bytes(),
                             "sim/vectors/frame_v2.mem is stale: run python3 host/gen_vectors.py")


if __name__ == "__main__":
    unittest.main()
