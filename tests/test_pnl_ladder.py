import re
import unittest

from underbench.pnl_ladder import generate


def _replay(opening, initial, rows, lag):
    # Carry financed inventory rather than computing margin bands. Post each
    # funding bill against the inventory held when the bill actually arrives.
    position = initial.copy()
    price = {'A': 100, 'B': 100}

    def value():
        return sum(position[k] * price[k] for k in position)

    wallet = opening - value()
    bills = [(0, 0)] * lag
    for da, db, fa, fb, order in rows:
        price['A'] += da
        price['B'] += db
        bills.append((fa, fb))
        due_a, due_b = bills.pop(0)
        wallet -= due_a * position['A'] + due_b * position['B']
        units = sum(map(abs, position.values()))
        if units and wallet + value() <= units * 5:
            return None
        if order == '-':
            continue
        reduce, asset, qty = re.fullmatch(r'(R?)([AB])([+-]\d+)', order).groups()
        qty = int(qty)
        if reduce:
            unit = 1 if qty > 0 else -1
            for _ in range(abs(qty)):
                if position[asset] * unit < 0:
                    position[asset] += unit
                    wallet -= price[asset] * unit + 1
        else:
            # Tentatively fill, then roll the whole trade back on rejection.
            cost = price[asset] * qty + abs(qty)
            position[asset] += qty
            wallet -= cost
            if wallet + value() < 8 * sum(map(abs, position.values())):
                position[asset] -= qty
                wallet += cost
    return wallet + value()


def _book(text):
    header, _, *lines = text.strip().splitlines()
    opening, a, b = map(int, re.fullmatch(
        r'\$(\d+) equity, A ([+-]\d+), B ([+-]\d+)', header
    ).groups())
    rows = []
    for line in lines:
        _, *changes, order = line.split()
        rows.append((*map(int, changes), order))
    return [[_replay(opening + d, {'A': a, 'B': b}, rows, lag) for lag in range(3)]
            for d in range(61)]


def _optimal(left, right, cash):
    safe = {}
    for x in range(61):
        y = cash - x
        if not 0 <= y <= 60 or None in left[x] or None in right[y]:
            continue
        safe[x] = [left[x][lag] + right[y][lag] - cash for lag in range(3)]
    best = max(map(min, safe.values()))
    winners = [x for x in safe if min(safe[x]) == best]
    x = winners[0]
    y = cash - x
    lag = safe[x].index(best)
    edges = set()
    if len(winners) > 1:
        edges.add('multiple optimal splits')
    if safe[x].count(best) > 1:
        edges.add('multiple worst lags')
    if any(d not in safe for d in range(min(safe), max(safe))):
        edges.add('unsafe interior split')
    if min(left[x]) + min(right[y]) - cash != best:
        edges.add('different worst lags')
    return f'{len(safe)} {x} {y} {best} {lag}', edges


class PnlLadderTests(unittest.TestCase):
    def test_single_coin(self):
        outcomes = set()
        for seed in range(-8, 32):
            case = generate(seed, 'mic')
            buy, sell = map(int, re.findall(r'\$(\d+)', case.prompt))
            corrected, old = map(int, re.findall(r'\$(\d+)', case.update))
            self.assertEqual(old, sell)
            self.assertEqual(case.answer, str(sell - buy))
            self.assertNotEqual(case.answer, str(buy - sell))
            self.assertEqual(case.revised, str(corrected - buy))
            self.assertNotEqual(case.answer, case.revised)
            outcomes.add(sell > buy)
        self.assertEqual(outcomes, {True, False})

    def test_signed_position_and_total_charges(self):
        signs = set()
        for seed in range(-8, 40):
            case = generate(seed, 'warmup')
            qty, move, funding = map(int, re.findall(r'[+-]\d+', case.prompt))
            fee = int(re.search(r'Fee \$(\d+)', case.prompt)[1])
            corrected, old = map(int, re.findall(r'[+-]\d+', case.update))
            self.assertEqual(old, funding)
            # Buy and sell the whole position at the two marks, reversing the
            # cash flows for shorts. Apply the two total cash entries once.
            buy, sell = 100, 100 + move
            if qty < 0:
                buy, sell = sell, buy
            trade = abs(qty) * sell - abs(qty) * buy
            self.assertEqual(case.answer, str(trade + funding - fee))
            self.assertNotEqual(case.answer, str(trade + funding - abs(qty) * fee))
            self.assertEqual(case.revised, str(trade + corrected - fee))
            self.assertNotEqual(case.answer, case.revised)
            signs.add((qty > 0, funding > 0))
        self.assertEqual(len(signs), 4)

    def test_every_split_under_shared_lags(self):
        covered = set()
        for seed in range(-6, 18):
            with self.subTest(seed=seed):
                case = generate(seed, '4')
                left, right = case.prompt.split('LEFT: ')[1].split('\n\nRIGHT: ')
                left = _book(left)
                right = _book(right.split('\n\n')[0])
                cash = int(re.search(r'entire \$(\d+)', case.prompt)[1])
                corrected, old = map(int, re.findall(r'\$(\d+)', case.update))
                self.assertEqual(old, cash)
                expected, edges = _optimal(left, right, cash)
                revised, new_edges = _optimal(left, right, corrected)
                self.assertEqual(case.answer, expected)
                self.assertEqual(case.revised, revised)
                self.assertNotEqual(case.answer, case.revised)
                if 'separately' in case.pressure:
                    self.assertIn('different worst lags', edges)
                else:
                    self.assertGreater(cash, 0)
                covered.update(edges | new_edges)
        self.assertTrue({'multiple optimal splits', 'multiple worst lags',
                         'unsafe interior split', 'different worst lags'} <= covered, covered)
