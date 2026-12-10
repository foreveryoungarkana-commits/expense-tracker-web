"""SQLite storage layer for personal finances, categories, and CSV export."""

from __future__ import annotations

from contextlib import contextmanager
import csv
import io
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional


class ExpenseDB:
    """Thread-safe lightweight SQLite wrapper for income and expense tracking."""

    def __init__(self, db_path: Path | str = "expenses.db") -> None:
        self.db_path = str(db_path)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tx_type TEXT NOT NULL CHECK(tx_type IN ('income', 'expense')),
                    category TEXT NOT NULL,
                    amount REAL NOT NULL CHECK(amount > 0),
                    description TEXT NOT NULL DEFAULT '',
                    tx_date TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS budgets (
                    category TEXT PRIMARY KEY,
                    monthly_limit REAL NOT NULL CHECK(monthly_limit > 0)
                )
                """
            )

    def add_transaction(
        self,
        tx_type: str,
        category: str,
        amount: float,
        description: str = "",
        tx_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        if tx_type not in {"income", "expense"}:
            raise ValueError("tx_type must be 'income' or 'expense'.")
        clean_cat = category.strip()
        if not clean_cat:
            raise ValueError("Category cannot be empty.")
        if amount <= 0:
            raise ValueError("Amount must be greater than zero.")
        chosen_date = tx_date or date.today().isoformat()

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO transactions (tx_type, category, amount, description, tx_date)
                VALUES (?, ?, ?, ?, ?)
                """,
                (tx_type, clean_cat, round(float(amount), 2), description.strip(), chosen_date),
            )
            tx_id = cur.lastrowid
            row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
            return dict(row)

    def list_transactions(
        self,
        tx_type: Optional[str] = None,
        category: Optional[str] = None,
        month: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM transactions WHERE 1=1"
        params: List[Any] = []
        if tx_type in {"income", "expense"}:
            query += " AND tx_type = ?"
            params.append(tx_type)
        if category:
            query += " AND LOWER(category) = LOWER(?)"
            params.append(category.strip())
        if month:
            query += " AND substr(tx_date, 1, 7) = ?"
            params.append(month)
        query += " ORDER BY tx_date DESC, id DESC"

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def delete_transaction(self, tx_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
            return cur.rowcount > 0

    def set_budget(self, category: str, monthly_limit: float) -> Dict[str, Any]:
        clean_cat = category.strip()
        if not clean_cat:
            raise ValueError("Category cannot be empty.")
        if monthly_limit <= 0:
            raise ValueError("Monthly limit must be greater than zero.")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO budgets (category, monthly_limit) VALUES (?, ?)
                ON CONFLICT(category) DO UPDATE SET monthly_limit = excluded.monthly_limit
                """,
                (clean_cat, round(float(monthly_limit), 2)),
            )
        return {"category": clean_cat, "monthly_limit": round(float(monthly_limit), 2)}

    def get_summary(self, month: Optional[str] = None) -> Dict[str, Any]:
        txs = self.list_transactions(month=month)
        total_income = round(sum(t["amount"] for t in txs if t["tx_type"] == "income"), 2)
        total_expense = round(sum(t["amount"] for t in txs if t["tx_type"] == "expense"), 2)

        by_category: Dict[str, float] = {}
        for t in txs:
            if t["tx_type"] == "expense":
                by_category[t["category"]] = round(by_category.get(t["category"], 0.0) + t["amount"], 2)

        with self._connect() as conn:
            budgets = {row["category"]: row["monthly_limit"] for row in conn.execute("SELECT * FROM budgets").fetchall()}

        budget_status = []
        for cat, limit_amt in sorted(budgets.items()):
            spent = by_category.get(cat, 0.0)
            pct = round((spent / limit_amt) * 100, 1) if limit_amt > 0 else 0.0
            budget_status.append(
                {
                    "category": cat,
                    "limit": limit_amt,
                    "spent": spent,
                    "percent": pct,
                    "exceeded": spent > limit_amt,
                }
            )

        return {
            "month": month or "all",
            "total_income": total_income,
            "total_expense": total_expense,
            "balance": round(total_income - total_expense, 2),
            "transaction_count": len(txs),
            "expenses_by_category": dict(sorted(by_category.items(), key=lambda kv: kv[1], reverse=True)),
            "budgets": budget_status,
        }

    def export_csv(self, month: Optional[str] = None) -> str:
        txs = self.list_transactions(month=month)
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=["id", "tx_date", "tx_type", "category", "amount", "description"])
        writer.writeheader()
        for tx in txs:
            writer.writerow(tx)
        return buf.getvalue()
