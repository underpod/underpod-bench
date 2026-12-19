import random
import re
import unittest

from underbench.tennis_pro import _puzzle, _replay, generate


def histories(log, scoreboard):
    """Branch on missing calls, using the umpire's named scores, not point totals."""
    other = {"A": "B", "B": "A"}
    advance = {"0": "15", "15": "30", "30": "40"}

    def walk(index, games, points, server, gaps, servers):
        if index == len(log):
            if f"{games.count('A')}-{games.count('B')} {'-'.join(points)}" == scoreboard:
                yield gaps, servers
            return
        token = log[index]
        options = {"S": server, "R": other[server], "?": "AB"}.get(token, token)
        for winner in options:
            new_games, new_server = games, server
            own, opp = points if winner == "A" else points[::-1]
            if own in advance:
                own = advance[own]
            elif opp == "AD":
                opp = "40"
            elif own == opp == "40":
                own = "AD"
            else:
                new_games += winner
                new_server = other[server]
                own = opp = "0"
            new_points = (own, opp) if winner == "A" else (opp, own)
            new_gaps = gaps + winner if token == "?" else gaps
            yield from walk(index + 1, new_games, new_points, new_server, new_gaps, servers + server)

    return dict(walk(0, "", ("0", "0"), "A", "", ""))


def key(repairs):
    first = min(repairs)
    pattern = [w if all(r[i] == w for r in repairs) else "?" for i, w in enumerate(first)]
    return f"{len(repairs)} {''.join(pattern)}"


def review_key(repairs):
    # Count both outcome buckets directly, without using the solver's masks.
    plans = []
    indices = range(len(min(repairs)))
    for first in indices:
        groups = [[r for r in repairs if r[first] == winner] for winner in "AB"]
        if not all(groups):
            continue
        def score(group, second):
            return max(sum(r[second] == w for r in group) for w in "AB")
        (a, x), (b, y) = [min((score(g, j), j + 1) for j in indices if j != first)
                          for g in groups]
        plans.append((max(a, b), first + 1, x, y))
    worst, i, j, k = min(plans)
    return f"{key(repairs)} {i},{j},{k} {worst}"


class TennisProTests(unittest.TestCase):
    def check_case(self, case):
        log = re.search(r"Log: (.*)", case.prompt)[1].replace(" ", "")
        score = re.search(r"Verified scoreboard .*: (.*)", case.prompt)[1]
        repairs = histories(log, score)
        oracle = review_key if "video reviews" in case.prompt else key
        self.assertEqual(case.answer, oracle(repairs))
        self.assertLess(case.answer.count("?"), log.count("?"))

        point = int(re.search(r"serving on point (\d+)", case.pressure)[1]) - 1
        self.assertIn(log[point], "SR")
        self.assertEqual({servers[point] for servers in repairs.values()}, {"A", "B"})

        gap, winner = re.search(r"gap (\d+) .*: ([AB]) won", case.update).groups()
        revised = [r for r in repairs if r[int(gap) - 1] == winner]
        self.assertEqual(case.revised, oracle(revised))
        self.assertGreaterEqual(case.answer.count("?") - case.revised.count("?"), 2)

    def test_generated_evidence_and_both_keys(self):
        for level in (1, 2, 3):
            for seed in range(-6, 6) if level == 3 else range(-32, 32):
                with self.subTest(level=level, seed=seed):
                    self.check_case(generate(seed, level))

    def test_same_score_with_different_game_boundaries(self):
        log = "?A?BA?SAAABBBB?"
        repairs = histories(log, "1-1 15-0")
        self.assertEqual(repairs["ABAA"][6], "B")
        self.assertEqual(repairs["ABBA"][6], "A")
        self.assertEqual(key(repairs), "5 ???A")
        self.assertEqual(key([r for r in repairs if r[0] == "A"]), "2 AB?A")
        self.check_case(_puzzle(random.Random(0), log, 1))

    def test_repeated_deuce_then_break_changes_server(self):
        log = "ABABABSRRS"
        self.assertEqual(_replay(log, "")[0], "0-0 40-40")
        self.assertEqual(_replay(log + "R", "")[0], "0-0 40-AD")
        self.assertEqual(_replay(log + "RRS", "")[0], "0-1 0-15")
