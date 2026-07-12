#!/usr/bin/env python3
"""Web server for Home Expenses tracker. Zero external dependencies."""

import json
import os
import re
import sys
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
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


def json_response(handler, data, status=200):
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.end_headers()
    handler.wfile.write(json.dumps(data).encode())


def read_body(handler):
    length = int(handler.headers.get("Content-Length", 0))
    return json.loads(handler.rfile.read(length)) if length else {}


class ExpenseHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/")
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "" or path == "/" or path == "/index.html":
            self.serve_html()
        elif path == "/api/expenses":
            params = {k: v[0] for k, v in qs.items()}
            rows = get_expenses(
                category=params.get("category"),
                from_date=params.get("from"),
                to_date=params.get("to"),
                search=params.get("search"),
                limit=int(params.get("limit", 100)),
                offset=int(params.get("offset", 0)),
                sort_by=params.get("sort_by", "date"),
                sort_dir=params.get("sort_dir", "desc"),
            )
            json_response(self, rows)
        elif re.match(r"^/api/expenses/(\d+)$", path):
            eid = int(re.match(r"^/api/expenses/(\d+)$", path).group(1))
            expense = get_expense_by_id(eid)
            if expense:
                json_response(self, expense)
            else:
                json_response(self, {"error": "Not found"}, 404)
        elif path == "/api/categories":
            json_response(self, get_categories())
        elif path == "/api/notes":
            json_response(self, get_notes())
        elif path == "/api/income":
            params = {k: v[0] for k, v in qs.items()}
            json_response(self, get_income(
                source=params.get("source"),
                from_date=params.get("from"),
                to_date=params.get("to"),
            ))
        elif re.match(r"^/api/income/(\d+)$", path):
            iid = int(re.match(r"^/api/income/(\d+)$", path).group(1))
            item = get_income_by_id(iid)
            json_response(self, item if item else {"error": "Not found"}, 200 if item else 404)
        elif path == "/api/income-sources":
            json_response(self, income_sources())
        elif path == "/api/income-summary":
            params = {k: v[0] for k, v in qs.items()}
            json_response(self, income_summary(from_date=params.get("from"), to_date=params.get("to")))
        elif path == "/api/backups":
            json_response(self, list_backups())
        elif path == "/api/summary":
            params = {k: v[0] for k, v in qs.items()}
            s = summary(
                category=params.get("category"),
                from_date=params.get("from"),
                to_date=params.get("to"),
            )
            json_response(self, s)
        elif path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        elif path == "/manifest.json":
            self.send_response(200)
            self.send_header("Content-Type", "application/manifest+json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(MANIFEST.encode())
        elif path == "/sw.js":
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(SW_JS.encode())
        else:
            json_response(self, {"error": "Not found"}, 404)

    def do_POST(self):
        if self.path == "/api/expenses":
            data = read_body(self)
            eid = add_expense(
                float(data["amount"]),
                data["category"],
                data.get("description", ""),
                data.get("date"),
            )
            expense = get_expense_by_id(eid)
            json_response(self, expense, 201)
        elif self.path == "/api/categories":
            data = read_body(self)
            ok = add_category(data["name"])
            if ok:
                json_response(self, {"status": "created"}, 201)
            else:
                json_response(self, {"error": "Category already exists"}, 409)
        elif self.path == "/api/backup":
            data = read_body(self)
            try:
                path = create_backup(data.get("name"))
                size = os.path.getsize(path)
                json_response(self, {"path": path, "size": size})
            except FileNotFoundError as e:
                json_response(self, {"error": str(e)}, 400)
        elif self.path == "/api/restore":
            data = read_body(self)
            try:
                restore_backup(data["filename"])
                json_response(self, {"status": "restored"})
            except FileNotFoundError as e:
                json_response(self, {"error": str(e)}, 404)
        elif self.path == "/api/notes":
            data = read_body(self)
            nid = add_note(data["content"], data.get("date"))
            json_response(self, {"id": nid}, 201)
        elif self.path == "/api/income":
            data = read_body(self)
            iid = add_income(
                float(data["amount"]), data["source"],
                data.get("description", ""), data.get("date"),
            )
            item = get_income_by_id(iid)
            json_response(self, item, 201)
        else:
            json_response(self, {"error": "Not found"}, 404)

    def do_PUT(self):
        m = re.match(r"^/api/expenses/(\d+)$", self.path)
        if m:
            eid = int(m.group(1))
            data = read_body(self)
            ok = update_expense(eid, **data)
            if ok:
                expense = get_expense_by_id(eid)
                json_response(self, expense)
            else:
                json_response(self, {"error": "Not found"}, 404)
            return
        m = re.match(r"^/api/income/(\d+)$", self.path)
        if m:
            iid = int(m.group(1))
            data = read_body(self)
            ok = update_income(iid, **data)
            if ok:
                item = get_income_by_id(iid)
                json_response(self, item)
            else:
                json_response(self, {"error": "Not found"}, 404)
            return
        json_response(self, {"error": "Not found"}, 404)

    def do_DELETE(self):
        m = re.match(r"^/api/expenses/(\d+)$", self.path)
        if m:
            eid = int(m.group(1))
            ok = delete_expense(eid)
            if ok:
                json_response(self, {"status": "deleted"})
            else:
                json_response(self, {"error": "Not found"}, 404)
            return
        m = re.match(r"^/api/notes/(\d+)$", self.path)
        if m:
            nid = int(m.group(1))
            ok = delete_note(nid)
            if ok:
                json_response(self, {"status": "deleted"})
            else:
                json_response(self, {"error": "Not found"}, 404)
            return
        m = re.match(r"^/api/income/(\d+)$", self.path)
        if m:
            iid = int(m.group(1))
            ok = delete_income(iid)
            if ok:
                json_response(self, {"status": "deleted"})
            else:
                json_response(self, {"error": "Not found"}, 404)
            return
        json_response(self, {"error": "Not found"}, 404)

    def serve_html(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(HTML.encode())


HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
<meta name="theme-color" content="#4a90d9">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<link rel="manifest" href="/manifest.json">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Crect width='100' height='100' rx='20' fill='%234a90d9'/%3E%3Ctext x='50' y='68' font-size='50' text-anchor='middle' fill='white' font-family='sans-serif'%3E₹%3C/text%3E%3C/svg%3E">
<link rel="apple-touch-icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Crect width='100' height='100' rx='20' fill='%234a90d9'/%3E%3Ctext x='50' y='68' font-size='50' text-anchor='middle' fill='white' font-family='sans-serif'%3E₹%3C/text%3E%3C/svg%3E">
<title>Home Expenses</title>
<style>
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: #f5f7fa; color: #1a1a2e; line-height: 1.5;
  }
  .container { max-width: 1100px; margin: 0 auto; padding: 24px; }

  /* Header */
  header {
    display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 28px; flex-wrap: wrap; gap: 12px;
  }
  header h1 { font-size: 24px; font-weight: 700; color: #16213e; }
  header h1 span { color: #4a90d9; }
  .nav-tabs { display: flex; gap: 4px; }
  .nav-tabs button {
    padding: 8px 18px; border: none; background: #e2e8f0; cursor: pointer;
    border-radius: 8px 8px 0 0; font-size: 14px; font-weight: 500; transition: .15s;
  }
  .nav-tabs button.active { background: #fff; color: #4a90d9; box-shadow: 0 -2px 4px rgba(0,0,0,.05); }
  .nav-tabs button:hover { background: #d0d7e0; }

  /* Cards */
  .card {
    background: #fff; border-radius: 12px; padding: 24px;
    box-shadow: 0 1px 3px rgba(0,0,0,.08); margin-bottom: 20px;
  }
  .card.hidden { display: none; }
  .card h2 { font-size: 18px; margin-bottom: 16px; color: #16213e; }

  /* Form */
  .form-row { display: flex; gap: 12px; flex-wrap: wrap; align-items: end; }
  .form-group { display: flex; flex-direction: column; gap: 4px; }
  .form-group label { font-size: 12px; font-weight: 600; color: #64748b; text-transform: uppercase; letter-spacing: .5px; }
  .form-group input, .form-group select {
    padding: 8px 12px; border: 1px solid #d1d5db; border-radius: 8px;
    font-size: 14px; background: #fff; transition: .15s; min-width: 140px;
  }
  .form-group input:focus, .form-group select:focus {
    outline: none; border-color: #4a90d9; box-shadow: 0 0 0 3px rgba(74,144,217,.15);
  }
  .form-actions { display: flex; gap: 8px; align-items: end; }
  button {
    padding: 8px 18px; border: none; border-radius: 8px; font-size: 14px;
    font-weight: 500; cursor: pointer; transition: .15s; white-space: nowrap;
  }
  .btn-primary { background: #4a90d9; color: #fff; }
  .btn-primary:hover { background: #357abd; }
  .btn-danger { background: #ef4444; color: #fff; }
  .btn-danger:hover { background: #dc2626; }
  .btn-outline { background: transparent; border: 1px solid #d1d5db; color: #374151; }
  .btn-outline:hover { background: #f3f4f6; }
  .btn-sm { padding: 5px 12px; font-size: 12px; }
  .btn-success { background: #10b981; color: #fff; }
  .btn-success:hover { background: #059669; }

  /* Table */
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid #f1f5f9; }
  th { font-size: 11px; font-weight: 600; color: #64748b; text-transform: uppercase; letter-spacing: .5px; }
  tr:hover { background: #f8fafc; }
  .amount { font-weight: 600; color: #059669; text-align: right; font-variant-numeric: tabular-nums; }
  .actions { display: flex; gap: 4px; }
  td.actions { white-space: nowrap; }
  .empty { text-align: center; color: #94a3b8; padding: 40px 0; }
  .chip {
    display: inline-block; padding: 2px 10px; border-radius: 12px;
    font-size: 12px; font-weight: 500; background: #e5e7eb; color: #374151;
  }
  .chip.blue { background: #dbeafe; color: #1d4ed8; }
  .chip.green { background: #d1fae5; color: #065f46; }
  .chip.purple { background: #ede9fe; color: #5b21b6; }
  .chip.orange { background: #fed7aa; color: #9a3412; }
  .chip.red { background: #fecaca; color: #991b1b; }

  /* Summary cards */
  .summary-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 20px; }
  .stat-card {
    background: #fff; border-radius: 10px; padding: 16px;
    box-shadow: 0 1px 3px rgba(0,0,0,.06); text-align: center;
  }
  .stat-card .label { font-size: 12px; color: #64748b; text-transform: uppercase; letter-spacing: .5px; }
  .stat-card .value { font-size: 22px; font-weight: 700; margin-top: 4px; }
  .stat-card .value.green { color: #059669; }

  /* Modal */
  .modal-overlay {
    display: none; position: fixed; inset: 0; background: rgba(0,0,0,.4);
    align-items: center; justify-content: center; z-index: 100;
  }
  .modal-overlay.open { display: flex; }
  .modal {
    background: #fff; border-radius: 12px; padding: 24px; width: 90%; max-width: 440px;
    box-shadow: 0 20px 60px rgba(0,0,0,.15);
  }
  .modal h2 { margin-bottom: 16px; }
  .modal .form-group { margin-bottom: 12px; }
  .modal .form-group input, .modal .form-group select { width: 100%; }

  /* Filter bar */
  .filter-bar { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 16px; align-items: end; }
  .filter-bar .form-group input, .filter-bar .form-group select { min-width: 120px; }
  .total-bar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
  .total-text { font-size: 16px; font-weight: 600; }
  .total-text span { color: #059669; }

  /* Toast */
  .toast {
    position: fixed; bottom: 24px; right: 24px; padding: 12px 20px; border-radius: 8px;
    color: #fff; font-size: 14px; font-weight: 500; z-index: 200;
    transform: translateY(100px); opacity: 0; transition: .3s;
  }
  .toast.show { transform: translateY(0); opacity: 1; }
  .toast.success { background: #10b981; }
  .toast.error { background: #ef4444; }

  .desktop-only { display: table-header-group; }

  /* Responsive table: cards on mobile */
  @media (max-width: 640px) {
    .container { padding: 12px; }
    header { flex-direction: column; align-items: stretch; gap: 8px; }
    header h1 { font-size: 20px; }
    .nav-tabs button {
      flex: 1; text-align: center; padding: 12px 8px; font-size: 13px; min-height: 44px;
      border-radius: 8px 8px 0 0;
    }
    .card { padding: 16px; border-radius: 10px; }
    .form-row { flex-direction: column; }
    .filter-bar { flex-direction: column; }
    .form-group input, .form-group select { min-width: auto; width: 100%; }
    .form-group input, .form-group select { padding: 10px 12px; font-size: 16px; }
    .form-actions button { flex: 1; padding: 10px 14px; min-height: 44px; }

    /* Table → cards */
    .desktop-only { display: none !important; }
    .table-wrap table, .table-wrap thead, .table-wrap tbody,
    .table-wrap tr, .table-wrap th, .table-wrap td {
      display: block; box-sizing: border-box;
    }
    .table-wrap tr {
      background: #fff; border: 1px solid #e5e7eb; border-radius: 10px;
      padding: 12px; margin-bottom: 10px; box-shadow: 0 1px 2px rgba(0,0,0,.04);
    }
    .table-wrap td {
      display: flex; align-items: center; padding: 4px 0; border: none;
      font-size: 14px; gap: 8px;
    }
    .table-wrap td:not(:last-child) { border-bottom: 1px solid #f1f5f9; padding-bottom: 6px; margin-bottom: 4px; }
    .table-wrap td:before {
      content: attr(data-label); font-size: 11px; font-weight: 600;
      color: #64748b; text-transform: uppercase; letter-spacing: .5px;
      min-width: 80px; flex-shrink: 0;
    }
    .table-wrap td.amount { justify-content: space-between; }
    .table-wrap td.actions {
      justify-content: flex-end; gap: 8px; padding-top: 6px; border: none;
    }
    .table-wrap td.actions:before { display: none; }
    .table-wrap td.actions button {
      flex: 1; max-width: 120px; padding: 10px 12px; font-size: 13px; min-height: 44px;
    }
    .table-wrap .empty { padding: 20px 0; }

    /* Summary stat cards */
    .summary-grid { grid-template-columns: repeat(2, 1fr); gap: 10px; }
    .stat-card { padding: 12px; }
    .stat-card .value { font-size: 18px; }
    .summary-grid > .stat-card:last-child:nth-child(odd) { grid-column: 1 / -1; }

    /* Summary tables */
    #tab-summary .table-wrap tr {
      padding: 10px 12px; margin-bottom: 8px;
    }

    /* Add tab */
    #tab-add .form-actions button {
      width: 100%; padding: 12px; font-size: 16px; margin-top: 4px;
    }

    /* Modal full screen */
    .modal-overlay { align-items: flex-end; }
    .modal {
      width: 100%; max-width: 100%; border-radius: 16px 16px 0 0;
      padding: 20px; max-height: 85vh; overflow-y: auto;
    }
    .modal .form-group input, .modal .form-group select { font-size: 16px; padding: 10px 12px; }
    .modal .form-actions button { flex: 1; padding: 12px; }

    /* Filter bar layout */
    .filter-bar { gap: 8px; flex-direction: row; flex-wrap: wrap; }
    .filter-bar .form-group { flex: 1; min-width: calc(50% - 12px); }
    .filter-bar .form-actions { width: 100%; }
    .filter-bar .form-actions button { flex: 1; }

    /* Total bar */
    .total-bar { flex-direction: column; align-items: stretch; text-align: center; }

  /* Print styles for PDF */
  @media print {
    body { background: #fff; }
    header .nav-tabs, .filter-bar, .actions, .export-bar,
    .form-actions, button, .toast, .modal-overlay {
      display: none !important;
    }
    .card { box-shadow: none; border: 1px solid #ddd; break-inside: avoid; }
    .container { padding: 0; max-width: 100%; }
    .total-bar { break-inside: avoid; }
    .table-wrap td:before { display: none !important; }
    .table-wrap table { font-size: 11px; }
    #tab-summary, #tab-expenses { display: block !important; }
    .hidden { display: block !important; }
  }

  /* Toast */
    .toast { left: 16px; right: 16px; bottom: 16px; text-align: center; border-radius: 10px; }
  }
</style>
</head>
<body>

<div class="container">
  <header>
    <h1>🏠 <span>Home</span> Expenses</h1>
    <div class="nav-tabs">
      <button class="active" data-tab="expenses">Expenses</button>
      <button data-tab="summary">Summary</button>
      <button data-tab="budget">Budget</button>
      <button data-tab="notes">Notes</button>
      <button data-tab="add">+ Add</button>
      <button data-tab="settings" style="font-size:13px">⚙️</button>
    </div>
  </header>

  <!-- Expenses Tab -->
  <div id="tab-expenses" class="card">
    <div class="filter-bar">
      <div class="form-group" style="flex:2;min-width:160px">
        <label>Search</label>
        <input type="text" id="filter-search" placeholder="Search description or category..." onkeydown="if(event.key==='Enter')loadExpenses()">
      </div>
      <div class="form-group">
        <label>Category</label>
        <select id="filter-category"><option value="">All</option></select>
      </div>
      <div class="form-group">
        <label>From</label>
        <input type="date" id="filter-from">
      </div>
      <div class="form-group">
        <label>To</label>
        <input type="date" id="filter-to">
      </div>
      <div class="form-actions">
        <button class="btn-primary" onclick="loadExpenses()">Apply</button>
        <button class="btn-outline btn-sm" onclick="resetFilters()">Reset</button>
      </div>
    </div>
    <div class="total-bar">
      <div class="total-text">Showing <span id="expense-count">0</span> expenses</div>
      <div class="total-text" style="display:flex;gap:16px;flex-wrap:wrap;">
        <span>Total: ₹<span id="expense-total">0.00</span></span>
        <span id="avg-display" style="display:none;color:#64748b;font-weight:400;font-size:14px;">Avg: ₹<span id="expense-avg">0.00</span></span>
      </div>
    </div>
    <div style="display:flex;gap:8px;margin-bottom:12px;flex-wrap:wrap;">
      <button class="btn-outline btn-sm" onclick="exportCSV()" style="font-size:12px">📄 CSV</button>
      <button class="btn-outline btn-sm" onclick="exportXLS()" style="font-size:12px">📊 XLS</button>
      <button class="btn-outline btn-sm" onclick="window.print()" style="font-size:12px">🖨️ Print/PDF</button>
    </div>
    <div class="table-wrap" style="margin-top:12px">
      <table>
        <thead class="desktop-only"><tr>
          <th onclick="toggleSort('date')" style="cursor:pointer;user-select:none">Date <span id="sort-date-icon">▼</span></th>
          <th onclick="toggleSort('category')" style="cursor:pointer;user-select:none">Category <span id="sort-category-icon"></span></th>
          <th>Description</th>
          <th onclick="toggleSort('amount')" style="cursor:pointer;user-select:none;text-align:right">Amount <span id="sort-amount-icon"></span></th>
          <th></th>
        </tr></thead>
        <tbody id="expense-list"></tbody>
      </table>
    </div>
  </div>

  <!-- Summary Tab -->
  <div id="tab-summary" class="card hidden">
    <div class="filter-bar">
      <div class="form-group">
        <label>Category</label>
        <select id="sum-category"><option value="">All</option></select>
      </div>
      <div class="form-group">
        <label>From</label>
        <input type="date" id="sum-from">
      </div>
      <div class="form-group">
        <label>To</label>
        <input type="date" id="sum-to">
      </div>
      <div class="form-actions">
        <button class="btn-primary" onclick="loadSummary()">Apply</button>
      </div>
    </div>
    <div class="summary-grid" id="stat-cards"></div>
    <h2>By Category</h2>
    <div class="table-wrap" style="margin-bottom:20px">
      <table><thead class="desktop-only"><tr><th>Category</th><th>Count</th><th style="text-align:right">Total</th><th style="text-align:right">Avg</th><th style="text-align:right">Max</th></tr></thead>
        <tbody id="summary-category"></tbody>
      </table>
    </div>
    <h2>By Month</h2>
    <div class="table-wrap">
      <table><thead class="desktop-only"><tr><th>Month</th><th>Count</th><th style="text-align:right">Total</th></tr></thead>
        <tbody id="summary-month"></tbody>
      </table>
    </div>
    <h2>Daily Expenses</h2>
    <div style="background:#fafbfc;border-radius:8px;padding:12px;overflow-x:auto">
      <canvas id="daily-chart" style="width:100%;min-width:300px"></canvas>
    </div>
    <div class="table-wrap" style="margin-top:12px">
      <table><thead class="desktop-only"><tr><th>Date</th><th style="text-align:right">Count</th><th style="text-align:right">Total</th></tr></thead>
        <tbody id="daily-totals"></tbody>
      </table>
    </div>
  </div>

  <!-- Notes Tab -->
  <div id="tab-notes" class="card hidden">
    <h2>Notes</h2>
    <div class="form-row" style="margin-bottom:16px">
      <div class="form-group" style="flex:1">
        <textarea id="note-content" rows="2" placeholder="Write a note..." style="padding:8px 12px;border:1px solid #d1d5db;border-radius:8px;font-size:14px;width:100%;resize:vertical;font-family:inherit"></textarea>
      </div>
      <div class="form-group">
        <label>Date</label>
        <input type="date" id="note-date">
      </div>
      <div class="form-actions">
        <button class="btn-success" onclick="addNote()">Add Note</button>
      </div>
    </div>
    <div class="table-wrap">
      <table><thead class="desktop-only"><tr><th>Date</th><th>Note</th><th></th></tr></thead>
        <tbody id="notes-list"></tbody>
      </table>
    </div>
  </div>

  <!-- Budget Tab -->
  <div id="tab-budget" class="card hidden">
    <h2>Add Income</h2>
    <div class="form-row" style="margin-bottom:20px">
      <div class="form-group">
        <label>Amount (₹)</label>
        <input type="text" id="inc-amount" inputmode="decimal" placeholder="0.00" oninput="this.value=this.value.replace(/[^0-9.]/g,'')">
      </div>
      <div class="form-group">
        <label>Source</label>
        <input type="text" id="inc-source" list="source-list" placeholder="e.g. Salary, Freelance">
        <datalist id="source-list"></datalist>
      </div>
      <div class="form-group">
        <label>Date</label>
        <input type="date" id="inc-date">
      </div>
      <div class="form-group">
        <label>Description</label>
        <input type="text" id="inc-desc" placeholder="Optional">
      </div>
      <div class="form-actions">
        <button class="btn-success" onclick="addIncome()">Add</button>
      </div>
    </div>
    <div class="summary-grid" id="budget-stats" style="margin-bottom:16px"></div>
    <h2>Income History</h2>
    <div class="table-wrap">
      <table><thead class="desktop-only"><tr><th>Date</th><th>Source</th><th>Description</th><th style="text-align:right">Amount</th><th></th></tr></thead>
        <tbody id="income-list"></tbody>
      </table>
    </div>
  </div>

  <!-- Settings Tab -->
  <div id="tab-settings" class="card hidden">
    <h2>Backup & Restore</h2>
    <p style="color:#64748b;margin-bottom:16px;font-size:14px">Database: ~/.home_expenses/expenses.db</p>
    <div class="form-row" style="margin-bottom:16px">
      <button class="btn-primary" onclick="createBackup()">💾 Create Backup</button>
      <button class="btn-outline" onclick="location.reload()" style="display:none" id="refresh-after-restore">↻ Reload Page</button>
    </div>
    <h2 style="margin-top:16px">Available Backups</h2>
    <div class="table-wrap">
      <table><thead class="desktop-only"><tr><th>Filename</th><th>Size</th><th>Date</th><th></th></tr></thead>
        <tbody id="backup-list"></tbody>
      </table>
    </div>
  </div>

  <!-- Add Expense Tab (inline) -->
  <div id="tab-add" class="card hidden">
    <h2>Add Expense</h2>
    <div class="form-row">
      <div class="form-group">
        <label>Amount (₹)</label>
        <input type="text" id="add-amount" inputmode="decimal" placeholder="0.00" oninput="this.value=this.value.replace(/[^0-9.]/g,'')">
      </div>
      <div class="form-group">
        <label>Category</label>
        <select id="add-category"></select>
      </div>
      <div class="form-group">
        <label>Date</label>
        <input type="date" id="add-date">
      </div>
      <div class="form-group">
        <label>Description</label>
        <input type="text" id="add-desc" placeholder="Optional">
      </div>
      <div class="form-actions">
        <button class="btn-success" onclick="addExpense()">Save</button>
      </div>
    </div>
  </div>
</div>

<!-- Edit Modal -->
<div class="modal-overlay" id="edit-modal">
  <div class="modal">
    <h2>Edit Expense</h2>
    <div class="form-group">
      <label>Amount (₹)</label>
      <input type="text" id="edit-amount" inputmode="decimal" placeholder="0.00" oninput="this.value=this.value.replace(/[^0-9.]/g,'')">
    </div>
    <div class="form-group">
      <label>Category</label>
      <select id="edit-category"></select>
    </div>
    <div class="form-group">
      <label>Date</label>
      <input type="date" id="edit-date">
    </div>
    <div class="form-group">
      <label>Description</label>
      <input type="text" id="edit-desc">
    </div>
    <div style="display:flex;gap:8px;justify-content:end;margin-top:16px">
      <button class="btn-outline" onclick="closeEdit()">Cancel</button>
      <button class="btn-primary" onclick="saveEdit()">Save</button>
    </div>
  </div>
</div>

<!-- Toast -->
<div class="toast" id="toast"></div>

<script>
let editingId = null;
const CATEGORY_COLORS = {};
let sortField = 'date';
let sortDir = 'desc';

function toast(msg, type='success') {
  const t = document.getElementById('toast');
  t.textContent = msg; t.className = 'toast ' + type;
  setTimeout(() => t.classList.add('show'), 10);
  setTimeout(() => t.classList.remove('show'), 2500);
}

function api(path, opts={}) {
  return fetch(path, {
    headers: {'Content-Type': 'application/json'},
    ...opts,
  }).then(r => {
    if (!r.ok) return r.json().then(e => { throw e; });
    return r.json();
  });
}

function toggleSort(field) {
  if (sortField === field) {
    sortDir = sortDir === 'desc' ? 'asc' : 'desc';
  } else {
    sortField = field;
    sortDir = 'desc';
  }
  document.querySelectorAll('#tab-expenses thead th span').forEach(s => s.textContent = '');
  const icon = document.getElementById('sort-' + field + '-icon');
  icon.textContent = sortDir === 'desc' ? '▼' : '▲';
  loadExpenses();
}

function chip(text) {
  const colors = ['blue','green','purple','orange','red'];
  const color = CATEGORY_COLORS[text] || (CATEGORY_COLORS[text] = colors[Object.keys(CATEGORY_COLORS).length % colors.length]);
  return `<span class="chip ${color}">${text}</span>`;
}

// Navigation tabs
document.querySelectorAll('[data-tab]').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('[data-tab]').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    ['expenses','summary','add','notes','budget','settings'].forEach(t => {
      document.getElementById('tab-'+t).classList.toggle('hidden', t !== btn.dataset.tab);
    });
    if (btn.dataset.tab === 'expenses') loadExpenses();
    if (btn.dataset.tab === 'summary') setTimeout(loadSummary, 50);
    if (btn.dataset.tab === 'notes') loadNotes();
    if (btn.dataset.tab === 'budget') loadBudget();
    if (btn.dataset.tab === 'settings') loadBackups();
  });
});

// Load categories into all selects
function loadCategories() {
  api('/api/categories').then(cats => {
    const selects = ['filter-category','add-category','edit-category','sum-category'];
    selects.forEach(id => {
      const sel = document.getElementById(id);
      if (id === 'filter-category' || id === 'sum-category') {
        sel.innerHTML = '<option value="">All</option>';
      } else {
        sel.innerHTML = '';
      }
      cats.forEach(c => { sel.innerHTML += `<option value="${c}">${c}</option>`; });
    });
  });
}

// Load expenses
function loadExpenses() {
  const params = new URLSearchParams();
  const cat = document.getElementById('filter-category').value;
  const from = document.getElementById('filter-from').value;
  const to = document.getElementById('filter-to').value;
  const search = document.getElementById('filter-search').value;
  if (cat) params.set('category', cat);
  if (from) params.set('from', from);
  if (to) params.set('to', to);
  if (search) params.set('search', search);
  params.set('sort_by', sortField);
  params.set('sort_dir', sortDir);
  params.set('limit', '100');

  api('/api/expenses?' + params.toString()).then(rows => {
    const tbody = document.getElementById('expense-list');
    let total = 0;
    if (rows.length === 0) {
      tbody.innerHTML = '<tr><td colspan="5" class="empty">No expenses yet</td></tr>';
    } else {
      tbody.innerHTML = rows.map(r => {
        total += r.amount;
        return `<tr>
          <td data-label="Date">${r.date}</td>
          <td data-label="Category">${chip(r.category)}</td>
          <td data-label="Description">${r.description || '-'}</td>
          <td data-label="Amount" class="amount">₹${r.amount.toFixed(2)}</td>
          <td data-label="" class="actions">
            <button class="btn-outline btn-sm" onclick="openEdit(${r.id})">Edit</button>
            <button class="btn-danger btn-sm" onclick="deleteExpense(${r.id})">Del</button>
          </td>
        </tr>`;
      }).join('');
    }
    document.getElementById('expense-count').textContent = rows.length;
    document.getElementById('expense-total').textContent = total.toFixed(2);
    const avgEl = document.getElementById('avg-display');
    const catFilter = document.getElementById('filter-category').value;
    if (rows.length > 0 && catFilter) {
      avgEl.style.display = 'inline';
      document.getElementById('expense-avg').textContent = (total / rows.length).toFixed(2);
    } else {
      avgEl.style.display = 'none';
    }
  });
}

// Add expense
function addExpense() {
  const amount = document.getElementById('add-amount').value;
  const category = document.getElementById('add-category').value;
  const date = document.getElementById('add-date').value;
  const desc = document.getElementById('add-desc').value;
  if (!amount || !category) { toast('Amount and category required', 'error'); return; }
  const amt = parseFloat(amount);
  if (isNaN(amt) || amt <= 0) { toast('Amount must be a positive number', 'error'); return; }
  api('/api/expenses', {
    method: 'POST',
    body: JSON.stringify({ amount: amt, category, date: date || undefined, description: desc }),
  }).then(() => {
    toast('Expense added');
    document.getElementById('add-amount').value = '';
    document.getElementById('add-desc').value = '';
    document.getElementById('add-date').value = '';
    loadExpenses();
  }).catch(e => toast(e.error || 'Error', 'error'));
}

// Edit modal
function openEdit(id) {
  api('/api/expenses/' + id).then(r => {
    editingId = r.id;
    document.getElementById('edit-amount').value = r.amount;
    document.getElementById('edit-category').value = r.category;
    document.getElementById('edit-date').value = r.date;
    document.getElementById('edit-desc').value = r.description || '';
    document.getElementById('edit-modal').classList.add('open');
  });
}
function closeEdit() {
  editingId = null;
  document.getElementById('edit-modal').classList.remove('open');
}
function saveEdit() {
  if (!editingId) return;
  const data = {};
  const amountRaw = document.getElementById('edit-amount').value;
  const amount = parseFloat(amountRaw);
  const category = document.getElementById('edit-category').value;
  const date = document.getElementById('edit-date').value;
  const desc = document.getElementById('edit-desc').value;
  if (amountRaw && (isNaN(amount) || amount <= 0)) { toast('Amount must be a positive number', 'error'); return; }
  if (amount) data.amount = amount;
  if (category) data.category = category;
  if (date) data.date = date;
  data.description = desc;
  api('/api/expenses/' + editingId, { method: 'PUT', body: JSON.stringify(data) }).then(() => {
    toast('Expense updated');
    closeEdit();
    loadExpenses();
  }).catch(e => toast(e.error || 'Error', 'error'));
}

// Delete expense
function deleteExpense(id) {
  if (!confirm('Delete this expense?')) return;
  api('/api/expenses/' + id, { method: 'DELETE' }).then(() => {
    toast('Expense deleted');
    loadExpenses();
  }).catch(e => toast(e.error || 'Error', 'error'));
}

// Summary
function loadSummary() {
  const params = new URLSearchParams();
  const cat = document.getElementById('sum-category').value;
  const from = document.getElementById('sum-from').value;
  const to = document.getElementById('sum-to').value;
  if (cat) params.set('category', cat);
  if (from) params.set('from', from);
  if (to) params.set('to', to);

  api('/api/summary?' + params.toString()).then(s => {
    const total = s.total.total || 0;
    const count = s.total.count || 0;
    const incomeTotal = s.income_total || 0;
    const balance = incomeTotal - total;
    document.getElementById('stat-cards').innerHTML = `
      <div class="stat-card"><div class="label">Total Expenses</div><div class="value green">₹${total.toFixed(2)}</div></div>
      <div class="stat-card"><div class="label">Total Income</div><div class="value" style="color:#4a90d9">₹${incomeTotal.toFixed(2)}</div></div>
      <div class="stat-card"><div class="label">Balance</div><div class="value" style="color:${balance >= 0 ? '#059669' : '#ef4444'}">₹${balance.toFixed(2)}</div></div>
      <div class="stat-card"><div class="label">Transactions</div><div class="value">${count}</div></div>
      <div class="stat-card"><div class="label">Categories</div><div class="value">${s.by_category.length}</div></div>
      <div class="stat-card"><div class="label">Monthly Avg</div><div class="value green">₹${(s.by_month.length ? total / s.by_month.length : 0).toFixed(2)}</div></div>
    `;
    const catTbody = document.getElementById('summary-category');
    if (s.by_category.length === 0) {
      catTbody.innerHTML = '<tr><td colspan="5" class="empty">No data</td></tr>';
    } else {
      catTbody.innerHTML = s.by_category.map(r => `<tr>
        <td data-label="Category">${chip(r.category)}</td><td data-label="Count">${r.count}</td>
        <td data-label="Total" class="amount">₹${r.total.toFixed(2)}</td>
        <td data-label="Avg" class="amount">₹${r.avg.toFixed(2)}</td>
        <td data-label="Max" class="amount">₹${r.max.toFixed(2)}</td>
      </tr>`).join('');
    }
    const monTbody = document.getElementById('summary-month');
    if (s.by_month.length === 0) {
      monTbody.innerHTML = '<tr><td colspan="3" class="empty">No data</td></tr>';
    } else {
      monTbody.innerHTML = s.by_month.map(r => `<tr>
        <td data-label="Month">${r.month}</td><td data-label="Count">${r.count}</td>
        <td data-label="Total" class="amount">₹${r.total.toFixed(2)}</td>
      </tr>`).join('');
    }
    const dayTbody = document.getElementById('daily-totals');
    const days = s.by_day || [];
    if (!days.length) {
      dayTbody.innerHTML = '<tr><td colspan="3" class="empty">No data</td></tr>';
    } else {
      dayTbody.innerHTML = days.map(d => `<tr onclick="goToDate('${d.date}')" style="cursor:pointer">
        <td data-label="Date">${d.date}</td>
        <td data-label="Count" style="text-align:right">${d.count}</td>
        <td data-label="Total" class="amount">₹${d.total.toFixed(2)}</td>
      </tr>`).join('');
    }
    drawDailyChart(days);
  });
}

function drawDailyChart(days) {
  const canvas = document.getElementById('daily-chart');
  const rect = canvas.parentElement.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  const w = Math.max(rect.width - 24, 300);
  const h = days.length > 7 ? 260 : 220;
  canvas.style.width = w + 'px';
  canvas.style.height = h + 'px';
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  const ctx = canvas.getContext('2d');
  ctx.scale(dpr, dpr);

  ctx.clearRect(0, 0, w, h);
  if (!days.length) {
    ctx.fillStyle = '#94a3b8';
    ctx.font = '14px sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('No daily data', w / 2, h / 2);
    canvas.style.height = h + 'px';
    canvas.height = h * dpr;
    return;
  }

  const max = Math.max(...days.map(d => d.total));
  if (max === 0) return;
  const pad = { top: 28, bottom: 30, left: 50, right: 16 };
  const chartW = w - pad.left - pad.right;
  const chartH = h - pad.top - pad.bottom;
  const barW = Math.min(Math.max(chartW / days.length * 0.6, 4), 40);

  // grid lines
  ctx.strokeStyle = '#e5e7eb';
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = pad.top + (chartH / 4) * i;
    ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(w - pad.right, y); ctx.stroke();
    ctx.fillStyle = '#94a3b8';
    ctx.font = '10px sans-serif';
    ctx.textAlign = 'right';
    ctx.fillText('₹' + Math.round(max - (max / 4) * i), pad.left - 6, y + 4);
  }

  // store bar positions for click detection
  const bars = [];

  // bars
  days.forEach((d, i) => {
    const x = pad.left + (chartW / days.length) * i + (chartW / days.length - barW) / 2;
    const barH = (d.total / max) * chartH;
    const y = pad.top + chartH - barH;

    const grad = ctx.createLinearGradient(x, y, x, pad.top + chartH);
    grad.addColorStop(0, '#4a90d9');
    grad.addColorStop(1, '#93c5fd');
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.roundRect(x, y, barW, barH, [3, 3, 0, 0]);
    ctx.fill();

    // date label
    ctx.fillStyle = '#64748b';
    ctx.font = '9px sans-serif';
    ctx.textAlign = 'center';
    const parts = d.date.split('-');
    const label = parts[2] + '/' + parts[1];
    ctx.save();
    ctx.translate(x + barW / 2, pad.top + chartH + 14);
    ctx.rotate(-0.5);
    ctx.fillText(label, 0, 0);
    ctx.restore();

    // value above bar
    ctx.fillStyle = '#1e40af';
    ctx.font = 'bold 10px sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('₹' + d.total.toFixed(0), x + barW / 2, y - 4);

    bars.push({ date: d.date, x, y, w: barW, h: barH });
  });

  // click handler on canvas
  canvas.onclick = function(e) {
    const rect = canvas.getBoundingClientRect();
    const mx = (e.clientX - rect.left) * (w / rect.width);
    const my = (e.clientY - rect.top) * (h / rect.height);
    for (const b of bars) {
      if (mx >= b.x && mx <= b.x + b.w && my >= b.y && my <= b.y + b.h) {
        goToDate(b.date);
        return;
      }
    }
  };
  canvas.style.cursor = bars.length ? 'pointer' : 'default';
}

function getFilteredRows() {
  const params = new URLSearchParams();
  const cat = document.getElementById('filter-category').value;
  const from = document.getElementById('filter-from').value;
  const to = document.getElementById('filter-to').value;
  const search = document.getElementById('filter-search').value;
  if (cat) params.set('category', cat);
  if (from) params.set('from', from);
  if (to) params.set('to', to);
  if (search) params.set('search', search);
  params.set('limit', '9999');
  params.set('sort_by', sortField);
  params.set('sort_dir', sortDir);
  return api('/api/expenses?' + params.toString());
}

function downloadFile(content, filename, mime) {
  const blob = new Blob([content], { type: mime });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}

function exportCSV() {
  getFilteredRows().then(rows => {
    if (!rows.length) { toast('No data to export', 'error'); return; }
    let csv = 'ID,Date,Category,Amount,Description\n';
    rows.forEach(r => {
      const desc = (r.description || '').replace(/"/g, '""');
      csv += `${r.id},${r.date},"${r.category}",${r.amount.toFixed(2)},"${desc}"\n`;
    });
    downloadFile(csv, 'expenses.csv', 'text/csv');
    toast(`Exported ${rows.length} expenses`);
  });
}

function exportXLS() {
  getFilteredRows().then(rows => {
    if (!rows.length) { toast('No data to export', 'error'); return; }
    let html = '<html><head><meta charset="utf-8"><style>td,th{border:1px solid #ccc;padding:6px}th{background:#f0f0f0}</style></head><body><table>';
    html += '<tr><th>ID</th><th>Date</th><th>Category</th><th>Amount</th><th>Description</th></tr>';
    rows.forEach(r => {
      html += `<tr><td>${r.id}</td><td>${r.date}</td><td>${r.category}</td><td>${r.amount.toFixed(2)}</td><td>${r.description || ''}</td></tr>`;
    });
    html += '</table></body></html>';
    downloadFile(html, 'expenses.xls', 'application/vnd.ms-excel');
    toast(`Exported ${rows.length} expenses`);
  });
}

function loadBackups() {
  api('/api/backups').then(backups => {
    const tbody = document.getElementById('backup-list');
    if (!backups.length) {
      tbody.innerHTML = '<tr><td colspan="4" class="empty">No backups yet</td></tr>';
      return;
    }
    tbody.innerHTML = backups.map(b => `<tr>
      <td data-label="Filename">${b.name}</td>
      <td data-label="Size">${(b.size / 1024).toFixed(1)} KB</td>
      <td data-label="Date">${b.date}</td>
      <td data-label="" class="actions" style="justify-content:flex-end">
        <button class="btn-primary btn-sm" onclick="restoreBackup('${b.name}')">Restore</button>
      </td>
    </tr>`).join('');
  });
}

function createBackup() {
  const btn = document.querySelector('#tab-settings .btn-primary');
  btn.textContent = '⏳ Backing up...'; btn.disabled = true;
  api('/api/backup', { method: 'POST', body: '{}' }).then(r => {
    toast(`Backup created: ${(r.size / 1024).toFixed(1)} KB`);
    loadBackups();
  }).catch(e => toast(e.error || 'Error', 'error'))
  .finally(() => { btn.textContent = '💾 Create Backup'; btn.disabled = false; });
}

function restoreBackup(filename) {
  if (!confirm(`Restore database from "${filename}"?\nCurrent data will be overwritten.`)) return;
  api('/api/restore', { method: 'POST', body: JSON.stringify({ filename }) }).then(() => {
    toast('Database restored!');
    document.getElementById('refresh-after-restore').style.display = 'inline-block';
  }).catch(e => toast(e.error || 'Error', 'error'));
}

// ── Notes ──
function loadNotes() {
  api('/api/notes').then(notes => {
    const tbody = document.getElementById('notes-list');
    if (!notes.length) {
      tbody.innerHTML = '<tr><td colspan="3" class="empty">No notes</td></tr>';
      return;
    }
    tbody.innerHTML = notes.map(n => `<tr>
      <td data-label="Date">${n.date}</td>
      <td data-label="Note" style="white-space:pre-wrap">${n.content}</td>
      <td data-label="" class="actions" style="justify-content:flex-end">
        <button class="btn-danger btn-sm" onclick="deleteNote(${n.id})">Del</button>
      </td>
    </tr>`).join('');
  });
}
function addNote() {
  const content = document.getElementById('note-content').value.trim();
  const date = document.getElementById('note-date').value;
  if (!content) { toast('Note content required', 'error'); return; }
  api('/api/notes', { method: 'POST', body: JSON.stringify({ content, date: date || undefined }) }).then(() => {
    toast('Note added');
    document.getElementById('note-content').value = '';
    loadNotes();
  }).catch(e => toast(e.error || 'Error', 'error'));
}
function deleteNote(id) {
  if (!confirm('Delete this note?')) return;
  api('/api/notes/' + id, { method: 'DELETE' }).then(() => { toast('Note deleted'); loadNotes(); })
    .catch(e => toast(e.error || 'Error', 'error'));
}

// ── Budget / Income ──
function loadBudget() {
  api('/api/income-summary').then(s => {
    const totalInc = s.total.total || 0;
    document.getElementById('budget-stats').innerHTML = `
      <div class="stat-card"><div class="label">Total Income</div><div class="value green">₹${totalInc.toFixed(2)}</div></div>
      <div class="stat-card"><div class="label">Sources</div><div class="value">${s.by_source.length}</div></div>
      <div class="stat-card"><div class="label">Transactions</div><div class="value">${s.total.count}</div></div>
    `;
  });
  api('/api/income').then(rows => {
    const tbody = document.getElementById('income-list');
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="5" class="empty">No income recorded</td></tr>';
      return;
    }
    tbody.innerHTML = rows.map(r => `<tr>
      <td data-label="Date">${r.date}</td>
      <td data-label="Source"><span class="chip green">${r.source}</span></td>
      <td data-label="Description">${r.description || '-'}</td>
      <td data-label="Amount" class="amount">₹${r.amount.toFixed(2)}</td>
      <td data-label="" class="actions" style="justify-content:flex-end">
        <button class="btn-outline btn-sm" onclick="editIncome(${r.id})">Edit</button>
        <button class="btn-danger btn-sm" onclick="deleteIncome(${r.id})">Del</button>
      </td>
    </tr>`).join('');
  });
  api('/api/income-sources').then(sources => {
    document.getElementById('source-list').innerHTML = sources.map(s => `<option value="${s}">`).join('');
  });
}
function addIncome() {
  const amount = document.getElementById('inc-amount').value;
  const source = document.getElementById('inc-source').value.trim();
  const date = document.getElementById('inc-date').value;
  const desc = document.getElementById('inc-desc').value;
  if (!amount || !source) { toast('Amount and source required', 'error'); return; }
  const amt = parseFloat(amount);
  if (isNaN(amt) || amt <= 0) { toast('Amount must be a positive number', 'error'); return; }
  api('/api/income', { method: 'POST', body: JSON.stringify({ amount: amt, source, date: date || undefined, description: desc }) })
    .then(() => { toast('Income added'); document.getElementById('inc-amount').value = ''; document.getElementById('inc-desc').value = ''; loadBudget(); })
    .catch(e => toast(e.error || 'Error', 'error'));
}
function deleteIncome(id) {
  if (!confirm('Delete this income entry?')) return;
  api('/api/income/' + id, { method: 'DELETE' }).then(() => { toast('Income deleted'); loadBudget(); })
    .catch(e => toast(e.error || 'Error', 'error'));
}

function goToDate(date) {
  const tabBtn = document.querySelector('[data-tab="expenses"]');
  if (tabBtn) tabBtn.click();
  document.getElementById('filter-from').value = date;
  document.getElementById('filter-to').value = date;
  loadExpenses();
}

function resetFilters() {
  document.getElementById('filter-category').value = '';
  document.getElementById('filter-from').value = '';
  document.getElementById('filter-to').value = '';
  document.getElementById('filter-search').value = '';
  loadExpenses();
}

// Set default dates
document.getElementById('add-date').value = new Date().toISOString().split('T')[0];
document.getElementById('note-date').value = new Date().toISOString().split('T')[0];
document.getElementById('inc-date').value = new Date().toISOString().split('T')[0];

// Register service worker
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js');
}

// Init
loadCategories();
loadExpenses();
loadSummary();
</script>
</body>
</html>"""


MANIFEST = """{
  "name": "Home Expenses Tracker",
  "short_name": "Expenses",
  "description": "Track your home expenses, income, and notes",
  "start_url": "/",
  "display": "standalone",
  "background_color": "#f5f7fa",
  "theme_color": "#4a90d9",
  "scope": "/",
  "icons": [
    {
      "src": "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Crect width='100' height='100' rx='20' fill='%234a90d9'/%3E%3Ctext x='50' y='68' font-size='50' text-anchor='middle' fill='white' font-family='sans-serif'%3E₹%3C/text%3E%3C/svg%3E",
      "sizes": "any",
      "type": "image/svg+xml",
      "purpose": "any maskable"
    }
  ]
}"""

SW_JS = """self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(clients.claim()));
self.addEventListener('fetch', (e) => {
  if (e.request.method === 'GET') {
    e.respondWith(
      caches.open('expenses-v1').then(cache => {
        return fetch(e.request).then(res => {
          cache.put(e.request, res.clone());
          return res;
        }).catch(() => cache.match(e.request));
      })
    );
  }
});
"""


def main():
    init_db()
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    server = HTTPServer(("0.0.0.0", port), ExpenseHandler)
    print(f"  Home Expenses web app running at:")
    print(f"  -> http://localhost:{port}")
    print(f"  -> http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
