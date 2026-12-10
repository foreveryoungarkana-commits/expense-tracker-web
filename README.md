# Expense Tracker Web

A clean, full-stack personal finance and budget tracker written in Python with **zero external dependencies** — powered by `sqlite3`, `http.server`, and a modern dark-mode single-page dashboard.

## Features

- **Interactive Web Dashboard**: Track income, expenses, net balance, and category spending bars directly in your browser.
- **Month Filtering**: Filter totals, charts, and transaction lists by any `YYYY-MM` month.
- **SQLite Persistence**: Automatic schema initialization with validated transaction and budget tables.
- **JSON REST API**:
  - `GET /api/transactions?month=YYYY-MM&type=expense&category=Food`
  - `POST /api/transactions`
  - `DELETE /api/transactions/<id>`
  - `GET /api/summary?month=YYYY-MM`
  - `POST /api/budgets`
  - `GET /api/export.csv`
- **One-Click CSV Export**: Download your filtered or full transaction history for Excel or Google Sheets.

## Quick Start

```bash
python -m tracker --port 8000
```

Then open `http://127.0.0.1:8000` in your browser.

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT
