import argparse
import csv
import os
import sys
from datetime import datetime

from models import (
    init_db,
    add_expense, get_expenses, get_expense_by_id, update_expense, delete_expense,
    get_categories, add_category,
    summary,
    create_backup, list_backups, restore_backup,
    add_note, get_notes, delete_note,
    add_income, get_income, get_income_by_id, update_income, delete_income,
    income_summary, income_sources,
)


def _format_table(rows, headers):
    col_count = len(headers)
    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, val in enumerate(row):
            col_widths[i] = max(col_widths[i], len(str(val)))
    sep = "  ".join("-" * w for w in col_widths)
    header_line = "  ".join(h.ljust(col_widths[i]) for i, h in enumerate(headers))
    lines = [header_line, sep]
    for row in rows:
        line = "  ".join(str(v).ljust(col_widths[i]) for i, v in enumerate(row))
        lines.append(line)
    return "\n".join(lines)


def parse_date(s: str) -> str:
    try:
        datetime.strptime(s, "%Y-%m-%d")
        return s
    except ValueError:
        print(f"Error: invalid date '{s}'. Use YYYY-MM-DD format.")
        sys.exit(1)


def positive_float(s: str) -> float:
    try:
        v = float(s)
        if v <= 0:
            raise ValueError
        return v
    except ValueError:
        print(f"Error: amount must be a positive number, got '{s}'")
        sys.exit(1)


def cmd_add(args):
    eid = add_expense(args.amount, args.category, args.description, args.date)
    print(f"Expense added (id={eid}): {args.category} - ₹{args.amount:.2f}")


def cmd_list(args):
    rows = get_expenses(
        category=args.category,
        from_date=args.from_date,
        to_date=args.to_date,
        search=args.search,
        limit=args.limit,
        offset=args.offset,
        sort_by=args.sort_by,
        sort_dir=args.sort_dir,
    )
    if not rows:
        print("No expenses found.")
        return
    headers = {"id": "ID", "date": "Date", "category": "Category", "amount": "Amount", "description": "Description"}
    table = [
        [r[h] for h in headers]
        for r in rows
    ]
    print(_format_table(table, list(headers.values())))
    total = sum(r["amount"] for r in rows)
    avg = total / len(rows) if rows else 0
    line = f"\nTotal ({len(rows)} expenses): ₹{total:.2f}"
    if args.category:
        line += f"  |  Avg: ₹{avg:.2f}"
    print(line)


def cmd_get(args):
    expense = get_expense_by_id(args.id)
    if not expense:
        print(f"Expense with id={args.id} not found.")
        return
    for k, v in expense.items():
        if k == "amount":
            print(f"{k}: ₹{v:.2f}")
        else:
            print(f"{k}: {v}")


def cmd_update(args):
    fields = {}
    if args.amount is not None:
        fields["amount"] = args.amount
    if args.category is not None:
        fields["category"] = args.category
    if args.description is not None:
        fields["description"] = args.description
    if args.date is not None:
        fields["date"] = args.date
    if not fields:
        print("No fields to update.")
        return
    if update_expense(args.id, **fields):
        print(f"Expense {args.id} updated.")
    else:
        print(f"Expense with id={args.id} not found.")


def cmd_delete(args):
    if delete_expense(args.id):
        print(f"Expense {args.id} deleted.")
    else:
        print(f"Expense with id={args.id} not found.")


def cmd_summary(args):
    s = summary(category=args.category, from_date=args.from_date, to_date=args.to_date)
    print(f"\n=== Overview ===")
    print(f"  Total expenses: ₹{s['total']['total']:.2f}" if s['total']['total'] else "  Total expenses: ₹0.00")
    print(f"  Number of transactions: {s['total']['count']}")

    if s["by_category"]:
        print(f"\n=== By Category ===")
        cat_table = [
            [r["category"], r["count"], f"₹{r['total']:.2f}", f"₹{r['avg']:.2f}", f"₹{r['max']:.2f}"]
            for r in s["by_category"]
        ]
        print(_format_table(cat_table, ["Category", "Count", "Total", "Avg", "Max"]))

    if s["by_month"]:
        print(f"\n=== By Month ===")
        month_table = [
            [r["month"], r["count"], f"₹{r['total']:.2f}"]
            for r in s["by_month"]
        ]
        print(_format_table(month_table, ["Month", "Count", "Total"]))

    if s.get("by_day") and len(s["by_day"]) > 1:
        print(f"\n=== Daily Expenses (chart) ===")
        days = s["by_day"]
        max_val = max(d["total"] for d in days)
        chart_w = 30
        for d in days:
            bar_len = int((d["total"] / max_val) * chart_w) if max_val else 0
            bar = "█" * bar_len
            print(f"  {d['date']} {bar} ₹{d['total']:.0f}")


def cmd_categories(args):
    cats = get_categories()
    print("Categories:")
    for i, c in enumerate(cats, 1):
        print(f"  {i}. {c}")
    print(f"\nTotal: {len(cats)} categories")


def cmd_add_category(args):
    if add_category(args.name):
        print(f"Category '{args.name}' added.")
    else:
        print(f"Category '{args.name}' already exists.")


def cmd_backup(args):
    try:
        path = create_backup(args.name)
        size = os.path.getsize(path)
        print(f"Backup created: {path} ({size / 1024:.1f} KB)")
    except FileNotFoundError as e:
        print(f"Error: {e}")


def cmd_list_backups(args):
    backups = list_backups()
    if not backups:
        print("No backups found.")
        return
    table = [[b["name"], f"{b['size'] / 1024:.1f} KB", b["date"]] for b in backups]
    print(_format_table(table, ["Filename", "Size", "Date"]))


def cmd_restore(args):
    try:
        path = restore_backup(args.filename)
        print(f"Database restored from: {path}")
    except FileNotFoundError as e:
        print(f"Error: {e}")


def cmd_note_add(args):
    nid = add_note(args.content, args.date)
    print(f"Note added (id={nid})")


def cmd_note_list(args):
    notes = get_notes()
    if not notes:
        print("No notes.")
        return
    table = [[n["id"], n["date"], n["content"]] for n in notes]
    print(_format_table(table, ["ID", "Date", "Note"]))


def cmd_note_delete(args):
    if delete_note(args.id):
        print(f"Note {args.id} deleted.")
    else:
        print(f"Note {args.id} not found.")


def cmd_income_add(args):
    iid = add_income(args.amount, args.source, args.description, args.date)
    print(f"Income added (id={iid}): {args.source} - ₹{args.amount:.2f}")


def cmd_income_list(args):
    rows = get_income(source=args.source, from_date=args.from_date, to_date=args.to_date)
    if not rows:
        print("No income entries.")
        return
    table = [[r["id"], r["date"], r["source"], f"₹{r['amount']:.2f}", r["description"]] for r in rows]
    print(_format_table(table, ["ID", "Date", "Source", "Amount", "Description"]))
    total = sum(r["amount"] for r in rows)
    print(f"\nTotal ({len(rows)} entries): ₹{total:.2f}")


def cmd_income_delete(args):
    if delete_income(args.id):
        print(f"Income {args.id} deleted.")
    else:
        print(f"Income {args.id} not found.")


def cmd_income_summary(args):
    s = income_summary(from_date=args.from_date, to_date=args.to_date)
    print(f"\n=== Income Overview ===")
    print(f"  Total income: ₹{s['total']['total']:.2f}")
    print(f"  Number of entries: {s['total']['count']}")
    if s["by_source"]:
        print(f"\n=== By Source ===")
        table = [[r["source"], r["count"], f"₹{r['total']:.2f}"] for r in s["by_source"]]
        print(_format_table(table, ["Source", "Count", "Total"]))


def cmd_export(args):
    rows = get_expenses(
        category=args.category,
        from_date=args.from_date,
        to_date=args.to_date,
        sort_by="date",
        sort_dir="asc",
    )
    if not rows:
        print("No expenses to export.")
        return
    filename = args.output or f"expenses_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    fmt = args.format

    if fmt == "csv":
        path = filename if filename.endswith(".csv") else filename + ".csv"
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["ID", "Date", "Category", "Amount", "Description"])
            for r in rows:
                w.writerow([r["id"], r["date"], r["category"], r["amount"], r["description"]])
        print(f"Exported {len(rows)} expenses to {path}")

    elif fmt == "xls":
        path = filename if filename.endswith(".xls") else filename + ".xls"
        html = "<html><body><table>"
        html += "<tr><th>ID</th><th>Date</th><th>Category</th><th>Amount</th><th>Description</th></tr>"
        for r in rows:
            html += f"<tr><td>{r['id']}</td><td>{r['date']}</td><td>{r['category']}</td><td>{r['amount']:.2f}</td><td>{r['description']}</td></tr>"
        html += "</table></body></html>"
        with open(path, "w") as f:
            f.write(html)
        print(f"Exported {len(rows)} expenses to {path}")

    elif fmt == "pdf":
        path = filename if filename.endswith(".html") else filename + ".html"
        html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
          body {{ font-family: sans-serif; padding: 20px; }}
          h1 {{ font-size: 20px; }}
          table {{ width: 100%; border-collapse: collapse; }}
          th, td {{ padding: 8px; text-align: left; border-bottom: 1px solid #ddd; }}
          th {{ background: #f5f7fa; }}
          .amount {{ text-align: right; }}
        </style></head><body>
        <h1>Home Expenses Report</h1>
        <p>Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>
        <table><tr><th>Date</th><th>Category</th><th>Description</th><th class="amount">Amount</th></tr>"""
        for r in rows:
            html += f"<tr><td>{r['date']}</td><td>{r['category']}</td><td>{r['description']}</td><td class=\"amount\">₹{r['amount']:.2f}</td></tr>"
        html += "</table></body></html>"
        with open(path, "w") as f:
            f.write(html)
        print(f"PDF-ready HTML saved to {path}")
        print("Open the file in your browser and use Ctrl+P → Save as PDF to get a real PDF.")

    else:
        print(f"Unsupported format: {fmt}")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="expenses",
        description="Track your home expenses.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="Add a new expense")
    p_add.add_argument("amount", type=positive_float, help="Expense amount")
    p_add.add_argument("category", type=str, help="Expense category")
    p_add.add_argument("-d", "--description", type=str, default="", help="Description")
    p_add.add_argument("--date", type=parse_date, default=None, help="Date (YYYY-MM-DD, default: today)")
    p_add.set_defaults(func=cmd_add)

    p_list = sub.add_parser("list", aliases=["ls"], help="List expenses")
    p_list.add_argument("--category", type=str, help="Filter by category")
    p_list.add_argument("--from", dest="from_date", type=parse_date, help="Start date (YYYY-MM-DD)")
    p_list.add_argument("--to", dest="to_date", type=parse_date, help="End date (YYYY-MM-DD)")
    p_list.add_argument("--search", type=str, help="Search description or category")
    p_list.add_argument("--limit", type=int, default=50, help="Max results (default: 50)")
    p_list.add_argument("--offset", type=int, default=0, help="Skip first N results")
    p_list.add_argument("--sort-by", choices=["date", "amount", "category"], default="date", help="Sort field")
    p_list.add_argument("--sort-dir", choices=["asc", "desc"], default="desc", help="Sort direction")
    p_list.set_defaults(func=cmd_list)

    p_get = sub.add_parser("get", help="Get expense by ID")
    p_get.add_argument("id", type=int, help="Expense ID")
    p_get.set_defaults(func=cmd_get)

    p_upd = sub.add_parser("update", help="Update an expense")
    p_upd.add_argument("id", type=int, help="Expense ID")
    p_upd.add_argument("--amount", type=positive_float, help="New amount")
    p_upd.add_argument("--category", type=str, help="New category")
    p_upd.add_argument("--description", type=str, help="New description")
    p_upd.add_argument("--date", type=parse_date, help="New date (YYYY-MM-DD)")
    p_upd.set_defaults(func=cmd_update)

    p_del = sub.add_parser("delete", aliases=["rm"], help="Delete an expense")
    p_del.add_argument("id", type=int, help="Expense ID")
    p_del.set_defaults(func=cmd_delete)

    p_sum = sub.add_parser("summary", aliases=["sum"], help="Show expense summary")
    p_sum.add_argument("--category", type=str, help="Filter by category")
    p_sum.add_argument("--from", dest="from_date", type=parse_date, help="Start date (YYYY-MM-DD)")
    p_sum.add_argument("--to", dest="to_date", type=parse_date, help="End date (YYYY-MM-DD)")
    p_sum.set_defaults(func=cmd_summary)

    p_cat = sub.add_parser("categories", aliases=["cats"], help="List categories")
    p_cat.set_defaults(func=cmd_categories)

    p_acat = sub.add_parser("add-category", help="Add a new category")
    p_acat.add_argument("name", type=str, help="Category name")
    p_acat.set_defaults(func=cmd_add_category)

    p_bk = sub.add_parser("backup", help="Backup the database")
    p_bk.add_argument("-n", "--name", type=str, default=None, help="Backup name (optional)")
    p_bk.set_defaults(func=cmd_backup)

    p_lb = sub.add_parser("list-backups", aliases=["backups"], help="List available backups")
    p_lb.set_defaults(func=cmd_list_backups)

    p_rs = sub.add_parser("restore", help="Restore database from a backup")
    p_rs.add_argument("filename", type=str, help="Backup filename (from list-backups)")
    p_rs.set_defaults(func=cmd_restore)

    # Notes
    p_na = sub.add_parser("note-add", help="Add a note")
    p_na.add_argument("content", type=str, help="Note text")
    p_na.add_argument("--date", type=parse_date, default=None, help="Date (YYYY-MM-DD)")
    p_na.set_defaults(func=cmd_note_add)

    p_nl = sub.add_parser("notes", help="List notes")
    p_nl.set_defaults(func=cmd_note_list)

    p_nd = sub.add_parser("note-delete", help="Delete a note")
    p_nd.add_argument("id", type=int, help="Note ID")
    p_nd.set_defaults(func=cmd_note_delete)

    # Income
    p_ia = sub.add_parser("income-add", help="Add income")
    p_ia.add_argument("amount", type=positive_float, help="Income amount")
    p_ia.add_argument("source", type=str, help="Income source")
    p_ia.add_argument("-d", "--description", type=str, default="", help="Description")
    p_ia.add_argument("--date", type=parse_date, default=None, help="Date (YYYY-MM-DD)")
    p_ia.set_defaults(func=cmd_income_add)

    p_il = sub.add_parser("income", help="List income entries")
    p_il.add_argument("--source", type=str, help="Filter by source")
    p_il.add_argument("--from", dest="from_date", type=parse_date, help="Start date")
    p_il.add_argument("--to", dest="to_date", type=parse_date, help="End date")
    p_il.set_defaults(func=cmd_income_list)

    p_id = sub.add_parser("income-delete", help="Delete an income entry")
    p_id.add_argument("id", type=int, help="Income ID")
    p_id.set_defaults(func=cmd_income_delete)

    p_is = sub.add_parser("income-summary", help="Income summary")
    p_is.add_argument("--from", dest="from_date", type=parse_date, help="Start date")
    p_is.add_argument("--to", dest="to_date", type=parse_date, help="End date")
    p_is.set_defaults(func=cmd_income_summary)

    p_exp = sub.add_parser("export", help="Export expenses to file")
    p_exp.add_argument("format", choices=["csv", "xls", "pdf"], help="Export format")
    p_exp.add_argument("-o", "--output", type=str, help="Output filename (without extension)")
    p_exp.add_argument("--category", type=str, help="Filter by category")
    p_exp.add_argument("--from", dest="from_date", type=parse_date, help="Start date (YYYY-MM-DD)")
    p_exp.add_argument("--to", dest="to_date", type=parse_date, help="End date (YYYY-MM-DD)")
    p_exp.set_defaults(func=cmd_export)

    return parser


def main():
    init_db()
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)
