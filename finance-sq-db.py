from flask import Flask, request, redirect, url_for, render_template_string, session
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "dev-secret-key"  # replace later
DB_NAME = "finance.db"

# ---------------- Database Utilities ----------------
def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS income (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount REAL,
            source TEXT,
            date TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount REAL,
            category TEXT,
            date TEXT
        )
    """)

    conn.commit()
    conn.close()

# ---------------- Auth Routes ----------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_db()
        cur = conn.cursor()
        try:
            cur.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, generate_password_hash(password))
            )
            conn.commit()
        except sqlite3.IntegrityError:
            return "Username already exists"
        finally:
            conn.close()

        return redirect(url_for("login"))

    return render_template_string(REGISTER_HTML)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            return redirect(url_for("dashboard"))
        else:
            return "Invalid credentials"

    return render_template_string(LOGIN_HTML)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# ---------------- Protected Dashboard ----------------
@app.route("/", methods=["GET", "POST"])
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    report = None
    conn = get_db()

    if request.method == "POST":
        action = request.form.get("action")

        if action == "income":
            conn.execute(
                "INSERT INTO income (user_id, amount, source, date) VALUES (?, ?, ?, ?)",
                (session["user_id"], request.form["amount"], request.form["source"], request.form["date"])
            )
            conn.commit()

        elif action == "expense":
            conn.execute(
                "INSERT INTO expenses (user_id, amount, category, date) VALUES (?, ?, ?, ?)",
                (session["user_id"], request.form["amount"], request.form["category"], request.form["date"])
            )
            conn.commit()

        elif action == "report":
            month = request.form["month"].zfill(2)
            year = request.form["year"]

            income = conn.execute(
                "SELECT SUM(amount) FROM income WHERE user_id=? AND date LIKE ?",
                (session["user_id"], f"{year}-{month}%")
            ).fetchone()[0] or 0

            expenses = conn.execute(
                "SELECT SUM(amount) FROM expenses WHERE user_id=? AND date LIKE ?",
                (session["user_id"], f"{year}-{month}%")
            ).fetchone()[0] or 0

            report = {
                "period": f"{year}-{month}",
                "income": income,
                "expenses": expenses,
                "balance": income - expenses
            }

    conn.close()
    return render_template_string(DASHBOARD_HTML, report=report)

# ---------------- HTML ----------------
REGISTER_HTML = """
<h2>Register</h2>
<form method="post">
  <input name="username" placeholder="Username" required><br>
  <input name="password" type="password" placeholder="Password" required><br>
  <button>Register</button>
</form>
<a href="/login">Login</a>
"""

LOGIN_HTML = """
<h2>Login</h2>
<form method="post">
  <input name="username" placeholder="Username" required><br>
  <input name="password" type="password" placeholder="Password" required><br>
  <button>Login</button>
</form>
<a href="/register">Register</a>
"""

DASHBOARD_HTML = """
<h2>Dashboard</h2>
<a href="/logout">Logout</a>

<h3>Add Income</h3>
<form method="post">
  <input type="hidden" name="action" value="income">
  <input name="amount" placeholder="Amount" required>
  <input name="source" placeholder="Source" required>
  <input name="date" placeholder="YYYY-MM-DD" required>
  <button>Add</button>
</form>

<h3>Add Expense</h3>
<form method="post">
  <input type="hidden" name="action" value="expense">
  <input name="amount" placeholder="Amount" required>
  <input name="category" placeholder="Category" required>
  <input name="date" placeholder="YYYY-MM-DD" required>
  <button>Add</button>
</form>

<h3>Monthly Report</h3>
<form method="post">
  <input type="hidden" name="action" value="report">
  <input name="month" placeholder="MM" required>
  <input name="year" placeholder="YYYY" required>
  <button>Generate</button>
</form>

{% if report %}
<h3>Report {{ report.period }}</h3>
<p>Income: {{ report.income }}</p>
<p>Expenses: {{ report.expenses }}</p>
<p><strong>Balance: {{ report.balance }}</strong></p>
{% endif %}
"""

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
