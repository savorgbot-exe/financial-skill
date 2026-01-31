#!/usr/bin/env python3
"""
Import Swiss bank CSV (PostFinance format) into Notion Transactions database.

Usage:
    python3 import_bank_csv.py statement.csv --dry-run
    python3 import_bank_csv.py statement.csv --skip-duplicates
    python3 import_bank_csv.py statement.csv --year 2026 --month 1
"""

import csv
import sys
import os
import argparse
from datetime import datetime
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).parent))
import keychain
from config import (
    TRANSACTIONS_DB, CATEGORY_MAP,
    INTERNAL_TRANSFER_PATTERNS, LINKED_ACCOUNTS,
    DEFAULT_ACCOUNT, DEFAULT_CURRENCY
)


def get_notion_api_key():
    """Get Notion API key from keychain or environment."""
    key = keychain.get("notion_api_key")
    if not key:
        key = os.environ.get("NOTION_API_KEY")
    if not key:
        raise ValueError("Notion API key not found. Set via keychain or NOTION_API_KEY env var.")
    return key


def parse_csv(filepath: str) -> list[dict]:
    """Parse Swiss bank CSV file (PostFinance format)."""
    transactions = []
    
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    # Find the header row (contains "Datum;Bewegungstyp")
    header_idx = None
    for i, line in enumerate(lines):
        if line.startswith("Datum;Bewegungstyp"):
            header_idx = i
            break
    
    if header_idx is None:
        raise ValueError("Could not find header row in CSV. Expected 'Datum;Bewegungstyp' format.")
    
    # Parse from header onwards
    reader = csv.DictReader(lines[header_idx:], delimiter=';')
    
    for row in reader:
        if not row.get('Datum'):
            continue
        
        # Parse date (DD.MM.YYYY)
        try:
            date = datetime.strptime(row['Datum'], '%d.%m.%Y').strftime('%Y-%m-%d')
        except:
            continue
        
        description = row.get('Avisierungstext', '').strip('"')
        credit = row.get('Gutschrift in CHF', '').replace(',', '.').strip()
        debit = row.get('Lastschrift in CHF', '').replace(',', '.').strip()
        category_de = row.get('Kategorie', '')
        
        # Determine amount and type
        if credit and credit not in ['', '-']:
            amount = float(credit)
            tx_type = "Income"
        elif debit and debit not in ['', '-']:
            amount = abs(float(debit))
            tx_type = "Expense"
        else:
            continue
        
        # Check if internal transfer
        desc_lower = description.lower()
        is_internal = any(p.lower() in desc_lower for p in INTERNAL_TRANSFER_PATTERNS)
        is_internal = is_internal or any(acc.lower() in desc_lower for acc in LINKED_ACCOUNTS)
        if is_internal:
            tx_type = "Transfer"
        
        # Map category
        category = CATEGORY_MAP.get(category_de, "Other")
        if tx_type == "Income":
            category = "Income"
        
        transactions.append({
            "date": date,
            "description": description,
            "amount": amount,
            "type": tx_type,
            "category": category,
            "account": DEFAULT_ACCOUNT,
            "currency": DEFAULT_CURRENCY
        })
    
    return transactions


def create_notion_page(tx: dict) -> dict:
    """Create a transaction page in Notion."""
    headers = {
        "Authorization": f"Bearer {get_notion_api_key()}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json"
    }
    
    properties = {
        "Description": {"title": [{"text": {"content": tx["description"][:100]}}]},
        "Date": {"date": {"start": tx["date"]}},
        "Amount": {"number": tx["amount"]},
        "Amount CHF": {"number": tx["amount"]},
        "Currency": {"select": {"name": tx["currency"]}},
        "Type": {"select": {"name": tx["type"]}},
        "Category": {"select": {"name": tx["category"]}},
        "Account": {"select": {"name": tx["account"]}},
        "Status": {"select": {"name": "Completed"}}
    }
    
    data = {
        "parent": {"database_id": TRANSACTIONS_DB},
        "properties": properties
    }
    
    response = requests.post(
        "https://api.notion.com/v1/pages",
        headers=headers,
        json=data
    )
    
    return response.json()


def check_existing(date: str, description: str, amount: float) -> bool:
    """Check if transaction already exists in Notion."""
    headers = {
        "Authorization": f"Bearer {get_notion_api_key()}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json"
    }
    
    query = {
        "filter": {
            "and": [
                {"property": "Date", "date": {"equals": date}},
                {"property": "Amount", "number": {"equals": amount}}
            ]
        },
        "page_size": 10
    }
    
    response = requests.post(
        f"https://api.notion.com/v1/databases/{TRANSACTIONS_DB}/query",
        headers=headers,
        json=query
    )
    
    results = response.json().get("results", [])
    
    for page in results:
        props = page.get("properties", {})
        existing_desc = ""
        if props.get("Description", {}).get("title"):
            existing_desc = props["Description"]["title"][0].get("plain_text", "")
        
        # Simple match: if first 20 chars match, consider duplicate
        if existing_desc[:20].lower() == description[:20].lower():
            return True
    
    return False


def main():
    parser = argparse.ArgumentParser(description="Import bank CSV to Notion")
    parser.add_argument("csv_file", help="Path to CSV file")
    parser.add_argument("--dry-run", action="store_true", help="Parse only, don't import")
    parser.add_argument("--skip-duplicates", action="store_true", default=True, help="Skip existing transactions")
    parser.add_argument("--year", type=int, help="Only import transactions from this year")
    parser.add_argument("--month", type=int, help="Only import transactions from this month (requires --year)")
    args = parser.parse_args()
    
    print(f"Parsing {args.csv_file}...")
    transactions = parse_csv(args.csv_file)
    print(f"Found {len(transactions)} transactions")
    
    # Filter by year/month if specified
    if args.year:
        transactions = [t for t in transactions if t["date"].startswith(str(args.year))]
        print(f"Filtered to {len(transactions)} transactions for {args.year}")
    
    if args.month and args.year:
        month_str = f"{args.year}-{args.month:02d}"
        transactions = [t for t in transactions if t["date"].startswith(month_str)]
        print(f"Filtered to {len(transactions)} transactions for {month_str}")
    
    if args.dry_run:
        print("\n--- DRY RUN ---")
        for tx in transactions[:20]:
            print(f"{tx['date']} | {tx['type']:8} | {tx['amount']:>10.2f} | {tx['category']:12} | {tx['description'][:40]}")
        if len(transactions) > 20:
            print(f"... and {len(transactions) - 20} more")
        return
    
    # Import to Notion
    imported = 0
    skipped = 0
    errors = 0
    
    print("\nImporting to Notion...")
    for i, tx in enumerate(transactions):
        if args.skip_duplicates and check_existing(tx["date"], tx["description"], tx["amount"]):
            skipped += 1
            continue
        
        try:
            result = create_notion_page(tx)
            if "id" in result:
                imported += 1
            else:
                errors += 1
                print(f"Error: {result.get('message', 'Unknown error')}")
        except Exception as e:
            errors += 1
            print(f"Error importing {tx['description'][:30]}: {e}")
        
        if (i + 1) % 50 == 0:
            print(f"  Processed {i + 1}/{len(transactions)}...")
    
    print(f"\n✓ Import complete: {imported} imported, {skipped} skipped (duplicates), {errors} errors")


if __name__ == "__main__":
    main()
