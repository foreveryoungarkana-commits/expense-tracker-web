"""HTTP server providing a JSON REST API and modern single-page dashboard."""

from __future__ import annotations

import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Type
from urllib.parse import parse_qs, urlparse

from .db import ExpenseDB

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Expense Tracker Dashboard</title>
  <style>
    :root {
      --bg: #0f172a; --card: #1e293b; --border: #334155;
      --text: #f8fafc; --muted: #94a3b8;
      --green: #10b981; --red: #ef4444; --accent: #6366f1;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); padding: 2rem; }
    .container { max-width: 1020px; margin: 0 auto; }
    header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.5rem; flex-wrap: wrap; gap: 1rem; }
    h1 { font-size: 1.6rem; }
    .btn { background: var(--accent); color: #fff; border: none; padding: 0.55rem 1rem; border-radius: 8px; cursor: pointer; font-weight: 600; text-decoration: none; font-size: 0.9rem; }
    .btn:hover { opacity: 0.9; }
    .btn-danger { background: transparent; color: var(--red); border: 1px solid var(--border); padding: 0.25rem 0.6rem; border-radius: 6px; cursor: pointer; }
    .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; margin-bottom: 1.5rem; }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 1.25rem; }
    .card-label { color: var(--muted); font-size: 0.85rem; margin-bottom: 0.4rem; }
    .card-value { font-size: 1.7rem; font-weight: 700; }
    .green { color: var(--green); } .red { color: var(--red); }
    .grid { display: grid; grid-template-columns: 1fr 1.4fr; gap: 1.25rem; }
    @media (max-width: 820px) { .grid { grid-template-columns: 1fr; } }
    form { display: grid; gap: 0.75rem; margin-top: 0.75rem; }
    input, select { width: 100%; padding: 0.6rem 0.75rem; border-radius: 8px; border: 1px solid var(--border); background: var(--bg); color: var(--text); }
    table { width: 100%; border-collapse: collapse; margin-top: 0.75rem; font-size: 0.92rem; }
    th, td { text-align: left; padding: 0.65rem 0.5rem; border-bottom: 1px solid var(--border); }
    th { color: var(--muted); font-weight: 600; }
    .bar-wrap { margin-top: 0.75rem; display: grid; gap: 0.65rem; }
    .bar-row { display: grid; gap: 0.25rem; font-size: 0.88rem; }
    .bar-track { height: 10px; background: var(--bg); border-radius: 99px; overflow: hidden; }
    .bar-fill { height: 100%; background: var(--accent); border-radius: 99px; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>Personal Expense Tracker</h1>
      <div style="display:flex; gap:0.75rem; align-items:center;">
        <input type="month" id="monthFilter" style="width:auto;" />
        <a class="btn" id="exportBtn" href="/api/export.csv">Export CSV</a>
      </div>
    </header>

    <section class="cards">
      <div class="card"><div class="card-label">Total Income</div><div class="card-value green" id="income">$0.00</div></div>
      <div class="card"><div class="card-label">Total Expenses</div><div class="card-value red" id="expense">$0.00</div></div>
      <div class="card"><div class="card-label">Net Balance</div><div class="card-value" id="balance">$0.00</div></div>
    </section>

    <div class="grid">
      <div style="display:grid; gap:1.25rem; align-content:start;">
        <div class="card">
          <h3>Add Transaction</h3>
          <form id="txForm">
            <select id="txType"><option value="expense">Expense</option><option value="income">Income</option></select>
            <input id="category" placeholder="Category (e.g. Food, Salary, Rent)" required />
            <input id="amount" type="number" step="0.01" min="0.01" placeholder="Amount" required />
            <input id="description" placeholder="Description (optional)" />
            <input id="txDate" type="date" />
            <button class="btn" type="submit">Add Entry</button>
          </form>
        </div>

        <div class="card">
          <h3>Spending by Category</h3>
          <div class="bar-wrap" id="categoryBars"><span style="color:var(--muted)">No expenses yet.</span></div>
        </div>
      </div>

      <div class="card">
        <h3>Recent Transactions</h3>
        <table>
          <thead><tr><th>Date</th><th>Category</th><th>Note</th><th>Amount</th><th></th></tr></thead>
          <tbody id="txBody"></tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    const fmt = (n) => '$' + Number(n).toFixed(2);
    const monthInput = document.getElementById('monthFilter');
    document.getElementById('txDate').valueAsDate = new Date();

    async function refresh() {
      const m = monthInput.value;
      const qs = m ? `?month=${encodeURIComponent(m)}` : '';
      document.getElementById('exportBtn').href = `/api/export.csv${qs}`;

      const [summary, txs] = await Promise.all([
        fetch(`/api/summary${qs}`).then(r => r.json()),
        fetch(`/api/transactions${qs}`).then(r => r.json()),
      ]);

      document.getElementById('income').textContent = fmt(summary.total_income);
      document.getElementById('expense').textContent = fmt(summary.total_expense);
      const bal = document.getElementById('balance');
      bal.textContent = fmt(summary.balance);
      bal.className = 'card-value ' + (summary.balance >= 0 ? 'green' : 'red');

      const bars = document.getElementById('categoryBars');
      const entries = Object.entries(summary.expenses_by_category);
      if (!entries.length) {
        bars.innerHTML = '<span style="color:var(--muted)">No expenses recorded.</span>';
      } else {
        const maxVal = Math.max(...entries.map(e => e[1]), 1);
        bars.innerHTML = entries.map(([cat, val]) => `
          <div class="bar-row">
            <div style="display:flex;justify-content:space-between;"><span>${cat}</span><span>${fmt(val)}</span></div>
            <div class="bar-track"><div class="bar-fill" style="width:${(val/maxVal)*100}%"></div></div>
          </div>
        `).join('');
      }

      const tbody = document.getElementById('txBody');
      tbody.innerHTML = txs.map(t => `
        <tr>
          <td>${t.tx_date}</td>
          <td>${t.category}</td>
          <td style="color:var(--muted)">${t.description || '—'}</td>
          <td class="${t.tx_type === 'income' ? 'green' : 'red'}">${t.tx_type === 'income' ? '+' : '-'}${fmt(t.amount)}</td>
          <td><button class="btn-danger" onclick="removeTx(${t.id})">✕</button></td>
        </tr>
      `).join('') || '<tr><td colspan="5" style="color:var(--muted)">No transactions yet.</td></tr>';
    }

    async function removeTx(id) {
      await fetch(`/api/transactions/${id}`, { method: 'DELETE' });
      refresh();
    }

    document.getElementById('txForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      await fetch('/api/transactions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tx_type: document.getElementById('txType').value,
          category: document.getElementById('category').value,
          amount: parseFloat(document.getElementById('amount').value),
          description: document.getElementById('description').value,
          tx_date: document.getElementById('txDate').value || undefined,
        }),
      });
      e.target.reset();
      document.getElementById('txDate').valueAsDate = new Date();
      refresh();
    });

    monthInput.addEventListener('change', refresh);
    refresh();
  </script>
</body>
</html>
"""


def make_handler(db: ExpenseDB) -> Type[BaseHTTPRequestHandler]:
    """Create a request handler bound to a specific ExpenseDB instance."""

    class ExpenseHandler(BaseHTTPRequestHandler):
        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return  # Keep console/test output clean

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            month = qs.get("month", [None])[0]

            if parsed.path in {"/", "/index.html"}:
                body = DASHBOARD_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if parsed.path == "/api/transactions":
                tx_type = qs.get("type", [None])[0]
                category = qs.get("category", [None])[0]
                self._send_json(db.list_transactions(tx_type=tx_type, category=category, month=month))
                return

            if parsed.path == "/api/summary":
                self._send_json(db.get_summary(month=month))
                return

            if parsed.path == "/api/export.csv":
                csv_data = db.export_csv(month=month).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="expenses.csv"')
                self.send_header("Content-Length", str(len(csv_data)))
                self.end_headers()
                self.wfile.write(csv_data)
                return

            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            try:
                data = self._read_json()
                if parsed.path == "/api/transactions":
                    created = db.add_transaction(
                        tx_type=data.get("tx_type", "expense"),
                        category=data.get("category", ""),
                        amount=float(data.get("amount", 0)),
                        description=data.get("description", ""),
                        tx_date=data.get("tx_date"),
                    )
                    self._send_json(created, status=HTTPStatus.CREATED)
                    return

                if parsed.path == "/api/budgets":
                    updated = db.set_budget(
                        category=data.get("category", ""),
                        monthly_limit=float(data.get("monthly_limit", 0)),
                    )
                    self._send_json(updated, status=HTTPStatus.OK)
                    return
            except (ValueError, KeyError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path.startswith("/api/transactions/"):
                tx_id_str = parsed.path.rsplit("/", 1)[-1]
                if tx_id_str.isdigit() and db.delete_transaction(int(tx_id_str)):
                    self._send_json({"deleted": int(tx_id_str)})
                    return
                self._send_json({"error": "Transaction not found"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    return ExpenseHandler


def create_server(host: str = "127.0.0.1", port: int = 8000, db_path: Path | str = "expenses.db") -> ThreadingHTTPServer:
    db = ExpenseDB(db_path)
    return ThreadingHTTPServer((host, port), make_handler(db))


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Expense Tracker Web Dashboard.")
    parser.add_argument("--host", default="127.0.0.1", help="Host address to bind (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on (default: 8000).")
    parser.add_argument("--db", default="expenses.db", help="SQLite database file path.")
    args = parser.parse_args()

    server = create_server(args.host, args.port, args.db)
    print(f"Expense Tracker running at http://{args.host}:{args.port} (DB: {args.db})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
