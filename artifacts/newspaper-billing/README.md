# ವಿಜಯವಾಣಿ ದಿನಪತ್ರಿಕೆ — Newspaper Subscription Billing System

A Flask + SQLite billing app for a newspaper delivery agent (Vijayavani Dinapatrike),
built to closely match a handwritten paper receipt book.

## Stack

- Backend: Python 3.11, Flask
- Database: SQLite (`db/billing.db`)
- Frontend: server-rendered Jinja templates + vanilla JS/CSS (no build step)
- PDF export: ReportLab

## Run

The app is bound to a Replit workflow ("Newspaper Billing") that runs:

```
python newspaper-billing/app.py
```

It listens on `0.0.0.0:$PORT` (defaults to 5000 locally).

## Structure

```
newspaper-billing/
├── app.py                 # Flask app: routes, DB access, PDF generation
├── requirements.txt
├── db/billing.db          # SQLite database (created automatically)
├── templates/
│   ├── base.html
│   ├── index.html         # Main billing screen (dashboard, entry form, search, list)
│   └── receipt.html       # Print view — single receipt or 6-up A4 sheet
└── static/
    ├── css/style.css      # Main app styling
    ├── css/print.css      # @media print rules — 2x3 grid, 6 receipts per A4 sheet
    └── js/app.js          # Form calculation, search/autofill, CRUD, print/PDF triggers
```

## Features

- Bill entry with automatic Total/Balance calculation
- Customer auto-fill: searching an existing customer pulls in their old balance,
  previous receipts, and bill history
- Search bills by customer name, phone, village, month, or receipt number
- Auto-incrementing, non-repeating receipt numbers (`VV000001`, `VV000002`, ...)
- Print a single receipt or select multiple bills and print 6-up on one A4 sheet
  (2 columns × 3 rows, dedicated `print.css`)
- PDF download for a single receipt or a 6-up sheet
- Dashboard: today's collection, pending balance, total customers, total bills,
  monthly collection
- Backup (download the SQLite file) and restore (upload a `.db` file)

## Notes

- The receipt/print pages render the Kannada header, customer details, and
  agent footer exactly as configured in `app.py` (`PAPER_TITLE`, `AGENT_NAME`,
  `AGENT_ROLE`, `AGENT_CONTACT`).
- PDF export uses ReportLab's built-in fonts, which do not include Kannada
  glyphs, so PDFs show a transliterated header/footer. The on-screen and
  browser-print receipts (the primary printing method) render full Kannada
  text correctly.
