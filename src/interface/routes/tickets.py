"""Tickets & recent activity routes — extracted from server.py."""

import datetime
import json
import os
import uuid
import logging
from pathlib import Path

from fastapi import APIRouter, Request

logger = logging.getLogger(__name__)

router = APIRouter()

# --- TICKETS DATA ---
tickets_file = Path(__file__).parent.parent.parent.parent / "data" / "tickets.json"


def _load_tickets():
    if not tickets_file.exists():
        return []
    try:
        with open(tickets_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _save_tickets(tickets):
    os.makedirs(tickets_file.parent, exist_ok=True)
    with open(tickets_file, "w", encoding="utf-8") as f:
        json.dump(tickets, f, indent=2, ensure_ascii=False)


@router.get("/api/tickets")
def api_get_tickets():
    return _load_tickets()


@router.post("/api/tickets")
async def api_create_ticket(request: Request):
    data = await request.json()
    title = data.get("title", "").strip()
    if not title:
        return {"error": "Title is required"}

    ticket = {
        "id": uuid.uuid4().hex[:8],
        "title": title,
        "description": data.get("description", "").strip(),
        "priority": data.get("priority", "medium"),
        "status": "open",
        "author": data.get("author", "Anonymous").strip(),
        "recurring": data.get("recurring", False),
        "claude_note": "",
        "user_note": "",
        "created": datetime.datetime.now().isoformat(),
        "updated": datetime.datetime.now().isoformat(),
    }

    tickets = _load_tickets()
    tickets.append(ticket)
    _save_tickets(tickets)
    return ticket


@router.patch("/api/tickets/{ticket_id}")
async def api_update_ticket(ticket_id: str, request: Request):
    data = await request.json()
    tickets = _load_tickets()

    for t in tickets:
        if t["id"] == ticket_id:
            for key in ["title", "description", "priority", "status", "claude_note", "user_note", "recurring"]:
                if key in data:
                    t[key] = data[key]
            t["updated"] = datetime.datetime.now().isoformat()
            _save_tickets(tickets)
            return t

    return {"error": "Ticket not found"}


@router.delete("/api/tickets/{ticket_id}")
def api_delete_ticket(ticket_id: str):
    tickets = _load_tickets()
    tickets = [t for t in tickets if t["id"] != ticket_id]
    _save_tickets(tickets)
    return {"ok": True}


# --- RECENT ACTIVITY API (parses DAILY_REVIEW.md) ---
@router.get("/api/recent-activity")
def api_recent_activity():
    review_file = Path(__file__).parent.parent.parent.parent / "DAILY_REVIEW.md"
    if not review_file.exists():
        return {"review_date": None, "changes": [], "test_results": None}

    try:
        text = review_file.read_text(encoding="utf-8")
    except Exception:
        return {"review_date": None, "changes": [], "test_results": None}

    # Parse the FIRST review block only (most recent)
    lines = text.split("\n")
    review_date = None
    changes = []
    test_results = None
    in_changes = False
    in_tests = False

    for line in lines:
        if line.startswith("# Review - ") and not review_date:
            review_date = line.replace("# Review - ", "").strip()
            continue
        if line.startswith("# Review - ") and review_date:
            break
        if "## Changes Made" in line:
            in_changes = True
            in_tests = False
            continue
        if "## Test Results" in line:
            in_tests = True
            in_changes = False
            continue
        if line.startswith("## "):
            in_changes = False
            in_tests = False
            continue
        stripped = line.strip()
        if in_changes and stripped.startswith("- "):
            changes.append(stripped[2:])
        if in_tests and stripped.startswith("- "):
            test_results = stripped[2:]

    return {
        "review_date": review_date,
        "changes": changes[:10],
        "test_results": test_results,
    }


# --- TICKETS CONTEXT FOR AMINA ---
@router.get("/api/tickets/context")
def api_tickets_context():
    """Returns a compact summary for the LLM brain to be aware of dev work."""
    tickets = _load_tickets()
    review_file = Path(__file__).parent.parent.parent.parent / "DAILY_REVIEW.md"

    open_tickets = [t for t in tickets if t["status"] in ("open", "in-progress")]
    ticket_lines = []
    for t in open_tickets[:5]:
        ticket_lines.append(f"[{t['priority'].upper()}] {t['title']} (status: {t['status']})")

    review_summary = ""
    if review_file.exists():
        try:
            text = review_file.read_text(encoding="utf-8")
            lines = text.split("\n")
            summary_lines = []
            in_changes = False
            for line in lines[:40]:
                if line.startswith("# Review - "):
                    summary_lines.append(line)
                    continue
                if "## Changes Made" in line:
                    in_changes = True
                    continue
                if line.startswith("## ") and in_changes:
                    break
                if in_changes and line.strip().startswith("- "):
                    summary_lines.append(line.strip())
            review_summary = "\n".join(summary_lines[:8])
        except Exception:
            pass

    context = ""
    if ticket_lines:
        context += "Open Dev Tickets:\n" + "\n".join(ticket_lines)
    if review_summary:
        context += "\n\nLast Automated Review:\n" + review_summary
    if not context:
        context = "No pending dev tickets or recent reviews."

    return {"context": context}
