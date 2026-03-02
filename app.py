# All imports must be at the top
from flask import Flask, request, redirect, session, render_template
from functools import wraps
import sqlite3
from datetime import date

app = Flask(__name__)
app.secret_key = "saucehub26"

# Redirect root URL to dashboard
@app.route('/')
def root():
    return redirect('/dashboard')

# =====================================================
# DATABASE INITIALIZATION
# =====================================================
def init_db():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS clients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT,
        phone TEXT,
        company TEXT,
        created_at TEXT
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        password TEXT,
        role TEXT
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT,
        product TEXT,
        quantity INTEGER,
        price REAL,
        total REAL
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS capital (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        description TEXT,
        amount REAL,
        date TEXT
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS fixed_costs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        description TEXT,
        amount REAL,
        date TEXT
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS running_costs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        description TEXT,
        amount REAL,
        date TEXT
    )
    """)

    c.execute("""
CREATE TABLE IF NOT EXISTS daily_closing (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT,
    opening_balance REAL,
    sales REAL,
    expenses REAL,
    closing_balance REAL
)
""")


    # Default users
    c.execute("SELECT * FROM users WHERE username='admin'")
    if not c.fetchone():
        c.execute("INSERT INTO users (username,password,role) VALUES (?,?,?)",
                  ("admin", "admin123", "admin"))

    c.execute("SELECT * FROM users WHERE username='manager'")
    if not c.fetchone():
        c.execute("INSERT INTO users (username,password,role) VALUES (?,?,?)",
                  ("manager", "manager123", "manager"))

    conn.commit()
    conn.close()

init_db()

# =====================================================
# AUTHENTICATION
# =====================================================
def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user' not in session:
            return redirect('/login')
        return f(*args, **kwargs)
    return wrapper

def role_required(role):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if session.get('role') != role:
                return "Access Denied"
            return f(*args, **kwargs)
        return wrapper
    return decorator


# =====================================================
# FINANCIAL CALCULATIONS (Moved up for dependency order)
# =====================================================
def get_today_summary():
    today = date.today().isoformat()
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("SELECT IFNULL(SUM(total),0) FROM sales WHERE date=?", (today,))
    today_sales = c.fetchone()[0]

    c.execute("SELECT IFNULL(SUM(amount),0) FROM running_costs WHERE date=?", (today,))
    today_running = c.fetchone()[0]

    c.execute("SELECT IFNULL(SUM(amount),0) FROM fixed_costs WHERE date=?", (today,))
    today_fixed = c.fetchone()[0]

    conn.close()

    today_expenses = today_running + today_fixed
    today_profit = today_sales - today_expenses

    return {
        "sales": today_sales,
        "expenses": today_expenses,
        "profit": today_profit
    }

def calculate_daily_balance():
    today = date.today().isoformat()
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    # Get today's sales
    c.execute("SELECT IFNULL(SUM(total),0) FROM sales WHERE date=?", (today,))
    sales = c.fetchone()[0]

    # Get today's expenses
    c.execute("SELECT IFNULL(SUM(amount),0) FROM running_costs WHERE date=?", (today,))
    running = c.fetchone()[0]

    c.execute("SELECT IFNULL(SUM(amount),0) FROM fixed_costs WHERE date=?", (today,))
    fixed = c.fetchone()[0]

    expenses = running + fixed

    # Get last closing balance
    c.execute("SELECT closing_balance FROM daily_closing ORDER BY id DESC LIMIT 1")
    last = c.fetchone()

    if last:
        opening_balance = last[0]
    else:
        # If first day, opening balance = startup capital
        c.execute("SELECT IFNULL(SUM(amount),0) FROM capital")
        opening_balance = c.fetchone()[0]

    closing_balance = opening_balance + sales - expenses

    conn.close()

    return opening_balance, sales, expenses, closing_balance

# =====================================================
# ROUTES FOR NEW PAGES AND DASHBOARD
# =====================================================

@app.route('/dashboard')
@login_required
def dashboard():
    summary = get_financial_summary()
    today = get_today_summary()
    # Calculate progress as percentage of capital recovered
    if summary['capital'] > 0:
        progress = min(100, round((summary['capital_recovery'] / summary['capital']) * 100, 2))
    else:
        progress = 0
    stats = {
        'sales': today['sales'],
        'expenses': today['expenses'],
        'profit': today['profit'],
        'capital': summary['capital'],
        'total_sales': summary['sales'],
        'total_expenses': summary['running'] + summary['fixed'],
        'total_profit': summary['profit'],
        'progress': progress,
        'recovery_status': summary['recovery_status'],
        'health': summary['health']
    }
    # Example recent activity (should be replaced with real queries)
    recent_activity = [
        {'icon': 'fa-coins', 'text': f"Sale recorded: UGX {today['sales']}", 'time': 'Today'},
        {'icon': 'fa-money-bill-wave', 'text': f"Expense added: UGX {today['expenses']}", 'time': 'Today'},
        {'icon': 'fa-piggy-bank', 'text': f"Capital added: UGX {summary['capital']}", 'time': 'Total'},
    ]
    return render_template('dashboard.html', stats=stats, recent_activity=recent_activity, year=date.today().year)

@app.route('/invoices')
@login_required
def invoices():
    return render_template('invoices.html', year=date.today().year)

@app.route('/expenses', methods=['GET', 'POST'])
@login_required
def expenses():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    msg = None
    if request.method == 'POST':
        description = request.form['description']
        amount = float(request.form['amount'])
        expense_date = request.form.get('date') or date.today().isoformat()
        frequency = request.form.get('frequency', 'daily')
        description_with_freq = f"[{frequency.capitalize()}] {description}"
        c.execute("INSERT INTO running_costs (description, amount, date) VALUES (?,?,?)", (description_with_freq, amount, expense_date))
        conn.commit()
        conn.close()
        return redirect('/expenses')
    c.execute("SELECT id, description, amount, date FROM running_costs ORDER BY date DESC, id DESC LIMIT 50")
    expenses = c.fetchall()
    conn.close()
    return render_template('expenses.html', year=date.today().year, expenses=expenses, msg=msg)

@app.route('/clients', methods=['GET', 'POST'])
@login_required
def clients():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    msg = None
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        phone = request.form['phone']
        company = request.form['company']
        created_at = date.today().isoformat()
        c.execute("INSERT INTO clients (name, email, phone, company, created_at) VALUES (?,?,?,?,?)", (name, email, phone, company, created_at))
        conn.commit()
        msg = 'Client added successfully!'
    c.execute("SELECT id, name, email, phone, company, created_at FROM clients ORDER BY created_at DESC, id DESC LIMIT 50")
    clients = c.fetchall()
    conn.close()
    return render_template('clients.html', year=date.today().year, clients=clients, msg=msg)

@app.route('/reports')
@login_required
def reports():
    return render_template('reports.html', year=date.today().year)

# =====================================================
# LOGIN ROUTES
# =====================================================
@app.route('/login', methods=['GET', 'POST'])
def login_route():
    return login()

def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE username=? AND password=?",
                  (username, password))
        user = c.fetchone()
        conn.close()

        if user:
            session['user'] = username
            session['role'] = user[3]
            return redirect('/dashboard')
        else:
            return "Invalid credentials"

    return render_template('simple_message.html', message=None, back_url=None, login_form=True)

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')

# ...existing code...
    return opening_balance, sales, expenses, closing_balance


def get_financial_summary():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("SELECT IFNULL(SUM(amount),0) FROM capital")
    capital = c.fetchone()[0]

    c.execute("SELECT IFNULL(SUM(total),0) FROM sales")
    sales = c.fetchone()[0]

    c.execute("SELECT IFNULL(SUM(amount),0) FROM running_costs")
    running = c.fetchone()[0]

    c.execute("SELECT IFNULL(SUM(amount),0) FROM fixed_costs")
    fixed = c.fetchone()[0]

    conn.close()

    expenses = running + fixed
    profit = sales - expenses
    capital_recovery = sales - running
    cash = profit

    recovery_status = "Recovered" if capital_recovery >= capital else "Not Recovered"
    health = "Healthy" if profit > 0 else "Loss"

    return {
        "capital": capital,
        "sales": sales,
        "running": running,
        "fixed": fixed,
        "profit": profit,
        "cash": cash,
        "capital_recovery": capital_recovery,
        "recovery_status": recovery_status,
        "health": health
    }

# ...existing code...

# =====================================================
# PROFIT TREND
# =====================================================
@app.route('/profit_trend')
@login_required
def profit_trend():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("""
        SELECT date, IFNULL(SUM(total),0)
        FROM sales
        GROUP BY date
        ORDER BY date
    """)
    sales_data = c.fetchall()

    profit_data = []

    for row in sales_data:
        date_value = row[0]
        sales = row[1]

        c.execute("SELECT IFNULL(SUM(amount),0) FROM running_costs WHERE date=?", (date_value,))
        running = c.fetchone()[0]

        c.execute("SELECT IFNULL(SUM(amount),0) FROM fixed_costs WHERE date=?", (date_value,))
        fixed = c.fetchone()[0]

        profit_data.append((date_value, sales - (running + fixed)))

    conn.close()

    dates = [row[0] for row in profit_data]
    profits = [row[1] for row in profit_data]

    return render_template('profit_trend.html', dates=dates, profits=profits)

def is_day_closed():
    today = date.today().isoformat()
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("SELECT * FROM daily_closing WHERE date=?", (today,))
    closed = c.fetchone()

    conn.close()
    return closed is not None

@app.route('/close_day')
@login_required
def close_day():
    today = date.today().isoformat()
    opening_balance, sales, expenses, closing_balance = calculate_daily_balance()

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    # Prevent duplicate closing for same date
    c.execute("SELECT * FROM daily_closing WHERE date=?", (today,))
    exists = c.fetchone()

    if not exists:
        c.execute("""
        INSERT INTO daily_closing (date, opening_balance, sales, expenses, closing_balance)
        VALUES (?,?,?,?,?)
        """, (today, opening_balance, sales, expenses, closing_balance))

        conn.commit()

    conn.close()

    return redirect('/dashboard')

@app.route('/cashbook')
@login_required
def cashbook():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("""
        SELECT date, opening_balance, sales, expenses, closing_balance
        FROM daily_closing
        ORDER BY date DESC
    """)
    records = c.fetchall()
    conn.close()

    rows = ""
    for r in records:
        rows += f"""
        <tr>
            <td>{r[0]}</td>
            <td>{r[1]}</td>
            <td>{r[2]}</td>
            <td>{r[3]}</td>
            <td>{r[4]}</td>
        </tr>
        """

    return render_template('cashbook.html', records=records)

@app.route('/monthly_summary')
@login_required
def monthly_summary():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    # Monthly totals
    c.execute("""
        SELECT strftime('%Y-%m', date),
               SUM(sales),
               SUM(expenses),
               SUM(closing_balance - opening_balance)
        FROM daily_closing
        GROUP BY strftime('%Y-%m', date)
        ORDER BY strftime('%Y-%m', date) DESC
    """)
    data = c.fetchall()

    rows = ""
    for d in data:
        month = d[0]
        total_sales = d[1]
        total_expenses = d[2]
        profit = d[3]

        rows += f"""
        <tr>
            <td>{month}</td>
            <td>{total_sales}</td>
            <td>{total_expenses}</td>
            <td>{profit}</td>
        </tr>
        """

    conn.close()

    return render_template('monthly_summary.html', data=data)
@app.route('/add_capital', methods=['GET', 'POST'])
@login_required
def add_capital():
    if is_day_closed():
        return render_template('simple_message.html', message="⚠ Today is already closed.", back_url='/dashboard')
    if request.method == 'POST':
        description = request.form['description']
        amount = float(request.form['amount'])
        entry_date = request.form.get('date') or date.today().isoformat()
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("INSERT INTO capital (description, amount, date) VALUES (?,?,?)", (description, amount, entry_date))
        conn.commit()
        conn.close()
        return redirect('/capital_table')
    return render_template('add_capital.html')

# Capital table view
@app.route('/capital_table')
@login_required
def capital_table():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT id, description, amount, date FROM capital ORDER BY date DESC, id DESC LIMIT 50")
    capital_entries = c.fetchall()
    conn.close()
    return render_template('capital_table.html', capital_entries=capital_entries, year=date.today().year)
@app.route('/add_fixed', methods=['GET', 'POST'])
@login_required
def add_fixed():
    if is_day_closed():
        return render_template('simple_message.html', message="⚠ Today is already closed.", back_url='/dashboard')
    if request.method == 'POST':
        description = request.form['description']
        amount = float(request.form['amount'])
        entry_date = request.form.get('date') or date.today().isoformat()
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("INSERT INTO fixed_costs (description, amount, date) VALUES (?,?,?)", (description, amount, entry_date))
        conn.commit()
        conn.close()
        return redirect('/fixed_costs_table')
    return render_template('add_fixed.html')

# Fixed costs table view
@app.route('/fixed_costs_table')
@login_required
def fixed_costs_table():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT id, description, amount, date FROM fixed_costs ORDER BY date DESC, id DESC LIMIT 50")
    fixed_entries = c.fetchall()
    conn.close()
    return render_template('fixed_costs_table.html', fixed_entries=fixed_entries, year=date.today().year)
@app.route('/add_running', methods=['GET', 'POST'])
@login_required
def add_running():
    if is_day_closed():
        return render_template('simple_message.html', message="⚠ Today is already closed.", back_url='/dashboard')
    if request.method == 'POST':
        description = request.form['description']
        amount = float(request.form['amount'])
        entry_date = request.form.get('date') or date.today().isoformat()
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("INSERT INTO running_costs (description, amount, date) VALUES (?,?,?)",
                  (description, amount, entry_date))
        conn.commit()
        conn.close()
        return redirect('/running_costs_table')
    return render_template('add_running.html')

# Running costs table view
@app.route('/running_costs_table')
@login_required
def running_costs_table():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT id, description, amount, date FROM running_costs ORDER BY date DESC, id DESC LIMIT 50")
    running_entries = c.fetchall()
    conn.close()
    return render_template('running_costs_table.html', running_entries=running_entries, year=date.today().year)
@app.route('/add_sale', methods=['GET', 'POST'])
@login_required
def add_sale():
    if is_day_closed():
        return render_template('simple_message.html', message="⚠ Today is already closed.", back_url='/dashboard')
    if request.method == 'POST':
        product = request.form['product']
        quantity = int(request.form['quantity'])
        price = float(request.form['price'])
        total = quantity * price
        sale_date = request.form.get('date') or date.today().isoformat()
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("""
            INSERT INTO sales (date, product, quantity, price, total)
            VALUES (?,?,?,?,?)
        """, (sale_date, product, quantity, price, total))
        conn.commit()
        conn.close()
        return redirect('/sales_table')
    return render_template('add_sale.html')

# Sales table view
@app.route('/sales_table')
@login_required
def sales_table():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT id, date, product, quantity, price, total FROM sales ORDER BY date DESC, id DESC LIMIT 50")
    sales_entries = c.fetchall()
    conn.close()
    return render_template('sales_table.html', sales_entries=sales_entries, year=date.today().year)

if __name__ == "__main__":
    app.run(debug=True)
