"""
ವಿಜಯವಾಣಿ ದಿನಪತ್ರಿಕೆ - Newspaper Subscription Billing System
Flask + SQLite billing application for a newspaper delivery agent.
"""

import io
import os
import sqlite3
from datetime import date, datetime

from flask import (
    Flask,
    g,
    jsonify,
    render_template,
    request,
    send_file,
    abort,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "db", "billing.db")

AGENT_NAME = "JS Arun"
AGENT_ROLE = "ವಿಜಯವಾಣಿ ಏಜೆಂಟ್"
AGENT_CONTACT = "ಜಾನಕಲ್ - 9945534506"
PAPER_TITLE = "ವಿಜಯವಾಣಿ ದಿನಪತ್ರಿಕೆ"

app = Flask(__name__)


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT,
            village TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS bills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            receipt_no TEXT NOT NULL UNIQUE,
            customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
            bill_date TEXT NOT NULL,
            month TEXT NOT NULL,
            newspaper_amount REAL NOT NULL DEFAULT 0,
            old_balance REAL NOT NULL DEFAULT 0,
            total REAL NOT NULL DEFAULT 0,
            amount_paid REAL NOT NULL DEFAULT 0,
            balance REAL NOT NULL DEFAULT 0,
            notes TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS receipt_counter (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            last_number INTEGER NOT NULL DEFAULT 0
        );

        INSERT OR IGNORE INTO receipt_counter (id, last_number) VALUES (1, 0);

        CREATE INDEX IF NOT EXISTS idx_bills_customer ON bills(customer_id);
        CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone);
        """
    )
    conn.commit()
    conn.close()


def next_receipt_no(db):
    cur = db.execute(
        "UPDATE receipt_counter SET last_number = last_number + 1 WHERE id = 1"
    )
    row = db.execute("SELECT last_number FROM receipt_counter WHERE id = 1").fetchone()
    number = row["last_number"]
    return f"VV{number:06d}"


def format_month(month_str):
    """Render an internal 'YYYY-MM' month value as 'Month YYYY' for display."""
    try:
        return datetime.strptime(month_str, "%Y-%m").strftime("%B %Y")
    except (TypeError, ValueError):
        return month_str or ""


def bill_to_dict(row):
    return {
        "id": row["id"],
        "receipt_no": row["receipt_no"],
        "customer_id": row["customer_id"],
        "customer_name": row["name"],
        "phone": row["phone"],
        "village": row["village"],
        "bill_date": row["bill_date"],
        "month": row["month"],
        "month_label": format_month(row["month"]),
        "newspaper_amount": row["newspaper_amount"],
        "old_balance": row["old_balance"],
        "total": row["total"],
        "amount_paid": row["amount_paid"],
        "balance": row["balance"],
        "notes": row["notes"],
    }


BILL_SELECT = """
    SELECT bills.*, customers.name, customers.phone, customers.village
    FROM bills
    JOIN customers ON customers.id = bills.customer_id
"""


# ---------------------------------------------------------------------------
# Page routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return render_template(
        "index.html",
        paper_title=PAPER_TITLE,
        agent_name=AGENT_NAME,
        agent_role=AGENT_ROLE,
        agent_contact=AGENT_CONTACT,
        today=date.today().isoformat(),
        active_page="home",
    )


@app.route("/receipt/<int:bill_id>")
def receipt_view(bill_id):
    db = get_db()
    row = db.execute(f"{BILL_SELECT} WHERE bills.id = ?", (bill_id,)).fetchone()
    if row is None:
        abort(404)
    return render_template(
        "receipt.html",
        bills=[bill_to_dict(row)],
        paper_title=PAPER_TITLE,
        agent_name=AGENT_NAME,
        agent_role=AGENT_ROLE,
        agent_contact=AGENT_CONTACT,
        single=True,
    )


@app.route("/print6")
def print6_view():
    ids = _parse_ids(request.args.get("ids", ""))
    if not ids:
        abort(400, "No bill ids supplied")
    db = get_db()
    placeholders = ",".join("?" for _ in ids)
    rows = db.execute(
        f"{BILL_SELECT} WHERE bills.id IN ({placeholders})", ids
    ).fetchall()
    by_id = {row["id"]: bill_to_dict(row) for row in rows}
    ordered = [by_id[i] for i in ids if i in by_id]
    # pad to a multiple of 6 with blanks so the sheet always has 6 slots
    slots = list(ordered)
    while len(slots) % 6 != 0:
        slots.append(None)
    return render_template(
        "receipt.html",
        bills=slots,
        paper_title=PAPER_TITLE,
        agent_name=AGENT_NAME,
        agent_role=AGENT_ROLE,
        agent_contact=AGENT_CONTACT,
        single=False,
    )


def _parse_ids(raw):
    ids = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            ids.append(int(part))
    return ids


# ---------------------------------------------------------------------------
# PDF export (reportlab) — mirrors the on-screen / print receipt layout
# ---------------------------------------------------------------------------

def _draw_receipt(c, x, y, w, h, bill):
    from reportlab.lib.units import mm

    c.setLineWidth(1)
    c.roundRect(x, y, w, h, 4 * mm, stroke=1, fill=0)

    pad = 4 * mm
    inner_x = x + pad
    inner_w = w - 2 * pad
    cursor_y = y + h - pad

    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(x + w / 2, cursor_y - 10, PAPER_TITLE_ASCII)
    cursor_y -= 16

    c.setLineWidth(0.5)
    c.line(x + pad, cursor_y, x + w - pad, cursor_y)
    cursor_y -= 12

    if bill is None:
        c.setFont("Helvetica", 9)
        c.drawCentredString(x + w / 2, y + h / 2, "-")
        return

    c.setFont("Helvetica", 8)
    c.drawString(inner_x, cursor_y, f"Receipt No: {bill['receipt_no']}")
    c.drawRightString(inner_x + inner_w, cursor_y, f"Date: {bill['bill_date']}")
    cursor_y -= 11

    c.setFont("Helvetica-Bold", 9)
    c.drawString(inner_x, cursor_y, f"Customer: {bill['customer_name']}")
    cursor_y -= 11

    c.setFont("Helvetica", 8)
    c.drawString(inner_x, cursor_y, f"Village: {bill['village'] or '-'}")
    c.drawRightString(inner_x + inner_w, cursor_y, f"Month: {bill['month']}")
    cursor_y -= 11

    c.setFont("Helvetica", 8)
    c.drawString(inner_x, cursor_y, f"Phone: {bill['phone'] or '-'}")
    cursor_y -= 10

    c.line(x + pad, cursor_y, x + w - pad, cursor_y)
    cursor_y -= 12

    rows = [
        ("Old Balance", bill["old_balance"]),
        ("Current Month Amount", bill["newspaper_amount"]),
        ("Total", bill["total"]),
        ("Amount Paid", bill["amount_paid"]),
        ("Balance", bill["balance"]),
    ]
    c.setFont("Helvetica", 8)
    for label, value in rows:
        bold = label in ("Total", "Balance")
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 8)
        c.drawString(inner_x, cursor_y, label)
        c.drawRightString(inner_x + inner_w, cursor_y, f"Rs. {value:.2f}")
        cursor_y -= 10

    c.setFont("Helvetica", 6.5)
    footer_y = y + pad
    c.drawCentredString(x + w / 2, footer_y + 16, AGENT_NAME_ASCII)
    c.drawCentredString(x + w / 2, footer_y + 8, AGENT_ROLE_ASCII)
    c.drawCentredString(x + w / 2, footer_y, AGENT_CONTACT)


# ASCII-safe fallbacks for reportlab's base fonts (no Kannada glyph support
# without embedding a custom font); the on-screen/browser-print receipt is
# the source of truth for Kannada text, PDF uses transliteration hints.
PAPER_TITLE_ASCII = "Vijayavani Dinapatrike"
AGENT_NAME_ASCII = "JS Arun"
AGENT_ROLE_ASCII = "Vijayavani Agent"


@app.route("/receipt/<int:bill_id>/pdf")
def receipt_pdf(bill_id):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas as pdfcanvas
    from reportlab.lib.units import mm

    db = get_db()
    row = db.execute(f"{BILL_SELECT} WHERE bills.id = ?", (bill_id,)).fetchone()
    if row is None:
        abort(404)
    bill = bill_to_dict(row)

    buf = io.BytesIO()
    c = pdfcanvas.Canvas(buf, pagesize=A4)
    page_w, page_h = A4
    w, h = 90 * mm, 55 * mm
    x = (page_w - w) / 2
    y = page_h - h - 30 * mm
    _draw_receipt(c, x, y, w, h, bill)
    c.showPage()
    c.save()
    buf.seek(0)
    return send_file(
        buf,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{bill['receipt_no']}.pdf",
    )


@app.route("/print6/pdf")
def print6_pdf():
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas as pdfcanvas
    from reportlab.lib.units import mm

    ids = _parse_ids(request.args.get("ids", ""))
    if not ids:
        abort(400, "No bill ids supplied")
    db = get_db()
    placeholders = ",".join("?" for _ in ids)
    rows = db.execute(
        f"{BILL_SELECT} WHERE bills.id IN ({placeholders})", ids
    ).fetchall()
    by_id = {row["id"]: bill_to_dict(row) for row in rows}
    ordered = [by_id[i] for i in ids if i in by_id]
    slots = list(ordered)
    while len(slots) % 6 != 0:
        slots.append(None)

    buf = io.BytesIO()
    c = pdfcanvas.Canvas(buf, pagesize=A4)
    page_w, page_h = A4

    margin = 8 * mm
    gap = 4 * mm
    cols, rows_per_page = 2, 3
    cell_w = (page_w - 2 * margin - gap) / cols
    cell_h = (page_h - 2 * margin - 2 * gap) / rows_per_page

    for page_start in range(0, len(slots), 6):
        page_slots = slots[page_start : page_start + 6]
        for idx, bill in enumerate(page_slots):
            row_i, col_i = divmod(idx, cols)
            x = margin + col_i * (cell_w + gap)
            y = page_h - margin - (row_i + 1) * cell_h - row_i * gap
            _draw_receipt(c, x, y, cell_w, cell_h, bill)
        c.showPage()
    c.save()
    buf.seek(0)
    return send_file(
        buf,
        mimetype="application/pdf",
        as_attachment=True,
        download_name="receipts.pdf",
    )


# ---------------------------------------------------------------------------
# Collection List
# ---------------------------------------------------------------------------

@app.route("/collection-list")
def collection_list_view():
    return render_template(
        "collection_list.html",
        paper_title=PAPER_TITLE,
        agent_name=AGENT_NAME,
        agent_role=AGENT_ROLE,
        agent_contact=AGENT_CONTACT,
        current_month=date.today().strftime("%Y-%m"),
        active_page="collection",
    )


def _collection_rows(search, month, sort):
    db = get_db()
    clauses = []
    params = []
    if search:
        like = f"%{search}%"
        clauses.append("(customers.name LIKE ? OR customers.phone LIKE ?)")
        params += [like, like]
    if month:
        clauses.append("bills.month = ?")
        params.append(month)

    query = BILL_SELECT
    if clauses:
        query += " WHERE " + " AND ".join(clauses)

    if sort == "name":
        query += " ORDER BY customers.name COLLATE NOCASE ASC, bills.id ASC"
    else:
        query += " ORDER BY bills.id ASC"

    rows = db.execute(query, params).fetchall()
    bills = [bill_to_dict(r) for r in rows]
    for idx, bill in enumerate(bills, start=1):
        bill["serial_no"] = idx
    return bills


def _collection_totals(bills):
    customer_ids = {b["customer_id"] for b in bills}
    return {
        "total_customers": len(customer_ids),
        "total_bills": len(bills),
        "total_balance": sum(b["total"] for b in bills),
        "total_paid": sum(b["amount_paid"] for b in bills),
    }


def _collection_params():
    return (
        request.args.get("search", "").strip(),
        request.args.get("month", "").strip(),
        request.args.get("sort", "serial").strip(),
    )


@app.route("/billing-api/collection-list")
def api_collection_list():
    search, month, sort = _collection_params()
    bills = _collection_rows(search, month, sort)
    return jsonify({"rows": bills, "totals": _collection_totals(bills)})


@app.route("/collection-list/print")
def collection_list_print():
    search, month, sort = _collection_params()
    bills = _collection_rows(search, month, sort)
    totals = _collection_totals(bills)
    return render_template(
        "collection_print.html",
        paper_title=PAPER_TITLE,
        agent_name=AGENT_NAME,
        agent_role=AGENT_ROLE,
        agent_contact=AGENT_CONTACT,
        bills=bills,
        totals=totals,
        month_label=format_month(month) if month else "ಎಲ್ಲಾ ತಿಂಗಳು / All Months",
        generated_at=datetime.now().strftime("%d-%m-%Y %H:%M"),
    )


@app.route("/billing-api/collection-list/csv")
def api_collection_list_csv():
    import csv as csv_module

    search, month, sort = _collection_params()
    bills = _collection_rows(search, month, sort)
    totals = _collection_totals(bills)

    buf = io.StringIO()
    writer = csv_module.writer(buf)
    writer.writerow(
        ["Sl. No.", "Customer Name", "Phone Number", "Month", "Total Balance", "Amount Paid"]
    )
    for b in bills:
        writer.writerow(
            [
                b["serial_no"],
                b["customer_name"],
                b["phone"] or "",
                b["month_label"],
                f"{b['total']:.2f}",
                f"{b['amount_paid']:.2f}",
            ]
        )
    writer.writerow([])
    writer.writerow(
        [
            "",
            f"Total Customers: {totals['total_customers']}",
            "",
            "",
            f"{totals['total_balance']:.2f}",
            f"{totals['total_paid']:.2f}",
        ]
    )

    mem = io.BytesIO(buf.getvalue().encode("utf-8-sig"))
    return send_file(
        mem,
        mimetype="text/csv",
        as_attachment=True,
        download_name="collection_list.csv",
    )


@app.route("/billing-api/collection-list/xlsx")
def api_collection_list_xlsx():
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill

    search, month, sort = _collection_params()
    bills = _collection_rows(search, month, sort)
    totals = _collection_totals(bills)

    wb = Workbook()
    ws = wb.active
    ws.title = "Collection List"

    headers = ["Sl. No.", "Customer Name", "Phone Number", "Month", "Total Balance", "Amount Paid"]
    ws.append(headers)
    header_fill = PatternFill(start_color="F1E6C6", end_color="F1E6C6", fill_type="solid")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="7A2415")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    for b in bills:
        ws.append(
            [b["serial_no"], b["customer_name"], b["phone"] or "", b["month_label"], b["total"], b["amount_paid"]]
        )

    ws.append([])
    ws.append(["", f"TOTAL ({totals['total_customers']} customers)", "", "", totals["total_balance"], totals["total_paid"]])
    for cell in ws[ws.max_row]:
        cell.font = Font(bold=True)

    widths = [8, 28, 16, 14, 16, 16]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + i)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name="collection_list.xlsx",
    )


@app.route("/billing-api/collection-list/pdf")
def api_collection_list_pdf():
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

    search, month, sort = _collection_params()
    bills = _collection_rows(search, month, sort)
    totals = _collection_totals(bills)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, topMargin=14 * mm, bottomMargin=14 * mm, leftMargin=12 * mm, rightMargin=12 * mm
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "title", parent=styles["Title"], fontSize=16, textColor=colors.HexColor("#7a2415")
    )
    sub_style = ParagraphStyle("sub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#4a3d27"))

    elements = [
        Paragraph(f"{PAPER_TITLE_ASCII} - Collection List", title_style),
        Paragraph(
            f"Month: {format_month(month) if month else 'All Months'} &nbsp;|&nbsp; "
            f"Generated: {datetime.now().strftime('%d-%m-%Y %H:%M')}",
            sub_style,
        ),
        Spacer(1, 8),
    ]

    data = [["Sl. No.", "Customer Name", "Phone Number", "Month", "Total Balance", "Amount Paid"]]
    for b in bills:
        data.append(
            [
                str(b["serial_no"]),
                b["customer_name"],
                b["phone"] or "-",
                b["month_label"],
                f"Rs. {b['total']:.2f}",
                f"Rs. {b['amount_paid']:.2f}",
            ]
        )
    data.append(
        [
            "",
            f"TOTAL ({totals['total_customers']} customers)",
            "",
            "",
            f"Rs. {totals['total_balance']:.2f}",
            f"Rs. {totals['total_paid']:.2f}",
        ]
    )

    table = Table(data, colWidths=[16 * mm, 50 * mm, 30 * mm, 24 * mm, 30 * mm, 30 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1e6c6")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#7a2415")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d8c9a3")),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("ALIGN", (4, 0), (5, -1), "RIGHT"),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#fbf1de")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(table)

    doc.build(elements)
    buf.seek(0)
    return send_file(
        buf,
        mimetype="application/pdf",
        as_attachment=True,
        download_name="collection_list.pdf",
    )


# ---------------------------------------------------------------------------
# API — dashboard
# ---------------------------------------------------------------------------

@app.route("/billing-api/dashboard")
def api_dashboard():
    db = get_db()
    today = date.today().isoformat()
    month_prefix = date.today().strftime("%Y-%m")

    todays_collection = db.execute(
        "SELECT COALESCE(SUM(amount_paid), 0) AS v FROM bills WHERE bill_date = ?",
        (today,),
    ).fetchone()["v"]

    pending_balance = db.execute(
        """
        SELECT COALESCE(SUM(balance), 0) AS v FROM (
            SELECT balance, MAX(id) FROM bills GROUP BY customer_id
        )
        """
    ).fetchone()["v"]

    total_customers = db.execute("SELECT COUNT(*) AS v FROM customers").fetchone()["v"]
    total_bills = db.execute("SELECT COUNT(*) AS v FROM bills").fetchone()["v"]

    monthly_collection = db.execute(
        "SELECT COALESCE(SUM(amount_paid), 0) AS v FROM bills WHERE bill_date LIKE ?",
        (f"{month_prefix}%",),
    ).fetchone()["v"]

    return jsonify(
        {
            "todays_collection": todays_collection,
            "pending_balance": pending_balance,
            "total_customers": total_customers,
            "total_bills": total_bills,
            "monthly_collection": monthly_collection,
        }
    )


# ---------------------------------------------------------------------------
# API — customers
# ---------------------------------------------------------------------------

@app.route("/billing-api/customers/search")
def api_customers_search():
    q = request.args.get("q", "").strip()
    db = get_db()
    if not q:
        rows = db.execute(
            "SELECT * FROM customers ORDER BY id DESC LIMIT 20"
        ).fetchall()
    else:
        like = f"%{q}%"
        rows = db.execute(
            """
            SELECT * FROM customers
            WHERE name LIKE ? OR phone LIKE ? OR village LIKE ?
            ORDER BY id DESC LIMIT 20
            """,
            (like, like, like),
        ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/billing-api/customers/<int:customer_id>/history")
def api_customer_history(customer_id):
    db = get_db()
    customer = db.execute(
        "SELECT * FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    if customer is None:
        abort(404)
    bills = db.execute(
        f"{BILL_SELECT} WHERE bills.customer_id = ? ORDER BY bills.id DESC",
        (customer_id,),
    ).fetchall()
    bill_list = [bill_to_dict(b) for b in bills]
    previous_balance = bill_list[0]["balance"] if bill_list else 0
    return jsonify(
        {
            "customer": dict(customer),
            "previous_balance": previous_balance,
            "bills": bill_list,
        }
    )


# ---------------------------------------------------------------------------
# API — bills (CRUD)
# ---------------------------------------------------------------------------

def _resolve_customer(db, data):
    customer_id = data.get("customer_id")
    if customer_id:
        row = db.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
        if row is None:
            abort(400, "Unknown customer_id")
        name = data.get("customer_name") or row["name"]
        phone = data.get("phone") or row["phone"]
        village = data.get("village") or row["village"]
        db.execute(
            "UPDATE customers SET name = ?, phone = ?, village = ? WHERE id = ?",
            (name, phone, village, customer_id),
        )
        return customer_id

    name = (data.get("customer_name") or "").strip()
    if not name:
        abort(400, "customer_name is required")
    phone = (data.get("phone") or "").strip() or None
    village = (data.get("village") or "").strip() or None

    existing = None
    if phone:
        existing = db.execute(
            "SELECT * FROM customers WHERE phone = ?", (phone,)
        ).fetchone()
    if existing:
        db.execute(
            "UPDATE customers SET name = ?, village = ? WHERE id = ?",
            (name, village, existing["id"]),
        )
        return existing["id"]

    cur = db.execute(
        "INSERT INTO customers (name, phone, village) VALUES (?, ?, ?)",
        (name, phone, village),
    )
    return cur.lastrowid


@app.route("/billing-api/bills", methods=["GET"])
def api_bills_list():
    db = get_db()
    search = request.args.get("search", "").strip()
    month = request.args.get("month", "").strip()
    receipt_no = request.args.get("receipt_no", "").strip()

    clauses = []
    params = []
    if search:
        like = f"%{search}%"
        clauses.append(
            "(customers.name LIKE ? OR customers.phone LIKE ? OR customers.village LIKE ?)"
        )
        params += [like, like, like]
    if month:
        clauses.append("bills.month = ?")
        params.append(month)
    if receipt_no:
        clauses.append("bills.receipt_no LIKE ?")
        params.append(f"%{receipt_no}%")

    query = BILL_SELECT
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY bills.id DESC LIMIT 200"

    rows = db.execute(query, params).fetchall()
    return jsonify([bill_to_dict(r) for r in rows])


@app.route("/billing-api/bills/<int:bill_id>", methods=["GET"])
def api_bill_get(bill_id):
    db = get_db()
    row = db.execute(f"{BILL_SELECT} WHERE bills.id = ?", (bill_id,)).fetchone()
    if row is None:
        abort(404)
    return jsonify(bill_to_dict(row))


@app.route("/billing-api/bills", methods=["POST"])
def api_bill_create():
    data = request.get_json(force=True)
    db = get_db()
    customer_id = _resolve_customer(db, data)

    newspaper_amount = float(data.get("newspaper_amount") or 0)
    old_balance = float(data.get("old_balance") or 0)
    amount_paid = float(data.get("amount_paid") or 0)
    total = old_balance + newspaper_amount
    balance = total - amount_paid

    receipt_no = next_receipt_no(db)
    bill_date = data.get("bill_date") or date.today().isoformat()
    month = data.get("month") or datetime.fromisoformat(bill_date).strftime("%Y-%m")
    notes = data.get("notes") or None

    cur = db.execute(
        """
        INSERT INTO bills (
            receipt_no, customer_id, bill_date, month, newspaper_amount,
            old_balance, total, amount_paid, balance, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            receipt_no,
            customer_id,
            bill_date,
            month,
            newspaper_amount,
            old_balance,
            total,
            amount_paid,
            balance,
            notes,
        ),
    )
    db.commit()
    row = db.execute(f"{BILL_SELECT} WHERE bills.id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(bill_to_dict(row)), 201


@app.route("/billing-api/bills/<int:bill_id>", methods=["PUT"])
def api_bill_update(bill_id):
    data = request.get_json(force=True)
    db = get_db()
    existing = db.execute("SELECT * FROM bills WHERE id = ?", (bill_id,)).fetchone()
    if existing is None:
        abort(404)

    customer_id = _resolve_customer(db, {**data, "customer_id": data.get("customer_id") or existing["customer_id"]})

    newspaper_amount = float(data.get("newspaper_amount", existing["newspaper_amount"]))
    old_balance = float(data.get("old_balance", existing["old_balance"]))
    amount_paid = float(data.get("amount_paid", existing["amount_paid"]))
    total = old_balance + newspaper_amount
    balance = total - amount_paid
    bill_date = data.get("bill_date", existing["bill_date"])
    month = data.get("month", existing["month"])
    notes = data.get("notes", existing["notes"])

    db.execute(
        """
        UPDATE bills SET
            customer_id = ?, bill_date = ?, month = ?, newspaper_amount = ?,
            old_balance = ?, total = ?, amount_paid = ?, balance = ?, notes = ?
        WHERE id = ?
        """,
        (
            customer_id,
            bill_date,
            month,
            newspaper_amount,
            old_balance,
            total,
            amount_paid,
            balance,
            notes,
            bill_id,
        ),
    )
    db.commit()
    row = db.execute(f"{BILL_SELECT} WHERE bills.id = ?", (bill_id,)).fetchone()
    return jsonify(bill_to_dict(row))


@app.route("/billing-api/bills/<int:bill_id>", methods=["DELETE"])
def api_bill_delete(bill_id):
    db = get_db()
    db.execute("DELETE FROM bills WHERE id = ?", (bill_id,))
    db.commit()
    return jsonify({"success": True})


# ---------------------------------------------------------------------------
# Backup / restore
# ---------------------------------------------------------------------------

@app.route("/billing-api/backup")
def api_backup():
    db = get_db()
    db.commit()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        DB_PATH,
        mimetype="application/octet-stream",
        as_attachment=True,
        download_name=f"vijayavani_billing_backup_{timestamp}.db",
    )


@app.route("/billing-api/restore", methods=["POST"])
def api_restore():
    file = request.files.get("file")
    if file is None:
        abort(400, "No file uploaded")
    close_db(None)
    file.save(DB_PATH)
    return jsonify({"success": True})


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
