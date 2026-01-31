#!/usr/bin/env python3
"""
Monthly Financial Report Generator (One-Page Format)
Generates a single-page professional PDF from Notion financial data.

Usage:
    python3 generate_financial_report.py --month 1 --year 2026
"""

import argparse
import os
import sys
from datetime import datetime
from calendar import monthrange
from pathlib import Path

# PDF generation
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT

# Charts
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from io import BytesIO

# API clients
import requests

# Local imports
sys.path.insert(0, str(Path(__file__).parent))
import keychain
from config import (
    TRANSACTIONS_DB, COLORS,
    INTERNAL_TRANSFER_PATTERNS, LINKED_ACCOUNTS
)

# =============================================================================
# CONFIGURATION
# =============================================================================

def get_notion_api_key():
    """Get Notion API key from keychain or environment."""
    key = keychain.get("notion_api_key")
    if not key:
        key = os.environ.get("NOTION_API_KEY")
    if not key:
        raise ValueError("Notion API key not found. Set via keychain or NOTION_API_KEY env var.")
    return key


# =============================================================================
# NOTION API
# =============================================================================

def notion_request(endpoint: str, method: str = "GET", data: dict = None) -> dict:
    headers = {
        "Authorization": f"Bearer {get_notion_api_key()}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json"
    }
    url = f"https://api.notion.com/v1/{endpoint}"
    
    if method == "POST":
        response = requests.post(url, headers=headers, json=data)
    else:
        response = requests.get(url, headers=headers)
    
    response.raise_for_status()
    return response.json()


def get_transactions(year: int, month: int) -> list[dict]:
    """Fetch all transactions for a given month."""
    start_date = f"{year}-{month:02d}-01"
    _, last_day = monthrange(year, month)
    end_date = f"{year}-{month:02d}-{last_day}"
    
    transactions = []
    has_more = True
    start_cursor = None
    
    while has_more:
        query = {
            "page_size": 100,
            "filter": {
                "and": [
                    {"property": "Date", "date": {"on_or_after": start_date}},
                    {"property": "Date", "date": {"on_or_before": end_date}}
                ]
            },
            "sorts": [{"property": "Date", "direction": "ascending"}]
        }
        if start_cursor:
            query["start_cursor"] = start_cursor
        
        result = notion_request(f"databases/{TRANSACTIONS_DB}/query", "POST", query)
        
        for page in result.get("results", []):
            props = page["properties"]
            tx = {
                "id": page["id"],
                "description": extract_title(props.get("Description", {})),
                "date": extract_date(props.get("Date", {})),
                "amount": extract_number(props.get("Amount", {})),
                "amount_chf": extract_number(props.get("Amount CHF", {})),
                "currency": extract_select(props.get("Currency", {})),
                "type": extract_select(props.get("Type", {})),
                "category": extract_select(props.get("Category", {})),
                "account": extract_select(props.get("Account", {})),
                "status": extract_select(props.get("Status", {})),
                "recurring": extract_checkbox(props.get("Recurring", {}))
            }
            transactions.append(tx)
        
        has_more = result.get("has_more", False)
        start_cursor = result.get("next_cursor")
    
    return transactions


def extract_title(prop: dict) -> str:
    title = prop.get("title", [])
    return title[0]["plain_text"] if title else ""

def extract_text(prop: dict) -> str:
    text = prop.get("rich_text", [])
    return text[0]["plain_text"] if text else ""

def extract_number(prop: dict) -> float:
    return prop.get("number") or 0.0

def extract_date(prop: dict) -> str:
    date = prop.get("date", {})
    return date.get("start", "") if date else ""

def extract_select(prop: dict) -> str:
    select = prop.get("select", {})
    return select.get("name", "") if select else ""

def extract_checkbox(prop: dict) -> bool:
    return prop.get("checkbox", False)


# =============================================================================
# DATA ANALYSIS
# =============================================================================

def is_internal_transfer(description: str) -> bool:
    """Detect internal transfers between own accounts."""
    desc_lower = description.lower()
    
    # Check configured patterns
    for pattern in INTERNAL_TRANSFER_PATTERNS:
        if pattern.lower() in desc_lower:
            return True
    
    # Check linked accounts
    for account in LINKED_ACCOUNTS:
        if account.lower() in desc_lower:
            return True
    
    return False


def analyze_transactions(transactions: list[dict]) -> dict:
    """Analyze transactions and compute metrics."""
    income = []
    expenses = []
    by_category = {}
    by_merchant = {}
    subscriptions = []
    daily_flow = {}
    internal_transfers = []
    
    for tx in transactions:
        amount = tx["amount_chf"] or tx["amount"]
        if not amount:
            continue
            
        tx_type = tx["type"].lower() if tx["type"] else ""
        category = tx["category"] or "Uncategorized"
        description = tx["description"] or "Unknown"
        date = tx["date"]
        
        # Skip internal transfers between own accounts
        if tx_type == "transfer" or is_internal_transfer(description):
            internal_transfers.append({"amount": abs(amount), "description": description, "date": date})
            continue
        
        flow_amount = 0
        
        if tx_type == "expense":
            expenses.append({"amount": abs(amount), "description": description, "date": date, "category": category})
            flow_amount = -abs(amount)
            by_category[category] = by_category.get(category, 0) + abs(amount)
            merchant = description.split()[0] if description else "Unknown"
            by_merchant[merchant] = by_merchant.get(merchant, 0) + abs(amount)
            if tx["recurring"]:
                subscriptions.append({"name": description, "amount": abs(amount)})
                
        elif tx_type == "income":
            income.append({"amount": abs(amount), "description": description, "date": date})
            flow_amount = abs(amount)
            
        elif amount < 0:
            expenses.append({"amount": abs(amount), "description": description, "date": date, "category": category})
            flow_amount = -abs(amount)
            by_category[category] = by_category.get(category, 0) + abs(amount)
            merchant = description.split()[0] if description else "Unknown"
            by_merchant[merchant] = by_merchant.get(merchant, 0) + abs(amount)
            if tx["recurring"]:
                subscriptions.append({"name": description, "amount": abs(amount)})
                
        elif amount > 0:
            income.append({"amount": abs(amount), "description": description, "date": date})
            flow_amount = abs(amount)
        
        if date and flow_amount != 0:
            daily_flow[date] = daily_flow.get(date, 0) + flow_amount
    
    total_income = sum(i["amount"] for i in income)
    total_expenses = sum(e["amount"] for e in expenses)
    net_flow = total_income - total_expenses
    
    top_categories = sorted(by_category.items(), key=lambda x: x[1], reverse=True)
    top_merchants = sorted(by_merchant.items(), key=lambda x: x[1], reverse=True)[:5]
    
    return {
        "total_income": total_income,
        "total_expenses": total_expenses,
        "net_flow": net_flow,
        "income_transactions": income,
        "expense_transactions": expenses,
        "by_category": dict(top_categories),
        "top_merchants": dict(top_merchants),
        "subscriptions": subscriptions,
        "daily_flow": daily_flow,
        "tx_count": len(transactions),
        "internal_transfers": internal_transfers,
        "transfers_excluded": len(internal_transfers)
    }


# =============================================================================
# CHART GENERATION
# =============================================================================

def setup_chart_style():
    plt.style.use('seaborn-v0_8-whitegrid')
    plt.rcParams.update({
        'font.family': 'sans-serif',
        'font.sans-serif': ['Helvetica Neue', 'Arial'],
        'font.size': 8,
        'axes.labelsize': 8,
        'axes.titlesize': 9,
        'axes.spines.top': False,
        'axes.spines.right': False,
        'axes.spines.left': False,
        'axes.grid': True,
        'axes.grid.axis': 'y',
        'grid.alpha': 0.3,
        'grid.color': COLORS["grid"],
        'figure.facecolor': COLORS["background"],
        'axes.facecolor': COLORS["background"],
    })


def create_income_expense_bar(analysis: dict) -> BytesIO:
    setup_chart_style()
    fig, ax = plt.subplots(figsize=(2.5, 1.8))
    
    categories = ['Income', 'Expenses']
    values = [analysis["total_income"], analysis["total_expenses"]]
    colors_list = [COLORS["income"], COLORS["expense"]]
    
    bars = ax.bar(categories, values, color=colors_list, width=0.6)
    
    for bar, val in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + max(values)*0.02,
                f'{val:,.0f}', ha='center', va='bottom', fontsize=7)
    
    ax.set_ylabel('CHF', fontsize=7)
    ax.tick_params(axis='both', labelsize=7)
    if max(values) > 0:
        ax.set_ylim(0, max(values) * 1.15)
    
    plt.tight_layout(pad=0.5)
    buf = BytesIO()
    plt.savefig(buf, format='png', dpi=150, bbox_inches='tight')
    plt.close()
    buf.seek(0)
    return buf


def create_category_pie(by_category: dict) -> BytesIO:
    setup_chart_style()
    
    items = list(by_category.items())[:6]
    if len(items) == 0:
        return None
    
    fig, ax = plt.subplots(figsize=(2.5, 2))
    
    labels = [cat for cat, _ in items]
    sizes = [amt for _, amt in items]
    colors_list = plt.cm.Blues(range(80, 220, 140 // max(len(items), 1)))[:len(items)]
    
    wedges, texts = ax.pie(sizes, labels=None, colors=colors_list, startangle=90)
    
    legend_labels = [f'{cat}: {amt:,.0f}' for cat, amt in items]
    ax.legend(wedges, legend_labels, loc='center left', bbox_to_anchor=(1, 0.5), fontsize=6)
    
    plt.tight_layout(pad=0.5)
    buf = BytesIO()
    plt.savefig(buf, format='png', dpi=150, bbox_inches='tight')
    plt.close()
    buf.seek(0)
    return buf


def create_cashflow_line(daily_flow: dict, year: int, month: int) -> BytesIO:
    setup_chart_style()
    
    if not daily_flow:
        return None
    
    sorted_dates = sorted(daily_flow.keys())
    dates = [datetime.strptime(d, "%Y-%m-%d") for d in sorted_dates]
    cumulative = []
    running = 0
    for d in sorted_dates:
        running += daily_flow[d]
        cumulative.append(running)
    
    fig, ax = plt.subplots(figsize=(3.5, 1.5))
    
    ax.plot(dates, cumulative, color=COLORS["neutral"], linewidth=1.5)
    ax.fill_between(dates, cumulative, alpha=0.1, color=COLORS["neutral"])
    
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%d'))
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=7))
    
    ax.set_ylabel('CHF', fontsize=7)
    ax.tick_params(axis='both', labelsize=6)
    
    if cumulative:
        final = cumulative[-1]
        color = COLORS["income"] if final >= 0 else COLORS["expense"]
        ax.annotate(f'{final:+,.0f}', xy=(dates[-1], final),
                   xytext=(5, 0), textcoords='offset points',
                   fontsize=7, color=color, fontweight='bold')
    
    plt.tight_layout(pad=0.5)
    buf = BytesIO()
    plt.savefig(buf, format='png', dpi=150, bbox_inches='tight')
    plt.close()
    buf.seek(0)
    return buf


# =============================================================================
# PDF GENERATION
# =============================================================================

def generate_pdf(year: int, month: int, analysis: dict, output_path: str):
    styles = getSampleStyleSheet()
    
    # Custom styles
    styles.add(ParagraphStyle('RptTitle', parent=styles['Heading1'], fontSize=16,
                              textColor=colors.HexColor(COLORS["text"]), alignment=TA_LEFT, spaceAfter=2*mm))
    styles.add(ParagraphStyle('RptSubtitle', parent=styles['Normal'], fontSize=9,
                              textColor=colors.HexColor(COLORS["text_secondary"]), spaceAfter=4*mm))
    styles.add(ParagraphStyle('RptSection', parent=styles['Heading2'], fontSize=10,
                              textColor=colors.HexColor(COLORS["text"]), spaceBefore=3*mm, spaceAfter=2*mm))
    styles.add(ParagraphStyle('RptBody', parent=styles['Normal'], fontSize=9,
                              textColor=colors.HexColor(COLORS["text"]), leading=12))
    styles.add(ParagraphStyle('RptSmall', parent=styles['Normal'], fontSize=7,
                              textColor=colors.HexColor(COLORS["text_secondary"])))
    styles.add(ParagraphStyle('RptKPI', parent=styles['Normal'], fontSize=11,
                              textColor=colors.HexColor(COLORS["text"]), alignment=TA_CENTER))
    styles.add(ParagraphStyle('RptKPILabel', parent=styles['Normal'], fontSize=7,
                              textColor=colors.HexColor(COLORS["text_secondary"]), alignment=TA_CENTER))
    
    doc = SimpleDocTemplate(output_path, pagesize=A4,
                           leftMargin=15*mm, rightMargin=15*mm,
                           topMargin=15*mm, bottomMargin=15*mm)
    
    story = []
    month_name = datetime(year, month, 1).strftime("%B %Y")
    
    # Header
    story.append(Paragraph(f"Financial Report — {month_name}", styles['RptTitle']))
    story.append(Paragraph(f"Generated {datetime.now().strftime('%Y-%m-%d')} · {analysis['tx_count']} transactions", styles['RptSubtitle']))
    
    # KPI Row
    net = analysis['net_flow']
    net_color = COLORS["income"] if net >= 0 else COLORS["expense"]
    
    kpi_data = [
        [Paragraph(f"<b>CHF {analysis['total_income']:,.0f}</b>", styles['RptKPI']),
         Paragraph(f"<b>CHF {analysis['total_expenses']:,.0f}</b>", styles['RptKPI']),
         Paragraph(f"<font color='{net_color}'><b>CHF {net:+,.0f}</b></font>", styles['RptKPI'])],
        [Paragraph("Income", styles['RptKPILabel']),
         Paragraph("Expenses", styles['RptKPILabel']),
         Paragraph("Net Flow", styles['RptKPILabel'])]
    ]
    
    kpi_table = Table(kpi_data, colWidths=[60*mm, 60*mm, 60*mm])
    kpi_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 2*mm),
        ('TOPPADDING', (0, 1), (-1, 1), 0),
    ]))
    story.append(kpi_table)
    story.append(Spacer(1, 4*mm))
    
    # Charts row
    chart_row = []
    
    bar_buf = create_income_expense_bar(analysis)
    bar_img = Image(bar_buf, width=55*mm, height=40*mm)
    
    pie_buf = create_category_pie(analysis['by_category'])
    if pie_buf:
        pie_img = Image(pie_buf, width=65*mm, height=45*mm)
    else:
        pie_img = Paragraph("<i>No category data</i>", styles['RptSmall'])
    
    chart_table = Table([[bar_img, pie_img]], colWidths=[60*mm, 70*mm])
    chart_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(chart_table)
    story.append(Spacer(1, 3*mm))
    
    # Cash flow chart
    story.append(Paragraph("<b>Cash Flow</b>", styles['RptSection']))
    flow_buf = create_cashflow_line(analysis['daily_flow'], year, month)
    if flow_buf:
        flow_img = Image(flow_buf, width=170*mm, height=38*mm)
        story.append(flow_img)
    story.append(Spacer(1, 3*mm))
    
    # Breakdown tables
    story.append(Paragraph("<b>Breakdown</b>", styles['RptSection']))
    
    merchant_rows = [['Merchant', 'CHF']]
    for merchant, amt in list(analysis['top_merchants'].items())[:5]:
        merchant_rows.append([merchant[:20], f"{amt:,.0f}"])
    
    merchant_table = Table(merchant_rows, colWidths=[45*mm, 20*mm])
    merchant_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor(COLORS["text"])),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5*mm),
        ('LINEBELOW', (0, 0), (-1, 0), 0.5, colors.HexColor(COLORS["grid"])),
    ]))
    
    cat_rows = [['Category', 'CHF']]
    for cat, amt in list(analysis['by_category'].items())[:5]:
        cat_rows.append([cat[:20], f"{amt:,.0f}"])
    
    cat_table = Table(cat_rows, colWidths=[45*mm, 20*mm])
    cat_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor(COLORS["text"])),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5*mm),
        ('LINEBELOW', (0, 0), (-1, 0), 0.5, colors.HexColor(COLORS["grid"])),
    ]))
    
    breakdown_table = Table([[merchant_table, Spacer(10*mm, 1), cat_table]], colWidths=[70*mm, 15*mm, 70*mm])
    story.append(breakdown_table)
    
    # Subscriptions
    if analysis['subscriptions']:
        story.append(Spacer(1, 3*mm))
        subs_total = sum(s['amount'] for s in analysis['subscriptions'])
        subs_text = f"<b>Recurring:</b> {len(analysis['subscriptions'])} subscriptions totaling CHF {subs_total:,.0f}/mo"
        story.append(Paragraph(subs_text, styles['RptBody']))
    
    # Footer
    story.append(Spacer(1, 4*mm))
    story.append(Paragraph("Transfers excluded · Amounts in CHF · Data from Notion", styles['RptSmall']))
    
    doc.build(story)
    print(f"✓ Report saved to: {output_path}")


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Generate monthly financial report")
    parser.add_argument("--month", "-m", type=int, required=True, help="Month (1-12)")
    parser.add_argument("--year", "-y", type=int, required=True, help="Year")
    parser.add_argument("--output", "-o", type=str, help="Output PDF path")
    args = parser.parse_args()
    
    if args.month < 1 or args.month > 12:
        print("Error: Month must be between 1 and 12")
        sys.exit(1)
    
    if not args.output:
        output_dir = Path.home() / "Documents" / "Financial Reports"
        output_dir.mkdir(parents=True, exist_ok=True)
        args.output = str(output_dir / f"financial-report-{args.month:02d}-{args.year}.pdf")
    
    print(f"Generating report for {args.month:02d}/{args.year}...")
    
    print("  Fetching transactions...")
    transactions = get_transactions(args.year, args.month)
    print(f"  Found {len(transactions)} transactions")
    
    print("  Analyzing...")
    analysis = analyze_transactions(transactions)
    
    print("  Generating PDF...")
    generate_pdf(args.year, args.month, analysis, args.output)


if __name__ == "__main__":
    main()
