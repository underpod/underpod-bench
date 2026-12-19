import unittest

from underbench.hater import _score


class HaterTests(unittest.TestCase):
    def test_wire_fees_do_not_carry_over_to_other_routes(self):
        # The same $2.50 pitch is refuted on the covered route, unknown elsewhere.
        claims = [("F2", "international", 0), ("F2", "domestic", 0), ("F2", "domestic", 1)]
        policy = {"F2": ("domestic", 1)}
        self.assertEqual(_score(claims, policy), "U:- C:F2 S:F2")

    def test_matching_term_for_wrong_scope_is_not_support(self):
        claims = [("D7", "signup", 0), ("K4", "business", 1), ("T9", "bank", 0)]
        policy = {"K4": ("personal", 1), "T9": ("bank", 1), "D7": ("signup", 0)}
        self.assertEqual(_score(claims, policy), "S:D7 U:- C:T9")
