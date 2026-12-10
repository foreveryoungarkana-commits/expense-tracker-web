"""Unit and HTTP integration tests for Expense Tracker Web."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from tracker.db import ExpenseDB
from tracker.server import create_server


class TestExpenseTracker(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test.db"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_db_operations_and_summary(self) -> None:
        db = ExpenseDB(self.db_path)
        db.add_transaction("income", "Salary", 3500.0, "Monthly pay", "2026-05-01")
        db.add_transaction("expense", "Food", 120.5, "Groceries", "2026-05-03")
        db.add_transaction("expense", "Food", 45.0, "Dinner", "2026-05-04")
        db.set_budget("Food", 150.0)

        summary = db.get_summary(month="2026-05")
        self.assertEqual(summary["total_income"], 3500.0)
        self.assertEqual(summary["total_expense"], 165.5)
        self.assertEqual(summary["balance"], 3334.5)
        self.assertTrue(summary["budgets"][0]["exceeded"])

        csv_text = db.export_csv(month="2026-05")
        self.assertIn("Groceries", csv_text)
        self.assertIn("Salary", csv_text)

    def test_http_rest_api(self) -> None:
        server = create_server("127.0.0.1", 0, self.db_path)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"

        try:
            # Dashboard HTML loads
            with urlopen(f"{base}/") as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("Personal Expense Tracker", resp.read().decode("utf-8"))

            # POST a transaction
            req = Request(
                f"{base}/api/transactions",
                data=json.dumps({"tx_type": "expense", "category": "Coffee", "amount": 5.5, "tx_date": "2026-05-10"}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req) as resp:
                self.assertEqual(resp.status, 201)
                created = json.loads(resp.read().decode("utf-8"))
                tx_id = created["id"]

            # GET summary
            with urlopen(f"{base}/api/summary") as resp:
                summary = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(summary["total_expense"], 5.5)

            # DELETE transaction
            del_req = Request(f"{base}/api/transactions/{tx_id}", method="DELETE")
            with urlopen(del_req) as resp:
                self.assertEqual(resp.status, 200)

            with urlopen(f"{base}/api/transactions") as resp:
                self.assertEqual(json.loads(resp.read().decode("utf-8")), [])
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
