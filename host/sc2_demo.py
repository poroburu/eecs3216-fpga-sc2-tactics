#!/usr/bin/env python3
"""SC2 <-> FPGA demo loop on DefeatRoaches (V1 single-squad or V2 two-squad Lanchester).

usage:
  python host/sc2_demo.py --port /dev/ttyUSB0 --episodes 1 --realtime
  python host/sc2_demo.py --port /dev/ttyUSB0 --two-squads --split-demo --realtime
  python host/sc2_demo.py --port model --two-squads --split-demo --policy 1 --regroup 1
  python host/sc2_demo.py --port model --scenario scenarios/regroup_wins.json --seed 1 --regroup 0

Board controls (V2 / --two-squads):
  SW0 FOCUS/CLOSEST   SW1 Lanchester guard   SW2 KEY unit (0 Marine, 1 Roach)
  SW3 cautious (2x)   SW4 reckless (0.5x)    SW8 pause    SW9 HEX view
  KEY0 add one unit   KEY1 remove one unit   KEY0+KEY1 held ~1 s: reset
"""
from __future__ import annotations
import argparse, json, os, sys, textwrap, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from sc2fpga.protocol import Snapshot, NO_TARGET, STATUS, OK, STATE_NAME, SQ_REGROUP, SQ_FALLBACK, SQ_HOLD  # noqa: E402
from sc2fpga import scenario as scen                                                # noqa: E402
from sc2fpga.tactics import SquadAssigner, build_frame, plan_orders, plan_edit, split_points, SPLIT_LOOPS  # noqa: E402
from sc2fpga.transport import open_transport, LinkError                             # noqa: E402
from sc2fpga.inputs import InputWatch                                               # noqa: E402

POLICY_NAME = {0: "CLOSEST", 1: "FOCUS"}
LOOPS_PER_S = 22.4        # SC2 "faster" game speed


def screen_text(layout, sw1) -> str:
    """Plain-language expectation (no numbers) for the SC2 window; falls back to `expect`."""
    if layout.screen_on:
        return layout.screen_off if sw1 is not None and not sw1 and layout.screen_off else layout.screen_on
    return expectation(layout, sw1)


def expectation(layout, sw1) -> str:
    """The layout's `expect` text for the current SW1 position ("SW1 on: ... SW1 off: ...")."""
    text = layout.expect
    if "SW1 off:" not in text or sw1 is None:
        return text
    on, off = text.split("SW1 off:", 1)
    return (on.replace("SW1 on:", "").strip() if sw1 else off.strip())


def banner(lines) -> str:
    w = max(len(l) for l in lines) + 4
    return "\n".join(["=" * w] + [f"  {l}" for l in lines] + ["=" * w])


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default="/dev/ttyUSB0", help="/dev/ttyUSB0 | win:COM5 | model")
    ap.add_argument("--policy", type=int, default=1, help="SW0 stand-in for --port model (0=CLOSEST, 1=FOCUS)")
    ap.add_argument("--regroup", type=int, default=1, help="SW1 stand-in for --port model (0=OFF, 1=ON)")
    ap.add_argument("--cautious", type=int, default=0, help="SW3 stand-in for --port model (2x threshold)")
    ap.add_argument("--reckless", type=int, default=0, help="SW4 stand-in for --port model (0.5x threshold)")
    ap.add_argument("--two-squads", action="store_true", help="use V2 protocol with Lanchester squad FSM")
    ap.add_argument("--split-demo", action="store_true", help="briefly separate Squad A/B at wave start on DefeatRoaches")
    ap.add_argument("--scenario", help="scripted two-squad layout JSON (implies --two-squads, DefeatRoaches)")
    ap.add_argument("--keys-reinforce", action="store_true",
                    help="live demo: skip the layout's scheduled reinforcement; add Marines with KEY0 instead")
    ap.add_argument("--first-wave-only", action="store_true", help="leave the game once the first wave is decided")
    ap.add_argument("--map", default="DefeatRoaches")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--episodes", type=int, default=1)
    ap.add_argument("--step", type=int, default=8, help="game loops per decision (8 = 0.36 s game time)")
    ap.add_argument("--timeout", type=float, default=5.0,
                    help="UART read timeout in seconds; holding SW8 (pause) longer than this drops frames")
    ap.add_argument("--window", action="store_true", help="use the visible Windows SC2 client (WSL only)")
    ap.add_argument("--realtime", action="store_true", help="play at normal game speed")
    ap.add_argument("--countdown", type=float, default=0.0,
                    help="real time only: count down this many seconds before the first orders; the board is "
                         "queried throughout, so the VGA already shows the live layout during the countdown "
                         "(with --scenario it runs once the squads stand in place)")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--log", default="host/logs/sc2_demo.jsonl")
    a = ap.parse_args(argv)
    if a.scenario:
        a.two_squads, a.split_demo, a.map = True, False, "DefeatRoaches"
    return a


def mode_name(r) -> str:
    return "CAUTIOUS" if r.cautious else "RECKLESS" if r.reckless else "TUNED"


def state_label(state: int, last: bool) -> str:
    return "LAST-STAND" if last else STATE_NAME[state]


def log_record(loop, snap, reply, rtt) -> dict:
    return {
        "loop": loop, "snap": snap.snap, "policy": reply.policy,
        "v2": reply.is_v2, "regroup_en": reply.regroup_en,
        "state_a": reply.state_a, "state_b": reply.state_b, "together": reply.together,
        "last_a": reply.last_a, "last_b": reply.last_b, "mode": mode_name(reply) if reply.is_v2 else None,
        "rally_a": reply.rally_a, "rally_b": reply.rally_b,
        "edit": [reply.ev_unit, reply.ev_op, reply.ev_cnt] if reply.is_v2 and reply.ev_cnt else None,
        "p_a": reply.p_a, "p_b": reply.p_b, "p_ab": reply.p_ab, "p_e": reply.p_e,
        "friends": snap.friends, "squads": snap.squads, "enemies": snap.enemies,
        "targets": reply.targets, "cycles": reply.cycles, "rtt_ms": round(1000 * rtt, 2),
    }


def setup_sc2_env(window: bool):
    if window:
        os.environ.pop("SC2_WSL_DETECT", None)
        os.environ.setdefault("SC2CLIENTHOST", "127.0.0.1"); os.environ.setdefault("SC2SERVERHOST", "127.0.0.1")
        os.environ.pop("SC2PATH", None)
    else:
        os.environ["SC2_WSL_DETECT"] = "0"
        os.environ.setdefault("SC2PATH", str(Path.home() / "StarCraftII"))


def make_bot_class():
    """Import burnysc2 only when a game is actually run, so this module imports without SC2."""
    from sc2.bot_ai import BotAI
    from sc2.ids.unit_typeid import UnitTypeId
    from sc2.position import Point2
    from sc2.dicts.generic_redirect_abilities import GENERIC_REDIRECT_ABILITIES

    def _generic(ability):
        return GENERIC_REDIRECT_ABILITIES.get(ability, ability)

    class FpgaBot(BotAI):
        def __init__(self, link, log, cfg):
            super().__init__()
            self.link, self.log, self.cfg = link, log, cfg
            self.snap_id = 0
            self.prev: dict[int, tuple] = {}
            self.squads = SquadAssigner()
            self.split_until_loop = -1
            self.stats = dict(decisions=0, orders=0, errors=0, policy=None, rtt=[], cycles=0, truncated=0, edits=0)
            self.layout = scen.Layout.load(cfg.scenario) if cfg.scenario else None
            if self.layout is not None and cfg.keys_reinforce:
                self.layout = self.layout.manual_reinforce()
            self.plan = None
            self.setup_t0 = None         # game loop when the squads were sent to their places
            self.ready = self.layout is None
            self.go_at, self.last_tick = None, 0
            self.sc = dict(scenario=self.layout.name if self.layout else None, wave=None, wave_loops=None,
                           together_loop=None, survivors_together=None, survivors_end=None,
                           scenario_score=None, rally_offscreen=0, setup_warnings=[],
                           contact_a=None, contact_b=None, lost_before_both=None, solo_decisions=0,
                           roaches_killed=None, roach_hp_dealt=None, states_seen=[], reinforced_loop=None,
                           marines_end=None)
            self.roach_hp0, self.roach_vis = 0, {}   # layout Roaches: total HP at the start, last seen HP
            self.fight_roaches = set()          # the wave is won when all of these are dead: the layout's
            self.pending_roach_adds = 0         # Roaches plus any added with KEY0 (SW2 up) during the run
            self.key_roaches = set()            # the KEY0 Roaches among them
            self.watch = InputWatch()
            self.sw_seen: set[tuple] = set()     # (SW0, SW1, SW3, SW4) positions seen after setup
            self.sw1 = None
            self.params = ""          # switch settings read from the board before the scenario starts
            self.intro_shown = False

        def do(self, action, *args, **kwargs):
            """Every unit command the bot sends passes here; record it so player input can be told apart."""
            t = action.target
            target = t.tag if hasattr(t, "tag") else (t.x, t.y) if t is not None else None
            self.watch.sent_command(self.state.game_loop, action.unit.tag, _generic(action.ability), target)
            return super().do(action, *args, **kwargs)

        def _check_input(self):
            cmds = [(a.game_loop, _generic(a.exact_id), a.unit_tags,
                     (a.target_world_space_pos.x, a.target_world_space_pos.y) if a.target_world_space_pos is not None
                     else a.target_unit_tag) for a in self.state.actions_unit_commands]
            for loop, name, n in self.watch.observe(self.state.game_loop, cmds):
                print(f"loop {loop:5d}  PLAYER INPUT: {name} on {n} unit(s) was not sent by the bot; "
                      f"this run is not a clean result", flush=True)

        async def on_start(self):
            self.client.game_step = self.cfg.step
            if self.cfg.two_squads and self.ready:
                self._sync()

        def _sync(self):
            """Zero-enemy V2 frame: clears the board's Lanchester state (prev_ne, fb_cnt, last_*)
            so nothing leaks from the previous episode."""
            self.snap_id = (self.snap_id + 1) & 0xFF
            try:
                reply, _ = self.link.query(Snapshot(self.snap_id, 0, [], [], squads=[]))
                if reply.is_v2:
                    self.sw1 = reply.regroup_en
                    self.params = (f"{POLICY_NAME[reply.policy]}   SW1 {'ON' if reply.regroup_en else 'OFF'}   "
                                   f"{ {'TUNED': 'TUNED 1x', 'CAUTIOUS': 'CAUTIOUS 2x', 'RECKLESS': 'RECKLESS 0.5x'}[mode_name(reply)] }")
            except (LinkError, ValueError) as e:
                print(f"sync frame failed: {e}")
                self.link.flush()

        def _intro(self):
            """Scenario only: name, description, board settings and expected behaviour; printed once in the
            terminal and drawn in the SC2 window together with the countdown (nothing is drawn after GO)."""
            lay = self.layout
            exp = expectation(lay, self.sw1)
            if not self.intro_shown:
                self.intro_shown = True
                if not self.cfg.quiet:
                    print(banner([f"SCENARIO {lay.name}", *([f"Board: {self.params}"] if self.params else []),
                                  *textwrap.wrap(lay.description, 76), *textwrap.wrap(f"Expect: {exp}", 76)]), flush=True)
            y = 0.16                     # on screen: only what to expect, so the audience knows what to watch
            for line in textwrap.wrap(screen_text(lay, self.sw1), 56):
                self.client.debug_text_screen(line, (0.22, y), (255, 255, 255), 22); y += 0.04

        def _countdown(self) -> float:
            """Real time only: seconds left before the FPGA takes control (shown in SC2 and the terminal)."""
            cfg = self.cfg
            if cfg.countdown <= 0 or not cfg.realtime:
                return 0.0
            if self.go_at is None:
                self.go_at = time.perf_counter() + cfg.countdown
                if cfg.two_squads:
                    self._sync()   # clears the VGA's picture of the previous run straight away
            left = self.go_at - time.perf_counter()
            if left > 0:
                sec = int(left) + 1
                self.client.debug_text_screen(f"FPGA takes control in {sec}", (0.36, 0.36), (255, 255, 0), 32)
                if sec != self.last_tick:
                    self.last_tick = sec
                    print(f"--- FPGA takes control in {sec} ---", flush=True)
            elif self.last_tick:
                self.last_tick = 0
                print("--- GO ---", flush=True)
            return left

        def _show(self, marines):
            """Display-only query while the squads walk into place: the VGA follows the live layout, but
            the reply is not applied. The sync frame at the end of setup clears the FSM state it built."""
            marines = sorted(marines, key=lambda u: u.tag)
            enemies = sorted(self.enemy_units, key=lambda u: u.tag)
            if not marines or not enemies:
                return
            reach = marines[0].ground_range + marines[0].radius + enemies[0].radius
            self.snap_id = (self.snap_id + 1) & 0xFF
            squads = [self.squads.squad_of.get(m.tag, 0) for m in marines]
            try:
                self.link.query(build_frame(self.snap_id, reach, marines, enemies, squads).snapshot)
            except (LinkError, ValueError):
                self.link.flush()

        async def _trim(self):
            """Scenario, first step: plan the layout and remove the surplus units straight away, so SC2's
            CHEAT chat messages for the debug kills appear (and fade) before the fight."""
            self.plan = p = scen.plan(self.layout, self.units, self.enemy_units)
            self.sc["setup_warnings"] = p.problems()
            for w in self.sc["setup_warnings"]:
                print(f"scenario {self.layout.name}: WARNING {w}")
            if p.kill:
                await self.client.debug_kill_unit(p.kill)

        async def _setup(self):
            """Scenario setup: walk the squads into place, count down (real time), then sync."""
            loop = self.state.game_loop
            if self.setup_t0 is None:
                p = self.plan
                for m in self.units:
                    if m.tag in p.target:
                        m.move(Point2(p.target[m.tag]))
                self.squads.squad_of = dict(p.squad_of)
                self.setup_t0 = loop
                return
            kept = [m for m in self.units if m.tag in self.plan.target]
            far = [m for m in kept if m.distance_to(Point2(self.plan.target[m.tag])) > 0.5]
            if far and loop - self.setup_t0 < 400:
                for m in far:
                    if m.is_idle:
                        m.move(Point2(self.plan.target[m.tag]))
                self._show(kept)
                return
            # Count down only once the squads stand in place, so everything that moves after GO is the
            # board's decision. Idle units in range fight on their own: layouts meant for the countdown
            # (reinforce, state_tour) start out of Roach range.
            if self._countdown() > 0:
                return
            self._sync()
            self.ready, self.loop0, self.score0 = True, loop, self.state.score.score
            self.kept_alive = self.n_start = len(kept)
            self.reinf_alive = 0
            self.roach_vis = {u.tag: u.health for u in self.enemy_units if u.tag in self.plan.roach_tags}
            self.roach_hp0 = sum(self.roach_vis.values())
            self.fight_roaches = set(self.plan.roach_tags)
            self.key_roaches = set()
            if not self.cfg.quiet:
                print(f"loop {loop:5d}  scenario {self.layout.name} ready: side {self.plan.side:+d}, "
                      f"roaches at {self.plan.roach_c[0]:.1f},{self.plan.roach_c[1]:.1f}")

        def _clean(self) -> dict:
            """What could make this run unfit as evidence: player commands, KEY edits, switches flipped."""
            return dict(player_input=len(self.watch.foreign), switch_changes=max(0, len(self.sw_seen) - 1),
                        clean=not self.watch.foreign and not self.stats["edits"] and len(self.sw_seen) <= 1)

        def _wave_done(self, result: str):
            if self.sc["wave"] is not None:
                return
            # won: every layout Roach died; lost: no Marine left; held: the map timer ended the round
            # with Marines alive (a safe hold), so neither side won the wave.
            alive = self.kept_alive if result != "lost" else 0
            edited = bool(self.stats["edits"])
            nr = len(self.plan.roach_tags)
            vis = {} if result == "won" else self.roach_vis
            self.sc.update(wave=result, wave_loops=self.state.game_loop - self.loop0,
                           scenario_score=self.state.score.score - self.score0,
                           survivors_end=alive, roaches_killed=nr - len(vis),
                           roach_hp_dealt=max(0, self.roach_hp0 - sum(vis.values())),
                           marines_end=(alive + self.reinf_alive) if result != "lost" else 0, **self._clean())
            secs = self.sc["wave_loops"] / LOOPS_PER_S
            sw = "" if self.sw1 is None else f"SW1 {'ON' if self.sw1 else 'OFF'}: "
            left = self.kept_alive + self.reinf_alive   # last decision before the end (the map may add more)
            head = {"won": (f"WAVE WON in {secs:.0f} s: {left} Marines left (KEY edits: count includes added ones)"
                            if edited else f"WAVE WON in {secs:.0f} s: {alive} of {self.n_start} Marines survived"),
                    "held": (f"WAVE NOT DECIDED after {secs:.0f} s: the map timer ended the round with "
                             + (f"{left} Marines holding safely (KEY edits: count includes added ones)" if edited
                                else f"{alive} of {self.n_start} Marines holding safely")),
                    "lost": f"WAVE LOST after {secs:.0f} s: no Marines left"}[result]
            lines = [f"RESULT {self.layout.name}: {sw}{head}"]
            c = self.sc
            if not c["clean"]:
                why = [f"{c['player_input']} player command(s)" if c["player_input"] else "",
                       f"{self.stats['edits']} KEY unit edit(s)" if self.stats["edits"] else "",
                       "switches changed during the run" if c["switch_changes"] else ""]
                lines.append("NOT A CLEAN RUN: " + ", ".join(w for w in why if w))
            if not self.cfg.quiet:
                print(banner(lines), flush=True)

        async def on_end(self, game_result):
            if self.layout is not None and self.ready and self.sc["wave"] is None:
                # DefeatRoaches reports Victory when its timer runs out, Defeat when every Marine died
                self._wave_done("held" if str(game_result).endswith("Victory") and self.kept_alive + self.reinf_alive
                                else "lost")
            elif self.layout is not None and not self.ready and not self.cfg.quiet:
                print(banner([f"RESULT {self.layout.name}: the game ended before the scenario was set up"]), flush=True)

        def _contact(self, fr, reach, reply):
            """Piecemeal fighting, measured from positions: a squad is in contact when one of its Marines
            is within attack reach of a living Roach. Records when each squad first made contact, how
            many Marines were lost before both had, and decisions with exactly one squad in contact."""
            sq = fr.snapshot.squads or [0] * len(fr.marines)
            alive, con = [0, 0], [False, False]
            for m, s in zip(fr.marines, sq):
                alive[s] += 1
                if not con[s] and any((m.position.x - e.position.x) ** 2 + (m.position.y - e.position.y) ** 2
                                      <= reach * reach for e in fr.enemies):
                    con[s] = True
            t = self.state.game_loop - self.loop0
            c = self.sc
            for s, k in ((0, "contact_a"), (1, "contact_b")):
                if con[s] and c[k] is None:
                    c[k] = t
            if c["lost_before_both"] is None and c["contact_a"] is not None and c["contact_b"] is not None:
                c["lost_before_both"] = self.n_start - sum(1 for m in fr.marines if m.tag in self.plan.target)
            if alive[0] and alive[1] and con[0] != con[1]:
                c["solo_decisions"] += 1
            seen = set(c["states_seen"])
            for st, last in ((reply.state_a, reply.last_a), (reply.state_b, reply.last_b)):
                seen.add("LAST STAND" if last else {SQ_REGROUP: "REGROUP", SQ_FALLBACK: "FALLBACK", SQ_HOLD: "HOLD"}.get(st, "ATTACK"))
            c["states_seen"] = sorted(seen)

        async def _reinforce(self, marines, squads):
            """The layout's scheduled reinforcement (same with SW1 on and off): reinforce_n Marines join the
            smaller squad (tie: A) at its centroid, like a KEY0 press, but not counted as a KEY edit."""
            cnt = [sum(1 for s in squads if s == k) for k in (0, 1)]
            sq = 0 if cnt[0] <= cnt[1] or cnt[1] == 0 else 1
            pts = [(m.position.x, m.position.y) for m, s in zip(marines, squads) if s == sq] or \
                  [(m.position.x, m.position.y) for m in marines]
            at = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
            await self.client.debug_create_unit([[UnitTypeId.MARINE, self.layout.reinforce_n, Point2(at), 1]])
            self.squads.expect_added(self.layout.reinforce_n, sq)
            self.sc["reinforced_loop"] = self.state.game_loop - self.loop0
            if not self.cfg.quiet:
                print(f"loop {self.state.game_loop:5d}  scheduled reinforcement: +{self.layout.reinforce_n} Marines "
                      f"to squad {'AB'[sq]} at {at[0]:.1f},{at[1]:.1f}")

        async def _apply_edit(self, reply, marines, enemies, squads=None):
            """Apply KEY0/KEY1 unit edits reported by the board using SC2 debug commands."""
            ed = plan_edit(reply, marines, enemies, squads=squads)
            if ed.n and ed.add:
                await self.client.debug_create_unit(
                    [[UnitTypeId.ROACH if ed.roach else UnitTypeId.MARINE, ed.n, Point2(ed.anchor), 2 if ed.roach else 1]])
                if not ed.roach:
                    self.squads.expect_added(ed.n, ed.squad)
                else:
                    self.pending_roach_adds += ed.n
            elif ed.n:
                await self.client.debug_kill_unit(list(ed.kill_tags))
            self.stats["edits"] += ed.n
            print(f"loop {self.state.game_loop:5d}  KEY{reply.ev_op}: {ed.label}")

        async def on_step(self, iteration: int):
            cfg = self.cfg
            self._check_input()
            if self.layout is not None and not self.ready:
                if self.plan is None:
                    self._sync()                 # reads SW1 for the introduction
                    await self._trim()
                self._intro()                    # on screen while the squads walk into place and the countdown runs
            if not self.ready:
                await self._setup()
                return
            if self.layout is not None and self.ready and self.sc["wave"] is None:
                # KEY0 Roaches (they appear the step after the debug command) are part of this wave too.
                new = [u.tag for u in sorted(self.enemy_units, key=lambda u: u.tag) if u.tag not in self.fight_roaches]
                k = min(len(new), self.pending_roach_adds)
                self.fight_roaches.update(new[:k])
                self.key_roaches.update(new[:k])
                self.pending_roach_adds -= k
                # Once every map-spawned Roach is dead the map sends its next wave (and re-creates the
                # Marines). If KEY Roaches are still fighting, that wave joins the same fight rather than
                # ending the scenario. Runs without KEY Roaches never get here, so they end as before.
                if new[k:] and self.key_roaches & {u.tag for u in self.enemy_units}:
                    self.fight_roaches.update(new[k:])
            if self.layout is not None and self.sc["wave"] is None:
                # The map's wave trigger re-creates surviving Marines (new tags) together with the next
                # wave, and with no Marines left the Roaches drop out of vision: so a wave is won when the
                # layout's Roaches are gone while Marines remain, and lost when no Marine is left.
                if not self.units:
                    self._wave_done("lost")
                elif not {u.tag for u in self.enemy_units} & self.fight_roaches and not self.pending_roach_adds:
                    self._wave_done("won")
                else:
                    self.kept_alive = sum(1 for m in self.units if m.tag in self.plan.target)
                    self.reinf_alive = sum(1 for m in self.units if m.tag not in self.plan.target)
                    vis = {u.tag: u.health for u in self.enemy_units if u.tag in self.plan.roach_tags}
                    if vis:
                        self.roach_vis = vis
            if self.sc["wave"] is not None and cfg.first_wave_only:
                await self.client.leave()
                return
            marines = sorted(self.units, key=lambda u: u.tag)
            enemies = sorted(self.enemy_units, key=lambda u: u.tag)
            if not marines or not enemies:
                return

            squads = None
            if cfg.two_squads:
                squads, fresh = self.squads.assign(marines)
                if fresh and cfg.split_demo:
                    self.split_until_loop = self.state.game_loop + SPLIT_LOOPS

            # Optional wave-start separation so DefeatRoaches starts with two split squads
            if cfg.two_squads and cfg.split_demo and self.state.game_loop < self.split_until_loop:
                for m, pt in zip(marines, split_points(marines, squads)):
                    m.move(Point2(pt))
                return

            if (self.layout is not None and self.layout.reinforce_loop is not None and self.sc["wave"] is None
                    and self.sc["reinforced_loop"] is None
                    and self.state.game_loop - self.loop0 >= self.layout.reinforce_loop):
                await self._reinforce(marines, squads)

            # Scenarios count down before setup (see above); plain games count down here, querying the board.
            hold = self._countdown() if self.layout is None else 0.0

            reach = marines[0].ground_range + marines[0].radius + enemies[0].radius
            self.snap_id = (self.snap_id + 1) & 0xFF
            fr = build_frame(self.snap_id, reach, marines, enemies, squads)
            snap = fr.snapshot
            if fr.truncated:
                self.stats["truncated"] += 1
            try:
                reply, rtt = self.link.query(snap)
                if reply.snap != snap.snap or reply.status != OK or len(reply.targets) != len(fr.marines):
                    raise LinkError(f"bad reply: snap {reply.snap}/{snap.snap} status {STATUS.get(reply.status)} n {len(reply.targets)}")
                if any(t != NO_TARGET and t >= len(fr.enemies) for t in reply.targets):
                    raise LinkError(f"target index out of range: {reply.targets}")
            except (LinkError, ValueError) as e:
                self.stats["errors"] += 1
                print(f"loop {self.state.game_loop:5d}  LINK ERROR: {e} (no orders this step)")
                self.link.flush()
                return

            if reply.is_v2:
                self.sw1 = reply.regroup_en
            if self.layout is not None and self.sc["wave"] is None:
                self.sw_seen.add((reply.policy, reply.regroup_en, reply.cautious, reply.reckless))
                self._contact(fr, reach, reply)
            st = self.stats
            st["decisions"] += 1; st["rtt"].append(rtt); st["cycles"] = max(st["cycles"], reply.cycles)
            st["policy"] = reply.policy
            if self.layout is not None and self.sc["wave"] is None:
                if reply.together and self.sc["together_loop"] is None:
                    self.sc.update(together_loop=self.state.game_loop - self.loop0, survivors_together=len(marines))
                for sq_state, rally in ((reply.state_a, reply.rally_a), (reply.state_b, reply.rally_b)):
                    if sq_state in (SQ_REGROUP, SQ_FALLBACK, SQ_HOLD) and not scen.in_view((rally[0] / 16, rally[1] / 16)):
                        self.sc["rally_offscreen"] += 1
            if hold > 0:
                return   # countdown: the VGA shows this decision, but no orders are issued yet
            orders = plan_orders(reply, fr, self.prev)
            for o in orders:
                if o.kind == "attack":
                    o.unit.attack(o.target)
                else:
                    o.unit.move(Point2(o.point))
            st["orders"] += len(orders)

            if reply.is_v2 and reply.ev_cnt:
                await self._apply_edit(reply, fr.marines, fr.enemies, fr.snapshot.squads)
            if not cfg.quiet:
                tg = " ".join("-" if t == NO_TARGET else str(t) for t in reply.targets)
                hp = " ".join(str(e[2]) for e in snap.enemies)
                extra = ""
                if reply.is_v2:
                    sa, sb = state_label(reply.state_a, reply.last_a), state_label(reply.state_b, reply.last_b)
                    extra = (f"  SW1={reply.regroup_en} {mode_name(reply):8s} A:{sa:10s}({reply.p_a:3d}) "
                             f"B:{sb:10s}({reply.p_b:3d}) AB:{reply.p_ab:3d} vs E:{reply.p_e:4d} tog={int(reply.together)}")
                print(f"loop {self.state.game_loop:5d} snap {snap.snap:3d} {POLICY_NAME[reply.policy]:7s} "
                      f"marines {len(marines):2d} roach hp [{hp}] -> [{tg}]{extra}  "
                      f"rtt {1000*rtt:5.1f} ms  fpga {reply.cycles} cyc  orders {len(orders)}")
            self.log.write(json.dumps(log_record(self.state.game_loop, snap, reply, rtt)) + "\n")

    return FpgaBot


def main(argv=None):
    args = parse_args(argv)
    setup_sc2_env(args.window)
    from sc2 import maps
    from sc2.data import Race
    from sc2.main import run_game
    from sc2.player import Bot
    if args.window:
        from sc2fpga import winclient
        winclient.install()
    FpgaBot = make_bot_class()

    Path(args.log).parent.mkdir(parents=True, exist_ok=True)
    link = open_transport(args.port, args.policy, args.regroup, timeout=args.timeout,
                          cautious=args.cautious, reckless=args.reckless)
    results = []
    try:
        with open(args.log, "a") as log:
            for ep in range(args.episodes):
                seed = args.seed + ep
                bot = FpgaBot(link, log, args)
                t0 = time.time()
                res = run_game(maps.get(args.map), [Bot(Race.Terran, bot)], realtime=args.realtime, random_seed=seed)
                s = bot.stats; rtt = sorted(s["rtt"]) or [0]
                r = dict(episode=ep, seed=seed, port=args.port, policy=POLICY_NAME.get(s["policy"]),
                         score=bot.state.score.score, game_loops=bot.state.game_loop, decisions=s["decisions"],
                         orders=s["orders"], link_errors=s["errors"], truncated_steps=s["truncated"], unit_edits=s["edits"],
                         rtt_ms_median=round(1000 * rtt[len(rtt) // 2], 1), fpga_cycles_max=s["cycles"],
                         wall_s=round(time.time() - t0, 1), result=str(res))
                r.update(player_input=len(bot.watch.foreign))
                if args.scenario:
                    r.update(regroup=args.regroup if args.port == "model" else None, **bot.sc)
                results.append(r)
                log.write(json.dumps({"summary": r}) + "\n")
                print("EPISODE", json.dumps(r))
    finally:
        link.close()
    if len(results) > 1:
        sc = [r["score"] for r in results]
        print(f"MEAN SCORE {sum(sc)/len(sc):.1f} over {len(sc)} episodes (policy {results[0]['policy']})")


if __name__ == "__main__":
    main()
