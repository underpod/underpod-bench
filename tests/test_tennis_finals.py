import re
import unittest
from collections import defaultdict

from underbench.tennis_finals import generate


def _calendars(prompt):
    a, b = map(int, re.search(r'Start at (\d+)-(\d+)', prompt).groups())
    opener = re.search(r'([AB]) served the very first', prompt)[1]
    other = 'AB'.replace(opener, '')
    rotation = opener + (other * 2 + opener * 2) * 4
    feed = re.search(r'numbered from 1: (.*)', prompt)[1].split()
    assert len(feed) == len(rotation) - a - b
    table = {}
    for line in prompt.splitlines():
        if line[0] in '01':
            strip, *counts = line.split()
            assert len(strip) == feed.count('!') and strip not in table
            table[strip] = tuple(map(int, counts))

    def play(strip, schedule):
        score = {'A': a, 'B': b}
        used = []
        misses = []
        bit = seconds = 0
        for point, call in enumerate(feed, 1):
            server = rotation[a + b + point - 1]
            if call == '!':
                winner = 'B'
                if len(misses) < 2 and schedule & (1 << bit):
                    used.append(point)
                    seconds += {'A': 2, 'B': 3}[server]
                    if strip[bit] == '1':
                        winner = 'A'
                    else:
                        misses.append(bit)
                bit += 1
            else:
                winner = server if call == 'S' else 'AB'.replace(server, '')
            score[winner] += 1
            if score[winner] == 9 or (score[winner] >= 7 and abs(score['A'] - score['B']) >= 2):
                return winner == 'A', used, misses[0] if misses else None, seconds
        raise AssertionError('unresolved tiebreak')

    count = 1 << feed.count('!')
    runs = [{strip: play(strip, schedule) for strip in table} for schedule in range(count)]
    return table, runs


def _solve(table, runs, cap):
    # Until the first lost card there is just one path (every review flips).
    # Enumerate that entire calendar. For each possible FIRST miss, independently
    # enumerate a suffix calendar: after a second miss all actions are forced.
    two = len(next(iter(table.values()))) == 2
    best_at_cost = {}
    pooled = 0
    for calendar, initial in enumerate(runs):
        groups = defaultdict(list)
        first = after_flip = 0
        opening = calendar & -calendar
        for strip, (_, used, miss, _) in initial.items():
            groups[miss].append(strip)
            if used:
                first = used[0]
                if miss is None or 1 << miss != opening:
                    after_flip = used[1] if len(used) > 1 else 0
        totals = {(0, 0, 0, 0)}
        for miss, strips in groups.items():
            stride = len(runs) if miss is None else 1 << (miss + 1)
            opening_miss = miss is not None and 1 << miss == opening
            options = set()
            for schedule in range(calendar % stride, len(runs), stride):
                red = blue = cost = after_stand = 0
                for strip in strips:
                    won, used, _, seconds = runs[schedule][strip]
                    tickets = table[strip]
                    if won:
                        red += tickets[0]
                        if two:
                            blue += tickets[1]
                    cost += sum(tickets) * seconds
                    if opening_miss and len(used) > 1:
                        after_stand = used[1]
                options.add((red, blue, cost, after_stand))
            totals = {(r + x, b + y, c + z, k + q)
                      for r, b, c, k in totals for x, y, z, q in options}
        for r, b, cost, after_stand in totals:
            score = min(r, b), max(r, b), -cost, -first, -after_flip, -after_stand
            best_at_cost[cost] = max(score, best_at_cost.get(cost, ()))
            if cost <= cap:
                pooled = max(pooled, r + b)

    # Directly award the optimum at every integer cap, including zero.
    winner = best_at_cost[0]
    lines = set()
    openings = []
    wins_by_cap = []
    for budget in range(cap + 1):
        winner = max(winner, best_at_cost.get(budget, ()))
        lines.add(winner[:2])
        openings.append(-winner[3])
        wins_by_cap.append(winner[:2])
    low, high, c, i, j, k = winner
    wins = (low, high) if two else (high,)
    answer = ' '.join(map(str, (-i, -j, -k, *wins, -c, len(lines), openings.count(-i))))
    return answer, pooled, openings, max(best_at_cost.values())[:2], wins_by_cap


class TennisFinalsTests(unittest.TestCase):
    def test_policy_and_inventory_correction(self):
        prompts = set()
        for level in ('5', '6'):
            for seed in (*range(57101, 57105), *range(58201, 58221)):
                with self.subTest(level=level, seed=seed):
                    case = generate(seed, level)
                    self.assertNotIn(case.prompt, prompts)
                    prompts.add(case.prompt)
                    table, runs = _calendars(case.prompt)
                    self.assertEqual({len(counts) for counts in table.values()}, {int(level) - 4})
                    cap = int(re.search(r'TV cap is (\d+) seconds', case.prompt)[1])
                    answer, pooled, openings, unrestricted, curve = _solve(table, runs, cap)

                    def both(original, wins):
                        weights = list(table.values())
                        alternate = dict(zip(table, weights[-1:] + weights[:-1]))
                        other, *_, shifted = _solve(alternate, runs, cap)
                        text = original + ' ' + other
                        if level == '5':
                            return text
                        scores = [(min(a+b), sum(a+b)) for a,b in zip(wins, reversed(shifted))]
                        best = max(scores)
                        return f'{text} {scores.count(best)} {scores.index(best)} {best[0]} {best[1]}'

                    self.assertEqual(case.answer, both(answer, curve))
                    first, flip, stand, *scores = map(int, answer.split())
                    self.assertGreater(min(flip, stand), first)
                    self.assertNotEqual(flip, stand)
                    # The opening recurs, so counting continuously from the
                    # first cap where it appears would overstate the answer.
                    self.assertLess(scores[-1], cap + 1 - openings.index(first))
                    if level == '6':
                        self.assertEqual(*map(sum, zip(*table.values())))
                        self.assertGreater(pooled, sum(scores[:2]))
                        self.assertGreater(unrestricted, tuple(scores[:2]))
                    else:
                        self.assertGreater(unrestricted[1], scores[0])
                    lhs, rhs = re.search(r'strips ([01]+) and ([01]+)', case.update).groups()
                    table[lhs], table[rhs] = table[rhs], table[lhs]
                    revised, *_, updated = _solve(table, runs, cap)
                    self.assertEqual(case.revised, both(revised, updated))
                    self.assertNotEqual(case.answer.split()[0], case.revised.split()[0])

    def test_rejects_other_levels(self):
        with self.assertRaises(ValueError):
            generate(57101, '4')
