import re
import unittest
from decimal import Decimal

from underbench.pnl import generate


class PnlTests(unittest.TestCase):
    def test_reconcile_each_exit_and_replace_one_funding_post(self):
        for seed in range(32):
            with self.subTest(seed=seed):
                case = generate(seed)
                cash = Decimal(re.search(r"Opening withdrawable: (\S+)", case.prompt)[1])
                fills = re.findall(r"FILL (BUY|SELL) (\d+) @ (\S+) fee (\S+)", case.prompt)
                (side, size, entry, fee), exit1, exit2 = fills
                cash -= Decimal(fee)
                self.assertEqual(int(size), int(exit1[1]) + int(exit2[1]))
                for close_side, qty, price, fee in (exit1, exit2):
                    self.assertNotEqual(side, close_side)
                    self.assertGreater(int(qty), 0)
                    move = Decimal(price) - Decimal(entry)
                    cash += int(qty) * (move if side == "BUY" else -move) - Decimal(fee)

                funding = dict(re.findall(r"(\d\d:\d\d) FUNDING (\S+)", case.prompt))
                self.assertEqual(case.answer, f"{cash + sum(map(Decimal, funding.values())):.2f}")
                time, replacement = re.search(
                    r"(\d\d:\d\d) FUNDING entry with (\S+)", case.update
                ).groups()
                self.assertIn(time, funding)
                funding[time] = replacement
                self.assertNotEqual(case.answer, case.revised)
                self.assertEqual(case.revised, f"{cash + sum(map(Decimal, funding.values())):.2f}")
