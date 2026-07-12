import shutil
import sqlite3
import os
from datetime import datetime, date
from typing import Optional

DB_DIR = os.path.join(os.path.expanduser("~"), ".home_expenses")
DB_PATH = os.path.join(DB_DIR, "expenses.db")
BACKUP_DIR = os.path.join(DB_DIR, "backups")


SQL_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        amount REAL NOT NULL CHECK(amount > 0),
        category TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        date TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    )""",
    """CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE
    )""",
    """CREATE TABLE IF NOT EXISTS notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT NOT NULL,
        date TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    )""",
    """CREATE TABLE IF NOT EXISTS income (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        amount REAL NOT NULL CHECK(amount > 0),
        source TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        date TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    )""",
]


def get_connection():
    os.makedirs(DB_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    for stmt in SQL_SCHEMA:
        conn.execute(stmt)
    return conn


def init_db():
    conn = get_connection()
    default_categories = [
        "Food & Groceries", "Rent", "Utilities", "Transportation",
        "Healthcare", "Entertainment", "Shopping", "Insurance",
        "Education", "Savings", "Other",
    ]
    for cat in default_categories:
        conn.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (cat,))
    conn.commit()
    conn.close()


def add_expense(amount: float, category: str, description: str = "", expense_date: Optional[str] = None):
    if expense_date is None:
        expense_date = date.today().isoformat()
    conn = get_connection()
    conn.execute(
        "INSERT INTO expenses (amount, category, description, date) VALUES (?, ?, ?, ?)",
        (amount, category, description, expense_date),
    )
    conn.commit()
    expense_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.close()
    return expense_id


def get_expenses(
    category: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    search: Optional[str] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = 0,
    sort_by: str = "date",
    sort_dir: str = "desc",
):
    conn = get_connection()
    query = "SELECT * FROM expenses"
    params = []
    conditions = []
    if category:
        conditions.append("category = ?")
        params.append(category)
    if from_date:
        conditions.append("date >= ?")
        params.append(from_date)
    if to_date:
        conditions.append("date <= ?")
        params.append(to_date)
    if search:
        conditions.append("(description LIKE ? OR category LIKE ?)")
        params.extend([f"%{search}%", f"%{search}%"])
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    valid_sort = {"date", "amount", "category", "id"}
    if sort_by not in valid_sort:
        sort_by = "date"
    sort_dir = "ASC" if sort_dir.upper() == "ASC" else "DESC"
    query += f" ORDER BY {sort_by} {sort_dir}, id DESC"
    if limit:
        query += " LIMIT ? OFFSET ?"
        params.extend([limit, offset or 0])
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_expense_by_id(expense_id: int):
    conn = get_connection()
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_expense(expense_id: int, **kwargs):
    allowed = {"amount", "category", "description", "date"}
    fields = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
    if not fields:
        return False
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    params = list(fields.values()) + [expense_id]
    conn = get_connection()
    conn.execute(f"UPDATE expenses SET {set_clause} WHERE id = ?", params)
    conn.commit()
    affected = conn.total_changes
    conn.close()
    return affected > 0


def delete_expense(expense_id: int) -> bool:
    conn = get_connection()
    conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
    conn.commit()
    affected = conn.total_changes
    conn.close()
    return affected > 0


def get_categories():
    conn = get_connection()
    rows = conn.execute("SELECT name FROM categories ORDER BY name").fetchall()
    conn.close()
    return [row["name"] for row in rows]


def add_category(name: str):
    conn = get_connection()
    try:
        conn.execute("INSERT INTO categories (name) VALUES (?)", (name,))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def summary(category: Optional[str] = None, from_date: Optional[str] = None, to_date: Optional[str] = None):
    conn = get_connection()
    query = "SELECT COUNT(*) as count, SUM(amount) as total FROM expenses"
    params = []
    conditions = []
    if category:
        conditions.append("category = ?")
        params.append(category)
    if from_date:
        conditions.append("date >= ?")
        params.append(from_date)
    if to_date:
        conditions.append("date <= ?")
        params.append(to_date)
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    total = conn.execute(query, params).fetchone()

    cat_query = """
        SELECT category, COUNT(*) as count, SUM(amount) as total,
               ROUND(AVG(amount), 2) as avg, MAX(amount) as max
        FROM expenses
    """
    cat_conditions = []
    cat_params = []
    if category:
        cat_conditions.append("category = ?")
        cat_params.append(category)
    if from_date:
        cat_conditions.append("date >= ?")
        cat_params.append(from_date)
    if to_date:
        cat_conditions.append("date <= ?")
        cat_params.append(to_date)
    if cat_conditions:
        cat_query += " WHERE " + " AND ".join(cat_conditions)
    cat_query += " GROUP BY category ORDER BY total DESC"
    cat_rows = conn.execute(cat_query, cat_params).fetchall()

    monthly_query = """
        SELECT substr(date, 1, 7) as month, COUNT(*) as count, SUM(amount) as total
        FROM expenses
    """
    monthly_conditions = []
    monthly_params = []
    if category:
        monthly_conditions.append("category = ?")
        monthly_params.append(category)
    if from_date:
        monthly_conditions.append("date >= ?")
        monthly_params.append(from_date)
    if to_date:
        monthly_conditions.append("date <= ?")
        monthly_params.append(to_date)
    if monthly_conditions:
        monthly_query += " WHERE " + " AND ".join(monthly_conditions)
    monthly_query += " GROUP BY month ORDER BY month DESC"
    monthly_rows = conn.execute(monthly_query, monthly_params).fetchall()

    daily_query = """
        SELECT date, COUNT(*) as count, SUM(amount) as total
        FROM expenses
    """
    daily_conditions = []
    daily_params = []
    if category:
        daily_conditions.append("category = ?")
        daily_params.append(category)
    if from_date:
        daily_conditions.append("date >= ?")
        daily_params.append(from_date)
    if to_date:
        daily_conditions.append("date <= ?")
        daily_params.append(to_date)
    if daily_conditions:
        daily_query += " WHERE " + " AND ".join(daily_conditions)
    daily_query += " GROUP BY date ORDER BY date ASC"
    daily_rows = conn.execute(daily_query, daily_params).fetchall()

    inc_conditions = conditions.copy()
    inc_params = params.copy()
    inc_where = " WHERE " + " AND ".join(inc_conditions) if inc_conditions else ""
    income_total = conn.execute(
        f"SELECT COALESCE(SUM(amount),0) as total FROM income{inc_where}", inc_params
    ).fetchone()

    conn.close()
    return {
        "total": dict(total),
        "by_category": [dict(r) for r in cat_rows],
        "by_month": [dict(r) for r in monthly_rows],
        "by_day": [dict(r) for r in daily_rows],
        "income_total": income_total["total"],
    }


def list_backups():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    files = []
    for f in sorted(os.listdir(BACKUP_DIR), reverse=True):
        path = os.path.join(BACKUP_DIR, f)
        if os.path.isfile(path):
            size = os.path.getsize(path)
            mtime = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M:%S")
            files.append({"name": f, "size": size, "date": mtime})
    return files


def create_backup(name: Optional[str] = None) -> str:
    os.makedirs(BACKUP_DIR, exist_ok=True)
    if not os.path.exists(DB_PATH):
        raise FileNotFoundError("No database to back up.")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{name or 'backup'}_{timestamp}.db"
    dest = os.path.join(BACKUP_DIR, filename)
    shutil.copy2(DB_PATH, dest)
    return dest


def restore_backup(filename: str) -> str:
    src = os.path.join(BACKUP_DIR, filename) if not os.path.isabs(filename) else filename
    if not os.path.exists(src):
        raise FileNotFoundError(f"Backup not found: {src}")
    shutil.copy2(src, DB_PATH)
    return src


# ── Notes ──

def add_note(content: str, note_date: Optional[str] = None):
    if note_date is None:
        note_date = date.today().isoformat()
    conn = get_connection()
    conn.execute("INSERT INTO notes (content, date) VALUES (?, ?)", (content, note_date))
    conn.commit()
    nid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.close()
    return nid


def get_notes(limit=50, offset=0):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM notes ORDER BY date DESC, id DESC LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_note(note_id: int) -> bool:
    conn = get_connection()
    conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    conn.commit()
    affected = conn.total_changes
    conn.close()
    return affected > 0


# ── Income ──

def add_income(amount: float, source: str, description: str = "", income_date: Optional[str] = None):
    if income_date is None:
        income_date = date.today().isoformat()
    conn = get_connection()
    conn.execute(
        "INSERT INTO income (amount, source, description, date) VALUES (?, ?, ?, ?)",
        (amount, source, description, income_date),
    )
    conn.commit()
    iid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.close()
    return iid


def get_income(
    source: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    limit=50,
    offset=0,
    sort_by="date",
    sort_dir="desc",
):
    conn = get_connection()
    query = "SELECT * FROM income"
    params = []
    conditions = []
    if source:
        conditions.append("source = ?")
        params.append(source)
    if from_date:
        conditions.append("date >= ?")
        params.append(from_date)
    if to_date:
        conditions.append("date <= ?")
        params.append(to_date)
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    valid_sort = {"date", "amount", "source", "id"}
    if sort_by not in valid_sort:
        sort_by = "date"
    sort_dir = "ASC" if sort_dir.upper() == "ASC" else "DESC"
    query += f" ORDER BY {sort_by} {sort_dir}, id DESC"
    query += " LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_income_by_id(income_id: int):
    conn = get_connection()
    row = conn.execute("SELECT * FROM income WHERE id = ?", (income_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_income(income_id: int, **kwargs):
    allowed = {"amount", "source", "description", "date"}
    fields = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
    if not fields:
        return False
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    params = list(fields.values()) + [income_id]
    conn = get_connection()
    conn.execute(f"UPDATE income SET {set_clause} WHERE id = ?", params)
    conn.commit()
    affected = conn.total_changes
    conn.close()
    return affected > 0


def delete_income(income_id: int) -> bool:
    conn = get_connection()
    conn.execute("DELETE FROM income WHERE id = ?", (income_id,))
    conn.commit()
    affected = conn.total_changes
    conn.close()
    return affected > 0


def income_summary(from_date: Optional[str] = None, to_date: Optional[str] = None):
    conn = get_connection()
    conditions = []
    params = []
    if from_date:
        conditions.append("date >= ?")
        params.append(from_date)
    if to_date:
        conditions.append("date <= ?")
        params.append(to_date)
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    total = conn.execute(f"SELECT COUNT(*) as count, COALESCE(SUM(amount),0) as total FROM income{where}", params).fetchone()
    by_source = conn.execute(
        f"SELECT source, COUNT(*) as count, SUM(amount) as total FROM income{where} GROUP BY source ORDER BY total DESC",
        params,
    ).fetchall()
    conn.close()
    return {"total": dict(total), "by_source": [dict(r) for r in by_source]}


def income_sources():
    conn = get_connection()
    rows = conn.execute("SELECT DISTINCT source FROM income ORDER BY source").fetchall()
    conn.close()
    return [r["source"] for r in rows]
