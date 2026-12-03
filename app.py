
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from flask import Flask, redirect, render_template, request, url_for

app = Flask(__name__)

DATABASE = Path(__file__).with_name("finance.db")


def get_db_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with get_db_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount REAL NOT NULL CHECK (amount > 0),
                category TEXT NOT NULL,
                transaction_type TEXT NOT NULL
                    CHECK (transaction_type IN ('income', 'expense')),
                description TEXT NOT NULL DEFAULT '',
                transaction_date TEXT NOT NULL
            )
        """)




@app.route("/")
def home():
    transaction_type = request.args.get("type", "all")
    period = request.args.get("period", "all")

    if transaction_type not in ("all", "income", "expense"):
        transaction_type = "all"

    if period not in ("all", "this_month", "last_month"):
        period = "all"

    today = date.today()

    if period == "this_month":
        date_from = today.replace(day=1).isoformat()
        date_to = (
            (today.replace(day=28) + timedelta(days=4))
            .replace(day=1)
            .isoformat()
        )

    elif period == "last_month":
        first_day_this_month = today.replace(day=1)
        last_day_previous_month = first_day_this_month - timedelta(days=1)
        date_from = last_day_previous_month.replace(day=1).isoformat()
        date_to = first_day_this_month.isoformat()

    else:
        date_from = None
        date_to = None

    conditions = []
    params = []

    if transaction_type != "all":
        conditions.append("transaction_type = ?")
        params.append(transaction_type)

    if date_from is not None:
        conditions.append("transaction_date >= ?")
        params.append(date_from)

    if date_to is not None:
        conditions.append("transaction_date < ?")
        params.append(date_to)

    query = "SELECT * FROM transactions"

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " ORDER BY transaction_date DESC, id DESC"

    with get_db_connection() as connection:
        transactions = connection.execute(
            query, params
        ).fetchall()

        totals = connection.execute("""
            SELECT
                COALESCE(SUM(
                    CASE WHEN transaction_type = 'income'
                    THEN amount ELSE 0 END
                ), 0) AS income,
                COALESCE(SUM(
                    CASE WHEN transaction_type = 'expense'
                    THEN amount ELSE 0 END
                ), 0) AS expense
            FROM transactions
        """).fetchone()

        # Доходы и расходы по дням за последние 30 дней
        start_date = (date.today() - timedelta(days=29)).isoformat()
        end_date = (date.today() + timedelta(days=1)).isoformat()

        daily_rows = connection.execute("""
            SELECT
                transaction_date,
                SUM(CASE
                    WHEN transaction_type = 'income'
                    THEN amount ELSE 0
                END) AS income,
                SUM(CASE
                    WHEN transaction_type = 'expense'
                    THEN amount ELSE 0
                END) AS expense
            FROM transactions
            WHERE transaction_date >= ?
              AND transaction_date < ?
            GROUP BY transaction_date
            ORDER BY transaction_date
        """, (start_date, end_date)).fetchall()

        # Расходы по категориям
        category_rows = connection.execute("""
            SELECT category, SUM(amount) AS total
            FROM transactions
            WHERE transaction_type = 'expense'
            GROUP BY category
            ORDER BY total DESC
        """).fetchall()

        daily_data = {
            row["transaction_date"]: row
            for row in daily_rows
        }

        chart_labels = []
        chart_income = []
        chart_expense = []

        for offset in range(30):
            current_date = date.today() - timedelta(days=29 - offset)
            date_key = current_date.isoformat()
            row = daily_data.get(date_key)

            chart_labels.append(current_date.strftime("%d.%m"))
            chart_income.append(
                round(row["income"], 2) if row else 0
            )
            chart_expense.append(
                round(row["expense"], 2) if row else 0
            )

        category_labels = [
            row["category"] for row in category_rows
        ]
        category_values = [
            round(row["total"], 2) for row in category_rows
        ]

    balance = totals["income"] - totals["expense"]

    return render_template(
        "index.html",
        transactions=transactions,
        income=totals["income"],
        expense=totals["expense"],
        balance=balance,
        transaction_type=transaction_type,
        period=period,
        chart_labels=chart_labels,
        chart_income=chart_income,
        chart_expense=chart_expense,
        category_labels=category_labels,
        category_values=category_values,
    )




@app.route("/add", methods=["POST"])
def add_transaction():
    amount_text = request.form.get("amount", "").strip()
    category = request.form.get("category", "").strip()
    transaction_type = request.form.get("transaction_type", "").strip()
    description = request.form.get("description", "").strip()
    transaction_date = request.form.get("transaction_date", "").strip()

    try:
        amount = round(float(amount_text), 2)
    except (ValueError, TypeError):
        return "Некорректная сумма.", 400

    if amount <= 0:
        return "Сумма должна быть больше нуля.", 400

    if not category or len(category) > 50:
        return "Укажи категорию длиной до 50 символов.", 400

    if transaction_type not in ("income", "expense"):
        return "Выбери корректный тип операции.", 400

    if not transaction_date:
        return "Укажи дату операции.", 400

    if len(description) > 200:
        return "Комментарий не должен превышать 200 символов.", 400

    try:
        from datetime import date
        date.fromisoformat(transaction_date)
    except ValueError:
        return "Некорректная дата.", 400

    with get_db_connection() as connection:
        connection.execute("""
            INSERT INTO transactions
                (amount, category, transaction_type,
                 description, transaction_date)
            VALUES (?, ?, ?, ?, ?)
        """, (
            amount,
            category,
            transaction_type,
            description,
            transaction_date,
        ))

    return redirect(url_for("home"))

@app.route("/delete/<int:transaction_id>", methods=["POST"])
def delete_transaction(transaction_id):
    with get_db_connection() as connection:
        connection.execute(
            "DELETE FROM transactions WHERE id = ?",
            (transaction_id,)
        )

    return redirect(url_for("home"))

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
