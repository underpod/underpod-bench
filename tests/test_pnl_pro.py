import re
import unittest

from underbench.pnl_pro import _bands, generate


def _replay(opening, initial, rows):
    # Replicate the perps as financed inventory: pay notional for buys,
    # collect it on sales, and revalue the holdings at each new price.
    qty = initial.copy()
    prices = [100, 80]
    cash = opening - sum(q * p for q, p in zip(qty, prices))
    for tick, da, db, fa, fb, order in rows:
        prices[0] += da
        prices[1] += db
        cash -= fa * qty[0] + fb * qty[1]
        value = cash + sum(q * p for q, p in zip(qty, prices))
        units = sum(map(abs, qty))
        if units and value <= 5 * units:
            return tick, value - 2 * units
        if order == '-':
            continue
        reduce, asset, signed = re.fullmatch(r'(R?)([AB])([+-]\d+)', order).groups()
        idx = 'AB'.index(asset)
        trade = int(signed)
        if reduce:
            direction = 1 if trade > 0 else -1
            for _ in range(abs(trade)):
                if qty[idx] * direction < 0:
                    qty[idx] += direction
                    cash -= prices[idx] * direction + 1
        else:
            after = qty.copy()
            after[idx] += trade
            if value - abs(trade) >= 8 * sum(map(abs, after)):
                cash -= prices[idx] * trade + abs(trade)
                qty = after
    return 'SAFE', cash + sum(q * p for q, p in zip(qty, prices))


def _key(opening, initial, rows):
    tick, final = _replay(opening, initial, rows)
    # Check every dollar; the set of safe balances need not be an interval.
    extra = 0
    if tick != 'SAFE':
        extra = next(d for d in range(1, 1000) if _replay(opening + d, initial, rows)[0] == 'SAFE')
    return f'{tick} {final} {extra}'


def _robust(opening, initial, rows):
    # Exhaustive, dollar-by-dollar simulation independent of band boundaries.
    delayed = []
    rates = (0, 0)
    for tick, da, db, fa, fb, order in rows:
        delayed.append((tick, da, db, *rates, order))
        rates = (fa, fb)
    safe = {}
    for deposit in range(61):
        outcomes = [_replay(opening + deposit, initial, tape) for tape in (rows, delayed)]
        if all(status == "SAFE" for status, _ in outcomes):
            safe[deposit] = min(value for _, value in outcomes) - deposit
    if not safe:
        return "NONE"
    starts = [d for d in safe if d-1 not in safe]
    ends = [d for d in safe if d+1 not in safe]
    ranges = ",".join(f"{a}-{b}" for a, b in zip(starts, ends, strict=True))
    best = max(safe, key=safe.get)
    return f"{ranges} {best} {safe[best]}"


class PnlProTests(unittest.TestCase):
    def test_replay_original_and_corrected_openings(self):
        for level in (1, 2, 3):
            for seed in range(-16, 48):
                with self.subTest(level=level, seed=seed):
                    case = generate(seed, level)
                    opening, a, b = map(int, re.search(
                        r'Open: \$(\d+) equity, A ([+-]\d+), B ([+-]\d+)', case.prompt
                    ).groups())
                    rows = []
                    for line in case.prompt.splitlines():
                        if re.match(r"^\d+ ", line):
                            t, *numbers, order = line.split()
                            rows.append((t, *map(int, numbers), order))
                    corrected, original = map(int, re.search(
                        r'opening equity was \$(\d+), not \$(\d+)', case.update
                    ).groups())
                    self.assertEqual(original, opening)
                    solve = _robust if level == 3 else _key
                    self.assertEqual(case.answer, solve(opening, [a, b], rows))
                    self.assertEqual(case.revised, solve(corrected, [a, b], rows))
                    self.assertNotEqual(case.answer, case.revised)

    def test_more_collateral_can_trigger_a_new_liquidation(self):
        # At $25 the order misses initial margin by $1. At $26 it fills
        # exactly, exposing a third contract to the second tick's $3 loss.
        rows = [(-1, 0, 0, 0, 'A+1'), (-2, 2, 1, -1, '-')]
        self.assertEqual(_bands(1, -1, rows), [
            (11, 1, 6, 1), (12, 2, 1, 6), (18, 0, 11, 0), (26, 2, 9, 1), (27, 0, 16, 0),
        ])

    def test_reduce_only_clips_a_short_and_cannot_add_to_a_long(self):
        # At $18 the account survives by $1. Only two contracts incur fees,
        # and the resulting flat A leg must not earn anything on later ticks.
        rows = [(1, 0, 0, 0, 'RA+3'), (-2, 0, 0, 0, 'RB+3'), (1, 1, 0, 0, '-')]
        self.assertEqual(_bands(-2, 1, rows), [(17, 1, 9, 1), (18, 0, 15, 0)])

    def test_funding_rescues_account_before_maintenance_check(self):
        rows = [(-2, 0, -1, 0, '-'), (1, 0, 0, 1, '-')]
        self.assertEqual(_bands(1, -1, rows), [(11, 1, 6, 1), (12, 0, 13, 0)])
