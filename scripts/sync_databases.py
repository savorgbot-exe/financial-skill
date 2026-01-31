#!/usr/bin/env python3
"""
Database sync for Financial Tracking Skill
- Notion Calendar ↔ Google Calendar (if gog CLI available)
- Todos with due dates → Calendar
- Knowledge Base actionable items → Todos

Usage:
    python3 sync_databases.py
"""

import json
import os
import sys
import subprocess
import requests
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import keychain
from config import CALENDAR_DB, TODO_DB, KB_DB

# Paths
CONFIG_DIR = os.path.expanduser("~/.config/financial-skill")
SYNC_STATE_PATH = os.path.join(CONFIG_DIR, "sync_state.json")


def get_notion_api_key():
    """Get Notion API key from keychain or environment."""
    key = keychain.get("notion_api_key")
    if not key:
        key = os.environ.get("NOTION_API_KEY")
    if not key:
        raise ValueError("Notion API key not found.")
    return key


def load_sync_state():
    if os.path.exists(SYNC_STATE_PATH):
        with open(SYNC_STATE_PATH) as f:
            return json.load(f)
    return {"synced_events": {}, "synced_todos": {}, "last_sync": None}


def save_sync_state(state):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    state["last_sync"] = datetime.now().isoformat()
    with open(SYNC_STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)


def notion_headers(key):
    return {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Notion-Version": "2022-06-28"
    }


def query_notion_db(key, db_id, filter_obj=None):
    """Query a Notion database."""
    data = {}
    if filter_obj:
        data["filter"] = filter_obj
    r = requests.post(
        f"https://api.notion.com/v1/databases/{db_id}/query",
        headers=notion_headers(key),
        json=data
    )
    if r.status_code == 200:
        return r.json().get("results", [])
    print(f"Notion query error: {r.status_code} {r.text[:100]}")
    return []


def create_notion_page(key, db_id, properties):
    """Create a Notion page."""
    r = requests.post(
        "https://api.notion.com/v1/pages",
        headers=notion_headers(key),
        json={
            "parent": {"database_id": db_id},
            "properties": properties
        }
    )
    if r.status_code == 200:
        return r.json()
    print(f"Notion create error: {r.status_code} {r.text[:100]}")
    return None


def update_notion_page(key, page_id, properties):
    """Update a Notion page."""
    r = requests.patch(
        f"https://api.notion.com/v1/pages/{page_id}",
        headers=notion_headers(key),
        json={"properties": properties}
    )
    return r.status_code == 200


def get_title(page):
    """Extract title from Notion page."""
    for prop_name in ["Name", "Task name", "Title"]:
        prop = page.get("properties", {}).get(prop_name, {})
        if prop.get("type") == "title":
            title_arr = prop.get("title", [])
            if title_arr:
                return title_arr[0].get("text", {}).get("content", "")
    return ""


def get_date(page, prop_name="Date"):
    """Extract date from Notion page."""
    prop = page.get("properties", {}).get(prop_name, {})
    if prop.get("type") == "date":
        date_obj = prop.get("date")
        if date_obj:
            return date_obj.get("start")
    return None


def get_select(page, prop_name):
    """Extract select value from Notion page."""
    prop = page.get("properties", {}).get(prop_name, {})
    if prop.get("type") == "select":
        select = prop.get("select")
        if select:
            return select.get("name")
    return None


def check_gog_available():
    """Check if gog CLI is available for Google Calendar sync."""
    try:
        result = subprocess.run(["which", "gog"], capture_output=True, text=True)
        return result.returncode == 0
    except:
        return False


def sync_todos_to_calendar(key, state):
    """Sync Todos with due dates → Calendar."""
    print("\n✅ Syncing Todos → Calendar...")
    
    # Get todos with due dates that aren't completed
    todos = query_notion_db(key, TODO_DB, {
        "and": [
            {"property": "Due date", "date": {"is_not_empty": True}},
            {"property": "Status", "status": {"does_not_equal": "Done"}}
        ]
    })
    
    existing_cal = query_notion_db(key, CALENDAR_DB)
    existing_titles = {get_title(p) for p in existing_cal}
    
    added = 0
    for todo in todos:
        title = get_title(todo)
        due_date = get_date(todo, "Due date")
        todo_id = todo["id"]
        
        if not title or not due_date:
            continue
        
        cal_title = f"📋 {title}"
        if cal_title in existing_titles or todo_id in state["synced_todos"]:
            continue
        
        page = create_notion_page(key, CALENDAR_DB, {
            "Name": {"title": [{"text": {"content": cal_title}}]},
            "Date": {"date": {"start": due_date}},
            "Type": {"select": {"name": "Task"}},
            "Source": {"select": {"name": "Todo"}},
            "Synced": {"checkbox": False}
        })
        
        if page:
            state["synced_todos"][todo_id] = {"title": title, "date": due_date}
            added += 1
            print(f"  ✓ {title} ({due_date})")
    
    if added:
        print(f"  Added {added} todos to Calendar")
    else:
        print("  No new todos to sync")


def sync_kb_to_todos(key, state):
    """Sync actionable Knowledge Base items → Todos."""
    print("\n📚 Syncing Knowledge Base → Todos...")
    
    # Get unread KB items
    kb_items = query_notion_db(key, KB_DB, {
        "property": "Status",
        "select": {"equals": "Unread"}
    })
    
    existing_todos = query_notion_db(key, TODO_DB)
    existing_titles = {get_title(t) for t in existing_todos}
    
    added = 0
    for item in kb_items:
        title = get_title(item)
        item_type = get_select(item, "Type")
        url = item.get("properties", {}).get("URL", {}).get("url", "")
        
        if not title:
            continue
        
        # Only create todos for certain types
        actionable_types = ["Article", "PDF"]
        if item_type not in actionable_types:
            continue
        
        todo_title = f"📖 Read: {title}"
        if todo_title in existing_titles:
            continue
        
        page = create_notion_page(key, TODO_DB, {
            "Task name": {"title": [{"text": {"content": todo_title}}]},
            "Status": {"status": {"name": "Not started"}},
            "Type": {"select": {"name": "Review"}},
            "Source": {"select": {"name": "Manual"}},
            "Importance": {"select": {"name": "Low"}}
        })
        
        if page:
            added += 1
            print(f"  ✓ {todo_title}")
    
    if added:
        print(f"  Created {added} todos from KB")
    else:
        print("  No new actionable KB items")


def run_sync():
    """Main sync function."""
    print("🔄 Starting database sync...")
    
    key = get_notion_api_key()
    state = load_sync_state()
    
    # Run syncs
    sync_todos_to_calendar(key, state)
    sync_kb_to_todos(key, state)
    
    # Google Calendar sync (if gog CLI available)
    if check_gog_available():
        print("\n📅 Google Calendar sync available (configure in gog CLI)")
    else:
        print("\n📅 Google Calendar sync: gog CLI not found (optional)")
    
    save_sync_state(state)
    print("\n✓ Sync complete!")


if __name__ == "__main__":
    run_sync()
