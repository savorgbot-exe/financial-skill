"""
Configuration for Financial Tracking Skill

Update these values with your own Notion database IDs and wallet addresses.
"""

import os

# =============================================================================
# NOTION DATABASE IDs
# =============================================================================
# Find your database ID in the Notion URL:
# https://notion.so/workspace/DATABASE_ID?v=...

TRANSACTIONS_DB = os.environ.get("NOTION_TRANSACTIONS_DB", "your-transactions-db-id")
ACCOUNTS_DB = os.environ.get("NOTION_ACCOUNTS_DB", "your-accounts-db-id")
CALENDAR_DB = os.environ.get("NOTION_CALENDAR_DB", "your-calendar-db-id")
TODO_DB = os.environ.get("NOTION_TODO_DB", "your-todo-db-id")
KB_DB = os.environ.get("NOTION_KB_DB", "your-knowledge-base-db-id")

# =============================================================================
# CRYPTO WALLETS (Optional)
# =============================================================================
# Add your wallet addresses for portfolio tracking

CRYPTO_WALLETS = {
    # "Wallet Name": "0x...",
    # "Hot": "0x1234...",
    # "Cold": "0x5678...",
}

# Solana wallet (optional)
SOLANA_WALLET = os.environ.get("SOLANA_WALLET", "")

# =============================================================================
# INTERNAL TRANSFER PATTERNS
# =============================================================================
# Patterns to detect internal transfers between your own accounts
# These will be excluded from income/expense calculations

INTERNAL_TRANSFER_PATTERNS = [
    # Add patterns that match transfers between your accounts
    # e.g., "transfer to savings", "payment from checking"
]

# Known account identifiers to exclude (e.g., IBANs of linked accounts)
LINKED_ACCOUNTS = [
    # "FR76...",  # Example: Linked exchange account
]

# =============================================================================
# REPORT STYLING
# =============================================================================

COLORS = {
    "income": "#4A7C59",      # Green
    "expense": "#8B4049",     # Red
    "neutral": "#6B7280",     # Gray
    "text": "#1F1F1F",
    "text_secondary": "#6B6B6B",
    "background": "#FFFFFF",
    "grid": "#E5E7EB",
    "teal": "#0d9488",
    "coral": "#f97316",
    "blue": "#3b82f6",
}

# =============================================================================
# BANK IMPORT SETTINGS
# =============================================================================

# German -> English category mapping for PostFinance
CATEGORY_MAP = {
    "Sonstige Einnahmen": "Income",
    "Einkaufen // Sonstiges Einkaufen": "Shopping",
    "Finanzen // Steuern": "Taxes",
    "Finanzen // Gebühren": "Fees",
    "Finanzen // Versicherungen": "Insurance",
    "Finanzen // Sonstige Geldtransfers": "Transfers",
    "Wohnen // Möbel": "Home",
    "Wohnen // Miete": "Rent",
    "Wohnen // Haushalt": "Household",
    "Sonstige Ausgaben": "Other",
    "Mobilität // Tanken": "Transport",
    "Mobilität // Auto": "Transport",
    "Mobilität // Öffentlicher Verkehr": "Transport",
    "Essen & Trinken // Auswärts essen": "Food & Dining",
    "Essen & Trinken // Lebensmittel": "Groceries",
    "Freizeit // Unterhaltung": "Entertainment",
    "Freizeit // Reisen": "Travel",
    "Gesundheit // Arzt & Apotheke": "Health",
}

# Default account name for imported transactions
DEFAULT_ACCOUNT = "PostFinance"
DEFAULT_CURRENCY = "CHF"
