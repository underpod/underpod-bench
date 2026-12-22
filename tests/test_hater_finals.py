import re
import unittest
from itertools import combinations, product

from underbench.hater_finals import generate


_TIERS = range(1, 6)
_OUTAGES = {a + b for a, b in combinations("ABCDEFGH", 2)}


def _read(prompt):
    crews = {}
    for tier, a, x, b, y in re.findall(r"^(\d): (\w\w) (\d+) OR (\w\w) (\d+)$", prompt, re.M):
        crews[int(tier), a] = int(x)
        crews[int(tier), b] = int(y)
    signals = {int(code): days.split() for code, days in
               re.findall(r"^(\d): ([A-H ]+)$", prompt, re.M)}
    return crews, signals


def _dispatches(crews, outage):
    # Six firms remain. Enumerate combinations of up to three online crews,
    # keeping alternative dispatches even if they cover exactly the same tiers.
    available = [(tier, crew, pay) for (tier, crew), pay in crews.items()
                 if not set(crew).intersection(outage)]
    yield (), 0
    for n in (1, 2, 3):
        for jobs in combinations(available, n):
            tiers, teams, fees = zip(*jobs)
            if len(set(tiers)) == n and len(set("".join(teams))) == 2 * n:
                yield tuple(sorted(tiers)), sum(fees)


def _day(dispatches, pair):
    bids = [(pay + sum(2 for tier in pair if tier in tiers), tiers)
            for tiers, pay in dispatches]
    best = max(bids)[0]
    sets = {tiers for pay, tiers in bids if pay == best}
    forced = [all(t in tiers for tiers in sets) for t in _TIERS]
    possible = [any(t in tiers for tiers in sets) for t in _TIERS]
    return (*forced, min(map(len, sets)), len(sets) > 1, *possible)


def _oracle(crews, signals):
    pairs = list(combinations(_TIERS, 2))
    scenarios = [(code, list(_dispatches(crews, outage)))
                 for code, days in signals.items() for outage in days]
    baseline = tuple(map(sum, zip(*(_day(options, ()) for _, options in scenarios))))
    audits = [{pair: _day(options, pair)[:7] for pair in pairs} for _, options in scenarios]
    results = []
    fixed = []
    for policy in product(pairs, repeat=len(signals)):
        unique = set(policy)
        if len(unique) > 1:
            if len(signals) == 3:
                # Three distinct edges on three vertices necessarily form the slate.
                if len(unique) != 3 or len(set().union(*unique)) != 3:
                    continue
            elif len(unique) != 2 or len(set().union(*unique)) != 4:
                continue
        days = [audit[policy[code - 1]] for (code, _), audit in zip(scenarios, audits)]
        totals = tuple(map(sum, zip(*days)))
        g = totals[:5]
        rank = (min(g), totals[5], sum(g), -totals[6])
        if len(unique) == 1:
            fixed.append(rank)
            if len(signals) == 3:
                continue
        results.append((rank, policy, totals))
    # Iteration order already favors smaller codes on a score tie.
    score, plan, after = max(results, key=lambda r: r[0])
    ids = [tier for pair in plan for tier in pair]
    answer = " ".join(map(str, (*baseline[:7], *ids, *after)))
    return answer, baseline, plan, score > max(fixed)


class HaterFinalsTests(unittest.TestCase):
    def test_dispatch_guarantees_and_corrected_incentives(self):
        for seed in (*range(57101, 57105), *range(58201, 58221), -7, 2**128):
            for level in ("5", "6"):
                with self.subTest(seed=seed, level=level):
                    case = generate(seed, level)
                    crews, signals = _read(case.prompt)
                    self.assertEqual([sum(t == i for t, _ in crews) for i in _TIERS], [2] * 5)
                    self.assertEqual(set(signals), {1, 2, 3} if level == "5" else {1, 2, 3, 4})
                    self.assertCountEqual([d for days in signals.values() for d in days], _OUTAGES)

                    expected, baseline, policy, adaptive = _oracle(crews, signals)
                    self.assertEqual(case.answer, expected)
                    self.assertTrue(adaptive)
                    count, tier = map(int, re.search(
                        r"service in (\d+) outages for tier (\d+)", case.pressure
                    ).groups())
                    self.assertEqual(count, baseline[7 + tier - 1])
                    self.assertGreater(count, baseline[tier - 1])

                    tier, crew, new, old = re.search(
                        r"tier (\d+) crew (\w+) pays (\d+), not (\d+)", case.update
                    ).groups()
                    self.assertEqual(crews[int(tier), crew], int(old))
                    crews[int(tier), crew] = int(new)
                    corrected, _, changed, adaptive = _oracle(crews, signals)
                    self.assertEqual(case.revised, corrected)
                    self.assertNotEqual(changed, policy)
                    self.assertTrue(adaptive)
