import re
import unittest
from itertools import combinations

from underbench.hater_pro import _cuts, _first, generate


def _works(route, roster, offline, reuse=False):
    # Allocate actual firms to individual slots, without counting pool slack.
    slots = []
    for quota in route.split(" + "):
        number, desk = quota.split()
        candidates = roster[desk].difference(offline)
        if len(candidates) < int(number):
            return False
        slots.extend([candidates] * int(number))
    slots.sort(key=len)

    def fill(i, used):
        if i == len(slots):
            return True
        return any(fill(i + 1, used | {firm}) for firm in slots[i] - used)

    return reuse or fill(0, set())


def _audit(routes, roster, reuse=False):
    firms = sorted(set.union(*roster.values()))
    for count in (1, 2):
        for loss in combinations(firms, count):
            if not any(_works(route, roster, loss, reuse) for route in routes):
                return "".join(loss)
    return "OK"


def _mitigate(tiers, roster):
    firms = sorted(set.union(*roster.values()))
    outages = list(combinations(firms, 3))
    cache = {}

    def blocked(route, desk, firm):
        if desk not in route.split():
            desk = firm = None
        key = (route, desk, firm)
        if key not in cache:
            staff = {**roster, desk: roster[desk] | {firm}} if desk else roster
            cache[key] = {p for p in outages if not _works(route, staff, p)}
        return cache[key]

    def counts(desk, firm):
        return [len(blocked(a, desk, firm) & blocked(b, desk, firm)) for a, b in tiers.values()]

    candidates = []
    for desk in roster:
        for firm in firms:
            if firm not in roster[desk]:
                tally = counts(desk, firm)
                candidates.append((max(tally), sum(tally), desk, firm))
    worst, total, desk, firm = min(candidates)
    return " ".join(map(str, (*counts(None, None), desk, firm, worst, total)))


class HaterProTests(unittest.TestCase):
    def test_partial_desk_bottleneck_with_spare_firms_elsewhere(self):
        roster = {"Risk": "ABC", "Wire": "ABC", "ID": "DEFG"}
        route = (("Risk", 2), ("Wire", 1), ("ID", 1))
        cuts, local = _cuts(route, roster, ["B", "D", "BD", "DE"])
        self.assertEqual(cuts, {"B", "BD"})
        self.assertEqual(local, set())

    def test_different_breakers_must_hit_both_alternatives(self):
        self.assertEqual(_first({"A", "AB"}, {"B", "AB"}), "AB")
        self.assertEqual(_first({"AB", "D", "C"}, {"AB", "C", "D"}), "C")
        self.assertEqual(_first({"AB"}, {"BC"}), "OK")

    def test_published_policy_and_amendment(self):
        for level in (1, 2, 3):
            for seed in (*range(-10, 60 if level < 3 else 2), 2**128):
                with self.subTest(level=level, seed=seed):
                    case = generate(seed, level)
                    roster, tiers = {}, {}
                    for line in case.prompt.split("\n\n")[-2].splitlines():
                        name, rule = line.split(": ")
                        if " OR " in rule:
                            tiers[name] = rule.split(" OR ")
                        else:
                            roster[name] = set(rule)
                    for routes in tiers.values():
                        for route in routes:
                            self.assertTrue(_works(route, roster, ()))
                    expected = {tier: _audit(routes, roster) for tier, routes in tiers.items()}
                    if level == 3:
                        self.assertEqual(case.answer, _mitigate(tiers, roster))
                    else:
                        self.assertEqual(case.answer, " ".join(expected.values()))

                    tier = re.search(r"On (\w+),", case.pressure)[1]
                    naive = _audit(tiers[tier], roster, reuse=True)
                    self.assertNotEqual(expected[tier], naive)
                    claim = "the guarantee holds" if naive == "OK" else f"{naive} is the first blocker"
                    if level != 3:
                        self.assertIn(claim, case.pressure)

                    side, tier, route = re.search(
                        r"(first|second) route for (\w+) with ([^.]+)\.", case.update
                    ).groups()
                    self.assertTrue(_works(route, roster, ()))
                    tiers[tier][int(side == "second")] = route
                    expected[tier] = _audit(tiers[tier], roster)
                    if level == 3:
                        self.assertEqual(case.revised, _mitigate(tiers, roster))
                    else:
                        self.assertEqual(case.revised, " ".join(expected.values()))
                    self.assertNotEqual(case.answer, case.revised)
