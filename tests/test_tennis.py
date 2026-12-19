import unittest

from underbench.tennis import _score


class TennisTests(unittest.TestCase):
    def test_reversing_game_point_restores_deuce(self):
        deuce = list("ABABABAB")
        self.assertEqual(_score(deuce), "0-0 40-40")
        self.assertEqual(_score(deuce + ["A"]), "0-0 AD-40")
        advantage = deuce + ["double"]
        self.assertEqual(_score(advantage), "0-0 40-AD")
        self.assertEqual(_score(advantage + ["B"]), "0-1 0-0")
        self.assertEqual(_score(advantage + ["A"]), "0-0 40-40")

    def test_double_fault_changes_recipient_after_game(self):
        log = ["B", "B", "B", "double", "let", "double", "fault", "B"]
        self.assertEqual(_score(log), "0-1 15-15")
