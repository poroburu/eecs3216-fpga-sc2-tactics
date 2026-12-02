"""Player-input detection (host/sc2fpga/inputs.py): the bot's own commands pass, anything else is flagged."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "host"))
from sc2fpga.inputs import InputWatch, KEEP_LOOPS

ATTACK, MOVE, STOP = "ATTACK", "MOVE", "STOP"


class InputWatchTest(unittest.TestCase):
    def setUp(self):
        self.w = InputWatch()
        self.w.sent_command(100, 1, ATTACK, 900)            # Marine 1 attacks Roach 900
        self.w.sent_command(100, 2, ATTACK, 900)
        self.w.sent_command(100, 3, MOVE, (30.25, 27.5))

    def test_own_commands_pass_even_when_combined_and_repeated(self):
        obs = [(100, ATTACK, [1, 2], 900), (100, MOVE, [3], (30.2500001, 27.4999))]
        self.assertEqual(self.w.observe(108, obs), [])
        self.assertEqual(self.w.observe(116, obs), [])     # previous frame's actions repeated
        self.assertEqual(self.w.foreign, [])

    def test_other_target_ability_or_unit_is_player_input(self):
        self.assertEqual(self.w.observe(108, [(104, ATTACK, [1], 901)]), [(104, "ATTACK", 1)])
        self.assertEqual(self.w.observe(108, [(105, STOP, [1, 2], None)]), [(105, "STOP", 2)])
        self.assertEqual(self.w.observe(108, [(106, MOVE, [3], (20.0, 27.5))]), [(106, "MOVE", 1)])
        self.assertEqual(self.w.observe(108, [(107, ATTACK, [1, 4], 900)]), [(107, "ATTACK", 2)])
        self.assertEqual(len(self.w.foreign), 4)

    def test_old_sent_commands_expire(self):
        self.assertEqual(len(self.w.observe(100 + KEEP_LOOPS + 1, [(200, ATTACK, [1], 900)])), 1)


if __name__ == "__main__":
    unittest.main()
