import re
import unittest
from itertools import combinations

from underbench.hater_ladder import generate


def _policy(text):
    def route(rule):
        return tuple((int(n), desk) for n, desk in re.findall(r"(\d+) (\w+)", rule))

    roster, tiers, courses = {}, {}, {}
    for line in text.splitlines():
        if " OR " in line:
            name, rules = line.split(": ")
            tiers[name] = tuple(map(route, rules.split(" OR ")))
        elif re.fullmatch(r"\w+: [A-H]+", line):
            desk, firms = line.split(": ")
            roster[desk] = frozenset(firms)
        elif re.fullmatch(r"\d+ \w+ [A-H] \d+", line):
            number, desk, firm, cost = line.split()
            courses[int(number)] = (desk, firm, int(cost))
    return roster, tiers, courses


def _teams(route, roster):
    # Exactly five firms stay up and five signatures are needed. Enumerate
    # real teams by assigning disjoint sets of signers to successive desks.
    possible = {frozenset()}
    for n, desk in route:
        groups = [frozenset(group) for group in combinations(roster[desk], n)]
        possible = {team | group for team in possible for group in groups if team.isdisjoint(group)}
    return possible


def _oracle(roster, tiers, courses, online):
    def audit(staff):
        failures = [online - _teams(a, staff) - _teams(b, staff) for a, b in tiers.values()]
        pileups = sum(sum(team in blocked for blocked in failures) >= 2 for team in online)
        return list(map(len, failures)), pileups

    before, _ = audit(roster)
    options = []
    for i, j in combinations(sorted(courses), 2):
        desk, firm, price = courses[i]
        other, partner, cost = courses[j]
        if price + cost > 5 or desk == other or firm == partner:
            continue
        trained = {**roster, desk: roster[desk] | {firm}, other: roster[other] | {partner}}
        losses, pileups = audit(trained)
        options.append((max(losses), pileups, sum(losses), price + cost, i, j, losses))
    _, pileups, _, paid, i, j, after = min(options)
    return " ".join(map(str, (*before, i, j, *after, pileups, paid)))


class HaterLadderTests(unittest.TestCase):
    def test_mic_roll_call(self):
        for seed in range(-12, 48):
            with self.subTest(seed=seed):
                case = generate(seed, "mic")
                roster = set(re.search(r"Partner firms: (.*)", case.prompt)[1].split())
                down = set(re.search(r"Offline firms: (.*)", case.prompt)[1].split())
                corrected = set(re.search(r"are (\w) and (\w) instead", case.update).groups())
                self.assertEqual(roster - down, {case.answer})
                self.assertEqual(roster - corrected, {case.revised})
                self.assertIn(re.search(r"Send (\w)\.", case.pressure)[1], down & corrected)

    def test_warmup_priority_including_empty_queues(self):
        saw_empty = False
        for seed in range(-12, 48):
            with self.subTest(seed=seed):
                case = generate(seed, "warmup")
                queues = dict(re.findall(r"^(\w+): ([A-Z ]+)$", case.prompt, re.M))
                down = re.search(r"Offline everywhere: (\w) (\w)\.", case.prompt).groups()
                corrected = re.search(r"only (\w) is offline", case.update)[1]

                def calls(offline):
                    return {tier: min(set(q.split()) - set(offline), key=q.index, default="-")
                            for tier, q in queues.items()}

                initial = calls(down)
                saw_empty |= "-" in initial.values()
                self.assertEqual(case.answer, " ".join(initial.values()))
                self.assertEqual(case.revised, " ".join(calls(corrected).values()))
                tier, firm = re.search(r"Give (\w+) to (\w)\.", case.pressure).groups()
                self.assertIn(firm, down)
                self.assertNotEqual(firm, initial[tier])
        self.assertTrue(saw_empty)

    def test_budgeted_pairs_and_invoice_corrections(self):
        online = {frozenset(team) for team in combinations("ABCDEFGH", 5)}
        for seed in (*range(-5, 8), 2**128):
            with self.subTest(seed=seed):
                case = generate(seed, "4")
                roster, tiers, courses = _policy(case.prompt)
                for desk, firm, _ in courses.values():
                    self.assertNotIn(firm, roster[desk])
                for routes in tiers.values():
                    for route in routes:
                        self.assertTrue(_teams(route, roster))
                self.assertEqual(case.answer, _oracle(roster, tiers, courses, online))

                count, name = re.search(r"(\d+) blocked triples on (\w+)", case.pressure).groups()
                naive = sum(not any(all(len(roster[d] & team) >= n for n, d in route)
                                    for route in tiers[name]) for team in online)
                self.assertEqual(naive, int(count))
                self.assertLess(naive, int(case.answer.split()[list(tiers).index(name)]))

                course, new, old = map(int, re.search(
                    r"course (\d+) costs (\d+) credits, not (\d+)", case.update
                ).groups())
                desk, firm, price = courses[course]
                self.assertEqual(price, old)
                courses[course] = desk, firm, new
                self.assertEqual(case.revised, _oracle(roster, tiers, courses, online))
                self.assertNotEqual(case.answer.split()[4:6], case.revised.split()[4:6])
