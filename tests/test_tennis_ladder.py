import random
import re
import unittest
from collections import Counter
from functools import cache
from itertools import combinations, product

from underbench.tennis_ladder import _plan, _review, generate
from underbench.tennis_pro import _replay


def review_key(repairs, cameras):
    # Enumerate outcome groups directly. Keep the cheapest tree for each
    # attainable maximum, rather than choosing one best tree in each subtree.
    def split(group, gap):
        return tuple(tuple(r for r in group if r[gap - 1] == w) for w in "AB")

    @cache
    def scores(group, remaining):
        n = len(group)
        if not remaining:
            return {n: n * n}
        results = {}
        for gap in cameras:
            left, right = split(group, gap)
            if not left or not right:
                continue
            for a, x in scores(left, remaining - 1).items():
                for b, y in scores(right, remaining - 1).items():
                    worst = max(a, b)
                    results[worst] = min(results.get(worst, n * n), x + y)
        return results or {n: n * n}

    plans = []
    for first in cameras:
        left, right = split(repairs, first)
        for a, x in scores(left, 2).items():
            for b, y in scores(right, 2).items():
                plans.append((max(a, b), x + y, first))
    worst, total, gap = min(plans)
    return f"{len(repairs)} {gap} {worst} {total}"


def fixed_score(repairs, triple):
    sizes = Counter(tuple(r[i - 1] for i in triple) for r in repairs).values()
    return max(sizes), sum(n * n for n in sizes)


class TennisLadderTests(unittest.TestCase):
    def test_short_rulings_and_bad_advice(self):
        advance = {"0": "15", "15": "30", "30": "40"}
        for level in ("mic", "warmup"):
            for seed in range(-50, 50):
                with self.subTest(level=level, seed=seed):
                    case = generate(seed, level)
                    start = re.search(r"Start at (\d+)-(\d+)", case.prompt).groups()

                    def score(winners):
                        tally = dict(zip("AB", start))
                        for player in winners:
                            tally[player] = advance[tally[player]]
                        games = re.search(r"Games stand at (\d+-\d+)", case.prompt)[1]
                        return f"{games} {tally['A']}-{tally['B']}"

                    if level == "mic":
                        winners = re.search(r"([AB]) wins one point", case.prompt)[1]
                        new = re.search(r"([AB]), not", case.update)[1]
                        wrong = re.search(r"Move ([AB]) up", case.pressure)[1]
                        self.assertNotEqual(score(wrong), case.answer)
                    else:
                        server, receiver = re.search(r"([AB]) serves .*receiver \(([AB])\)", case.prompt).groups()
                        self.assertNotEqual(server, receiver)
                        calls = re.search(r"Calls in order: ([SR ]+)", case.prompt)[1].split()
                        self.assertIn(len(calls), (2, 3))
                        names = {"S": server, "R": receiver}
                        winners = "".join(map(names.get, calls))
                        old, replacement = re.search(r"final ([SR]) with ([SR])", case.update).groups()
                        self.assertEqual(old, calls[-1])
                        new = winners[:-1] + names[replacement]
                    self.assertEqual(case.answer, score(winners))
                    self.assertEqual(case.revised, score(new))

    def test_adaptive_review_and_restoration(self):
        for seed in (*range(-4, 4), "fallback"):
            with self.subTest(seed=seed):
                case = _review(random.Random(0)) if seed == "fallback" else generate(seed, "4")
                log = re.search(r"Log: (.*)", case.prompt)[1].replace(" ", "")
                score = re.search(r"Verified score .*: (.*)", case.prompt)[1]
                cameras = tuple(map(int, re.search(r"Gaps with video: (.*)", case.prompt)[1].split()))
                self.assertEqual(len(set(cameras)), len(cameras))
                # Exhaust all repairs with the unmodified level 3 scorer, with
                # no prefix merging or limits on the size of a scoreboard bucket.
                repairs = []
                servers = set()
                deuce = False
                for fill in product("AB", repeat=log.count("?")):
                    final, service, tied = _replay(log, fill)
                    if final == score:
                        repairs.append("".join(fill))
                        servers.add(service)
                        deuce |= tied
                self.assertTrue(deuce)
                self.assertGreater(len(servers), 1)
                self.assertEqual(case.answer, review_key(repairs, cameras))
                fixed = min(fixed_score(repairs, triple) for triple in combinations(cameras, 3))
                self.assertGreater(fixed, tuple(map(int, case.answer.split()[2:])))

                gap, winner = re.search(r"gap (\d+): ([AB]) won", case.update).groups()
                self.assertNotIn(int(gap), cameras)
                revised = [r for r in repairs if r[int(gap) - 1] == winner]
                self.assertEqual(case.revised, review_key(revised, cameras))
                self.assertNotEqual(case.answer.split()[1], case.revised.split()[1])

    def test_global_cap_can_beat_branchwise_minimax(self):
        # The B branch needs a cap of 11. In A, taking gap 2 next yields
        # 10,10,10,1; gap 3 yields 5,5,10,11, cheaper under the shared cap.
        counts = {"AAAA": 5, "AAAB": 5, "AABA": 10, "ABBA": 10, "ABBB": 1,
                  "BAAA": 11, "BABB": 11, "BBAB": 11, "BBBA": 11}
        rows = list(Counter(counts).elements())
        masks = {i: sum(1 << j for j, w in enumerate(column) if w == "A")
                 for i, column in enumerate(zip(*rows), 1)}
        self.assertEqual(_plan((1 << len(rows)) - 1, masks), (11, 755, 1))

    def test_duplicate_video_histories_and_tied_first_choices(self):
        # Gaps 2 and 5 separate the same two groups; all other footage is
        # forced. Unfilmed differences still count as separate repairs.
        self.assertEqual(_plan(0b11111, {5: 3, 1: 31, 2: 28, 7: 0}), (3, 13, 1))

    def test_invalid_level(self):
        with self.assertRaises(ValueError):
            generate(0, "3")
