from flask import Flask, request, redirect, url_for, render_template_string, session
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "dev-secret-key"  # replace later

# ---------------- App Config ----------------
MAX_AMOUNT = 1_000_000  # sanity cap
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
            user_id INTEGER NOT NULL,
            amount REAL NOT NULL CHECK(amount > 0),
            source TEXT NOT NULL,
            date TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount REAL NOT NULL CHECK(amount > 0),
            category TEXT NOT NULL,
            date TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()

# ---------------- Auth Routes ----------------
@app.route("/register", methods=["GET", "POST"])
def register():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if len(username) < 3:
            error = "Username must be at least 3 characters"
        elif len(password) < 6:
            error = "Password must be at least 6 characters"
        else:
            conn = get_db()
            cur = conn.cursor()
            try:
                cur.execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password))
                )
                conn.commit()
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                error = "Username already exists"
            finally:
                conn.close()

    return render_template_string(REGISTER_HTML, error=error)

@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        conn.close()

        if not user or not check_password_hash(user["password_hash"], password):
            error = "Invalid username or password"
        else:
            session["user_id"] = user["id"]
            return redirect(url_for("dashboard"))

    return render_template_string(LOGIN_HTML, error=error)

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
    message = None
    conn = get_db()

    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "income":
                amount = float(request.form["amount"])
                if amount <= 0 or amount > MAX_AMOUNT:
                    raise ValueError
                conn.execute(
                    "INSERT INTO income (user_id, amount, source, date) VALUES (?, ?, ?, ?)",
                    (session["user_id"], amount, request.form["source"].strip(), request.form["date"])
                )
                conn.commit()
                message = "Income added"

            elif action == "expense":
                amount = float(request.form["amount"])
                if amount <= 0 or amount > MAX_AMOUNT:
                    raise ValueError
                conn.execute(
                    "INSERT INTO expenses (user_id, amount, category, date) VALUES (?, ?, ?, ?)",
                    (session["user_id"], amount, request.form["category"].strip(), request.form["date"])
                )
                conn.commit()
                message = "Expense added"

            elif action == "delete_income":
                conn.execute(
                    "DELETE FROM income WHERE id=? AND user_id=?",
                    (request.form["id"], session["user_id"])
                )
                conn.commit()
                message = "Income deleted"

            elif action == "delete_expense":
                conn.execute(
                    "DELETE FROM expenses WHERE id=? AND user_id=?",
                    (request.form["id"], session["user_id"])
                )
                conn.commit()
                message = "Expense deleted"

            elif action == "report":
                month = request.form["month"].zfill(2)
                year = request.form["year"]

                income = conn.execute(
                    "SELECT COALESCE(SUM(amount),0) FROM income WHERE user_id=? AND date LIKE ?",
                    (session["user_id"], f"{year}-{month}%")
                ).fetchone()[0]

                expenses = conn.execute(
                    "SELECT COALESCE(SUM(amount),0) FROM expenses WHERE user_id=? AND date LIKE ?",
                    (session["user_id"], f"{year}-{month}%")
                ).fetchone()[0]

                report = {
                    "period": f"{year}-{month}",
                    "income": income,
                    "expenses": expenses,
                    "balance": income - expenses
                }
        except Exception:
            message = "Invalid input"

    incomes = conn.execute(
        "SELECT * FROM income WHERE user_id=? ORDER BY date DESC",
        (session["user_id"],)
    ).fetchall()

    expenses = conn.execute(
        "SELECT * FROM expenses WHERE user_id=? ORDER BY date DESC",
        (session["user_id"],)
    ).fetchall()

    income_chart = conn.execute(
    """
    SELECT substr(date,1,7) AS month, SUM(amount)
    FROM income
    WHERE user_id=?
    GROUP BY month
    ORDER BY month
    """,
    (session["user_id"],)
    ).fetchall()

    expense_chart = conn.execute(
        """
        SELECT substr(date,1,7) AS month, SUM(amount)
        FROM expenses
        WHERE user_id=?
        GROUP BY month
        ORDER BY month
        """,
        (session["user_id"],)
    ).fetchall()


   
    conn.close()
    return render_template_string(
    DASHBOARD_HTML,
    report=report,
    message=message,
    incomes=incomes,
    expenses=expenses,
    income_chart=income_chart,
    expense_chart=expense_chart
)

   

# ---------------- HTML ----------------
REGISTER_HTML = """
<!DOCTYPE html>
<html>
<head>
  <title>Register</title>
  <link rel="stylesheet" href="{{ url_for('static', filename='css/auth.css') }}">
</head>
<body>
<div class ='register'>
<div><h2 class='register-text'>Register</h2></div>
{% if error %}<p class="error">{{ error }}</p>{% endif %}

<div><form method="post">
  <div><input name="username" placeholder="Username" required></div>
  <div><input name="password" type="password" placeholder="Password" required></div>
  <div><button>Register</button></div>
  <div><p>Already have an account?<span><a href="/login">Login</a></span></p></div>
</form></div>


</div>
</body>
</html>
"""


LOGIN_HTML = """
<!DOCTYPE html>
<html>
<head>
  <title>Login</title>
  <link rel="stylesheet" href="{{ url_for('static', filename='css/auth.css') }}">
</head>
<body >
<div class = 'login'>
<div><h2 class='login-text'>Welcome back</h2></div>
{% if error %}<p class="error">{{ error }}</p>{% endif %}
<div >
<form method="post">
  <div><input name="username" placeholder="Username" required></div>
  <div><input name="password" type="password" placeholder="Password" required></div>
  <div><button>Login</button><div>
  <div><p>Don't have an account? <span><a href="/register">Register</a> </span></p> </div>
  
</form>
</div>
</div>

</body>
</html>
"""


DASHBOARD_HTML = """
<!DOCTYPE html>
<html>
<head>
  <title>Dashboard</title>
  <link rel="stylesheet" href="{{ url_for('static', filename='css/dashboard.css') }}">
</head>
<body>
<div class='container'>

<header>
<div>  <h2>Welcome Boss</h2></div>
<div class='log-out'>  <a href="/logout">Logout</a></div>
</header>

{% if message %}<p class="message">{{ message }}</p>{% endif %}
<div class='form-container'>
<section>
<h3>Add Income</h3>
<form method="post" class ='stack-form'>
  <input type="hidden" name="action" value="income">
  <input name="amount" type="number" step="0.01" required>
  <input name="source" placeholder="Source" required>
  <input name="date" type="date" required>
  <button>Add</button>
</form>
</section>

<section>
<h3>Add Expense</h3>
<form method="post" class = 'stack-form'>
  <input type="hidden" name="action" value="expense">
  <input name="amount" type="number" step="0.01" required>
  <input name="category" placeholder="Category" required>
  <input name="date" type="date" required>
  <button>Add</button>
</form>
</section>
</div>

<div class='form-container'>
<section class='income-records'>
<h3>Income Records</h3>
<table>
<tr><th>Date</th><th>Source</th><th>Amount</th><th>Action</th></tr>
{% for i in incomes %}
<tr>
<td>{{ i.date }}</td>
<td>{{ i.source }}</td>
<td>{{ i.amount }}</td>
<td>
<form method="post">
<input type="hidden" name="action" value="delete_income">
<input type="hidden" name="id" value="{{ i.id }}">
<button>Delete</button>
</form>
</td>
</tr>
{% endfor %}
</table>
</section>


<section class='expense-records'>
<h3>Expense Records</h3>
<table>
<tr><th>Date</th><th>Category</th><th>Amount</th><th>Action</th></tr>
{% for e in expenses %}
<tr>
<td>{{ e.date }}</td>
<td>{{ e.category }}</td>
<td>{{ e.amount }}</td>
<td>
<form method="post">
<input type="hidden" name="action" value="delete_expense">
<input type="hidden" name="id" value="{{ e.id }}">
<button>Delete</button>
</form>
</td>
</tr>
{% endfor %}
</table>
</section>
</div>

<section class='chart'>
<h3>Monthly Trends</h3>
<canvas id="trendChart"></canvas>
</section>

<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<script>
const labels = [
  {% for i in income_chart %}
    "{{ i[0] }}",
  {% endfor %}
];

const incomeData = [
  {% for i in income_chart %}
    {{ i[1] }},
  {% endfor %}
];

const expenseData = [
  {% for e in expense_chart %}
    {{ e[1] }},
  {% endfor %}
];

new Chart(document.getElementById('trendChart'), {
  type: 'line',
  data: {
    labels: labels,
    datasets: [
      {
        label: 'Income',
        data: incomeData,
        tension: 0.3
      },
      {
        label: 'Expenses',
        data: expenseData,
        tension: 0.3
      }
    ]
  }
});
</script>

<section class='monthly-records'>
<h3>Monthly Report</h3>
<form method="post" >
  <input type="hidden" name="action" value="report">
  <input name="month" placeholder="MM" required>
  <input name="year" placeholder="YYYY" required>
  <button>Generate</button>
</form>
</section>
</div>

{% if report %}
<p><strong>{{ report.period }}</strong></p>
<p>Income: {{ report.income }}</p>
<p>Expenses: {{ report.expenses }}</p>
<p>Balance: {{ report.balance }}</p>
{% endif %}

</body>
</html>
"""


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
