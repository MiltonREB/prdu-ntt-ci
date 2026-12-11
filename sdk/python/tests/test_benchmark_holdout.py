import itertools
import sys
import unittest
from collections import Counter
from pathlib import Path


SDK_PYTHON = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SDK_PYTHON))

from scripts.benchmark_holdout import (  # noqa: E402
    ARMS,
    HOLDOUT_SEEDS,
    balanced_method_orders,
)
from scripts.audit_holdout import has_balanced_method_order  # noqa: E402


class HoldoutOrderTests(unittest.TestCase):
    def test_seeded_orders_balance_each_arm_and_pairwise_order(self):
        assignments = balanced_method_orders(100000, 2, 2)
        orders = list(assignments.values())
        methods = ("candidate", *ARMS)

        self.assertEqual(tuple(assignments), HOLDOUT_SEEDS)
        self.assertEqual(set(orders), set(itertools.permutations(methods)))

        for method in methods:
            positions = Counter(order.index(method) for order in orders)
            self.assertEqual(set(positions.values()), {len(orders) // len(methods)})
            for other in methods:
                if method == other:
                    continue
                before = sum(
                    order.index(method) < order.index(other) for order in orders
                )
                self.assertEqual(before, len(orders) // 2)

    def test_independent_audit_rejects_duplicate_method_orders(self):
        assignments = balanced_method_orders(100000, 2, 2)
        rows = [
            {"method_order": list(order)}
            for order in assignments.values()
        ]
        self.assertTrue(has_balanced_method_order(rows))

        rows[-1]["method_order"] = rows[0]["method_order"]
        self.assertFalse(has_balanced_method_order(rows))


if __name__ == "__main__":
    unittest.main()
