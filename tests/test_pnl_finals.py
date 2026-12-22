import re
import unittest
from itertools import product

from underbench.pnl_finals import generate


def audit(prompt, fee, extra):
    rows = []
    for line in prompt.splitlines():
        if re.match('[A-D]: ', line):
            _, a, b, cost, _, *closes = line.split()
            rows.append((int(a), int(b), int(cost), [tuple(map(int, pair.split('/'))) for pair in closes]))
    hard = len(rows) == 4
    limit = 2 if hard else 1
    choices = [pair for pair in product(range(-limit, limit+1), repeat=2) if sum(map(abs,pair)) <= 2]
    feasible = 0
    best = None

    def search(positions, spare, worst, total):
        nonlocal feasible, best
        index = len(positions)//2-1
        if index == len(rows):
            feasible += 1
            key = (-worst, -total, 5-spare, *positions)
            if best is None or key < best:
                best = key
            return
        a,b = positions[:2]
        da,db,bill,closes = rows[index]
        opening = abs(a)+abs(b)
        equity = 24 + a*da + b*db - opening - bill - extra
        if equity < 4*opening+1:
            return
        for x,y in choices:
            units = abs(x-a)+abs(y-b)
            if units > spare:
                continue
            balance = equity - units*fee
            if (x > a and y > b) or (x < a and y < b):
                balance -= 2
            margin = abs(x)+abs(y)
            if balance < 6*margin:
                continue
            outcomes = [balance + q*i + y*j - loss for i,j,loss in closes for q in ((x,a) if hard else (x,))]
            if min(outcomes) > 4*margin:
                search((*positions,x,y), spare-units, min(worst, *outcomes), total+sum(outcomes))

    for opening in choices:
        search(opening,5,float('inf'),0)
    return ' '.join(map(str, (feasible, -best[0], -best[1], *best[2:])))


class SponsorTests(unittest.TestCase):
    def test_menus_and_corrected_bills(self):
        for level in ('5', '6'):
            for seed in range(58201, 58221):
                with self.subTest(level=level, seed=seed):
                    c = generate(seed, level)
                    for extra, key in [(0, c.answer), (2, c.revised)]:
                        self.assertEqual(' '.join(audit(c.prompt, f, extra) for f in (1, 2)), key)
