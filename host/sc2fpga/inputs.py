"""Tell the bot's own unit commands apart from commands a person gives in the SC2 window.

SC2 reports every unit command that took effect (`ResponseObservation.actions`), both the ones the
bot sent and the ones a person clicked or typed in the visible client. The bot records what it sent;
any observed command that does not match, for any unit it covers, is player input and makes the
run unfit as evidence. Camera moves and unit selection are not commands and are ignored.
"""
from __future__ import annotations
from dataclasses import dataclass, field

KEEP_LOOPS = 128          # how long a sent command can take to show up in an observation
POINT_TOL = 0.05          # map units; observed points come back as float32


def _same_target(a, b) -> bool:
    if isinstance(a, tuple) and isinstance(b, tuple):
        return abs(a[0] - b[0]) <= POINT_TOL and abs(a[1] - b[1]) <= POINT_TOL
    return a == b


@dataclass
class InputWatch:
    sent: list = field(default_factory=list)        # (loop, unit tag, ability, target)
    seen: set = field(default_factory=set)          # observed commands already checked
    foreign: list = field(default_factory=list)     # (loop, ability name, unit count)

    def sent_command(self, loop: int, tag: int, ability, target) -> None:
        """Record a command the bot is about to send. target: unit tag, (x, y), or None."""
        self.sent.append((loop, tag, ability, target))

    def observe(self, now: int, commands) -> list[tuple[int, str, int]]:
        """Check observed commands, each (game_loop, ability, unit_tags, target).
        Returns the new foreign ones as (loop, ability name, number of units)."""
        self.sent = [s for s in self.sent if now - s[0] <= KEEP_LOOPS]
        self.seen = {k for k in self.seen if now - k[0] <= 2 * KEEP_LOOPS}
        new = []
        for loop, ability, tags, target in commands:
            key = (loop, ability, tuple(tags), target)
            if key in self.seen:          # the library repeats the previous frame's actions
                continue
            self.seen.add(key)
            ours = all(any(s[1] == t and s[2] == ability and _same_target(s[3], target) for s in self.sent)
                       for t in tags)
            if not ours:
                name = getattr(ability, "name", str(ability))
                new.append((loop, name, len(tags)))
        self.foreign += new
        return new
