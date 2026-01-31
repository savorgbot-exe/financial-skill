---
name: financial-tracking
description: Personal finance tracking with Notion integration. Generate monthly PDF reports with income/expense analysis, category breakdowns, cash flow charts, and crypto portfolio tracking. Import bank CSV statements, sync databases, and visualize spending patterns. Use when user asks for financial reports, expense tracking, budget analysis, bank statement imports, or Notion-based finance management.
---

# Financial Tracking Skill

A comprehensive personal finance system using Notion as the backend database. Generates professional PDF reports, imports bank statements, and provides spending insights.

## Features

- **Monthly PDF Reports**: Single-page infographic-style reports with KPIs, charts, and breakdowns
- **Bank CSV Import**: Parse and import Swiss bank (PostFinance) CSV statements
- **Database Sync**: Sync between Notion Calendar, Todos, and Knowledge Base
- **Crypto Portfolio**: Track EVM wallet balances via Zerion API
- **Spending Analysis**: Category breakdowns, merchant tracking, recurring costs detection

## Setup

### Required Notion Databases

Create these databases in Notion and note their IDs:

| Database | Required Properties |
|----------|-------------------|
| **Transactions** | Description (title), Date, Amount, Amount CHF, Currency, Type (select: Income/Expense/Transfer), Category, Account, Status, Recurring (checkbox) |
| **Accounts** | Name (title), Type, Institution, Currency, Current Balance, Last Updated |
| **Calendar** | Name (title), Date, Type, Source, Synced (checkbox) |
| **Todo List** | Task name (title), Status, Due date, Source, Importance |

### Environment Setup

Store credentials in macOS Keychain (recommended) or environment variables:

```bash
# Using the included keychain helper
python3 scripts/keychain.py set notion_api_key "your-notion-key"
python3 scripts/keychain.py set zerion_api_key "your-zerion-key"  # Optional, for crypto

# Or via environment variables
export NOTION_API_KEY="your-notion-key"
export ZERION_API_KEY="your-zerion-key"
```

### Configuration

Edit `scripts/config.py` to set your database IDs and wallet addresses.

## Usage

### Generate Monthly Report

```bash
python3 scripts/generate_financial_report.py --month 1 --year 2026
# Output: ~/Documents/Financial Reports/financial-report-01-2026.pdf

# Infographic style (recommended)
python3 scripts/report_infographic.py --month 1 --year 2026
```

### Import Bank Statement

```bash
# Dry run first
python3 scripts/import_bank_csv.py statement.csv --dry-run

# Import with duplicate detection
python3 scripts/import_bank_csv.py statement.csv --skip-duplicates

# Filter by date
python3 scripts/import_bank_csv.py statement.csv --year 2026 --month 1
```

### Database Sync

```bash
python3 scripts/sync_databases.py
```

Syncs:
- Todos with due dates → Calendar
- Notion Calendar ↔ Google Calendar (if configured)
- Knowledge Base actionable items → Todos

## Scripts Reference

| Script | Purpose |
|--------|---------|
| `generate_financial_report.py` | Classic single-page PDF report |
| `report_infographic.py` | Modern infographic-style report |
| `import_bank_csv.py` | Import PostFinance CSV statements |
| `sync_databases.py` | Sync between Notion databases |
| `keychain.py` | macOS Keychain credential helper |
| `config.py` | Configuration (database IDs, wallets) |

## Customization

### Adding Bank Formats

Edit `import_bank_csv.py` to add parsers for other bank formats. The CSV parser looks for:
- Header row starting with "Datum;Bewegungstyp"
- Date format: DD.MM.YYYY
- Credit/Debit columns with comma decimal separator

### Category Mapping

The `CATEGORY_MAP` in `import_bank_csv.py` translates German categories to English. Customize for your bank's categorization.

### Internal Transfer Detection

Transactions are excluded from reports when detected as internal transfers. Add patterns to `INTERNAL_PATTERNS` in both report scripts.

## Dependencies

```bash
pip install reportlab matplotlib requests
```

Optional for Google Calendar sync:
```bash
# Install gog CLI for Google Workspace
npm install -g gog
```
