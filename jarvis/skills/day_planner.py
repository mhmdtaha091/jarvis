"""
Day planning & proactive memory — plan days, set reminders, and feed knowledge
back into the Second Brain knowledge graph.

All free — uses local storage, SQLite, and the Second Brain API.
"""

import json
import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional


# =============================================================================
# DAY PLANNING
# =============================================================================

def plan_my_day(
    date: Optional[str] = None,
    tasks: Optional[str] = None,
) -> str:
    """Get a day plan or create one. If tasks provided, saves them as today's plan.
    If no tasks, retrieves the plan for the specified date.

    Args:
        date: Date in YYYY-MM-DD format (default: today)
        tasks: Tasks to plan, one per line. E.g. '09:00 Standup meeting\n10:00 Code review'

    Returns:
        Current day plan or confirmation.
    """
    from datetime import date as date_type

    if date:
        try:
            plan_date = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            return "Error: Date must be in YYYY-MM-DD format."
    else:
        plan_date = date_type.today()

    date_str = plan_date.isoformat()

    # Use jarvis data dir for storage
    from jarvis import get_data_dir
    plan_dir = get_data_dir() / "plans"
    plan_dir.mkdir(parents=True, exist_ok=True)
    plan_file = plan_dir / f"{date_str}.json"

    if tasks:
        # Save tasks
        task_list = []
        for line in tasks.strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            # Parse "HH:MM Task description" or just "Task description"
            if " " in line and ":" in line.split(" ")[0]:
                time_str, desc = line.split(" ", 1)
                task_list.append({"time": time_str, "task": desc.strip()})
            else:
                task_list.append({"time": "", "task": line})

        plan = {
            "date": date_str,
            "created": datetime.now().isoformat(),
            "tasks": task_list,
            "completed": [],
        }

        plan_file.write_text(json.dumps(plan, indent=2))

        lines = [f"Plan for {date_str}:", "=" * 40, ""]
        for i, t in enumerate(task_list, 1):
            time_prefix = f"[{t['time']}] " if t["time"] else ""
            lines.append(f"{i}. {time_prefix}{t['task']}")
        return "\n".join(lines)

    else:
        # Retrieve plan
        if not plan_file.exists():
            today = date_type.today().isoformat()
            if date_str == today:
                return f"No plan set for today ({date_str}). Tell me your tasks and I'll plan your day."
            return f"No plan found for {date_str}."

        plan = json.loads(plan_file.read_text())
        tasks = plan.get("tasks", [])
        completed = plan.get("completed", [])

        lines = [f"Plan for {date_str}:", "=" * 40, ""]
        for i, t in enumerate(tasks, 1):
            done = "✓" if t["task"] in completed else "○"
            time_prefix = f"[{t['time']}] " if t["time"] else ""
            lines.append(f"{done} {i}. {time_prefix}{t['task']}")

        if completed:
            lines.append(f"\nCompleted: {len(completed)}/{len(tasks)}")
        return "\n".join(lines)


def add_reminder(
    text: str,
    when: Optional[str] = None,
    priority: str = "normal",
) -> str:
    """Add a reminder that Jarvis will surface proactively.

    Reminders are checked every time you start a conversation. Jarvis will
    tell you about due reminders automatically.

    Args:
        text: What to remind about
        when: When to remind — 'YYYY-MM-DD HH:MM', '1h', 'tomorrow 9am', 'next monday'
        priority: 'low', 'normal', or 'high'

    Returns:
        Confirmation with reminder details.
    """
    if not text or not text.strip():
        return "Error: No reminder text provided."

    from jarvis import get_data_dir

    reminder_dir = get_data_dir() / "memory"
    reminder_dir.mkdir(parents=True, exist_ok=True)
    reminder_file = reminder_dir / "reminders.json"

    # Parse the 'when' field
    due_at = None
    if when:
        now = datetime.now()
        when_lower = when.strip().lower()

        if when_lower.endswith("h") and when_lower[:-1].isdigit():
            hours = int(when_lower[:-1])
            due_at = (now + timedelta(hours=hours)).isoformat()
        elif when_lower == "tomorrow 9am" or when_lower == "tomorrow 9 am":
            tomorrow = now + timedelta(days=1)
            due_at = tomorrow.replace(hour=9, minute=0, second=0).isoformat()
        elif when_lower == "tomorrow":
            tomorrow = now + timedelta(days=1)
            due_at = tomorrow.replace(hour=9, minute=0, second=0).isoformat()
        else:
            # Try parsing as datetime
            try:
                due_at = datetime.strptime(when.strip(), "%Y-%m-%d %H:%M").isoformat()
            except ValueError:
                try:
                    due_at = datetime.strptime(when.strip(), "%Y-%m-%d").isoformat()
                except ValueError:
                    # Store as-is for the LLM to interpret later
                    due_at = when.strip()

    # Load existing
    reminders = []
    if reminder_file.exists():
        try:
            reminders = json.loads(reminder_file.read_text())
        except json.JSONDecodeError:
            reminders = []

    reminder = {
        "id": len(reminders) + 1,
        "text": text.strip(),
        "priority": priority,
        "due_at": due_at,
        "created_at": datetime.now().isoformat(),
        "notified": False,
    }
    reminders.append(reminder)
    reminder_file.write_text(json.dumps(reminders, indent=2))

    due_str = f" (due: {due_at})" if due_at else ""
    return f"Reminder #{reminder['id']} saved: {text}{due_str} [{priority} priority]"


def get_reminders(include_done: bool = False) -> str:
    """Get all pending reminders. Jarvis checks these automatically.

    Args:
        include_done: Also show already-notified reminders

    Returns:
        List of reminders.
    """
    from jarvis import get_data_dir

    reminder_file = get_data_dir() / "memory" / "reminders.json"
    if not reminder_file.exists():
        return "No reminders set."

    try:
        reminders = json.loads(reminder_file.read_text())
    except json.JSONDecodeError:
        return "No reminders (file corrupted)."

    if not reminders:
        return "No reminders set."

    # Filter
    if not include_done:
        pending = [r for r in reminders if not r.get("notified", False)]
    else:
        pending = reminders

    if not pending:
        return "No pending reminders. All done!"

    # Sort by priority then date
    priority_order = {"high": 0, "normal": 1, "low": 2}
    pending.sort(key=lambda r: (priority_order.get(r.get("priority", "normal"), 1), r.get("due_at", "")))

    lines = ["Reminders:", "=" * 40, ""]
    for r in pending:
        icon = {"high": "!!", "normal": "•", "low": "·"}.get(r.get("priority", "normal"), "•")
        due = r.get("due_at", "")
        if due:
            try:
                dt = datetime.fromisoformat(due)
                due_str = dt.strftime("%a %d %b, %H:%M")
            except (ValueError, TypeError):
                due_str = str(due)
        else:
            due_str = "anytime"
        notified = " [DONE]" if r.get("notified") else ""
        lines.append(f"{icon} {r['text']} — {due_str}{notified}")

    return "\n".join(lines)


def complete_reminder(reminder_id: int) -> str:
    """Mark a reminder as done.

    Args:
        reminder_id: The reminder number (shown in get_reminders)

    Returns:
        Confirmation.
    """
    from jarvis import get_data_dir

    reminder_file = get_data_dir() / "memory" / "reminders.json"
    if not reminder_file.exists():
        return "No reminders to complete."

    try:
        reminders = json.loads(reminder_file.read_text())
    except json.JSONDecodeError:
        return "No reminders (file corrupted)."

    for r in reminders:
        if r["id"] == reminder_id:
            r["notified"] = True
            reminder_file.write_text(json.dumps(reminders, indent=2))
            return f"Completed: {r['text']}"

    return f"Reminder #{reminder_id} not found."


# =============================================================================
# BIDIRECTIONAL SECOND BRAIN — LEARN & STORE
# =============================================================================

def learn_fact(fact: str, category: str = "general", source: str = "") -> str:
    """Save a fact or piece of knowledge for Jarvis to remember permanently.

    This feeds INTO the Second Brain / knowledge system. Jarvis uses these facts
    in future conversations to personalize responses.

    Args:
        fact: The fact or information to remember
        category: Category like 'user_preference', 'project_note', 'contact', 'general'
        source: Where this fact came from (e.g., 'conversation', 'email', 'user said')

    Returns:
        Confirmation.
    """
    if not fact or not fact.strip():
        return "Error: No fact provided."

    from jarvis import get_data_dir

    memory_dir = get_data_dir() / "memory"
    memory_dir.mkdir(parents=True, exist_ok=True)

    # 1. Save to facts.md (Jarvis reads this on startup)
    facts_file = memory_dir / "facts.md"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    if not facts_file.exists():
        facts_file.write_text("# Learned Facts\n\n## Learned\n\n")

    content = facts_file.read_text()
    entry = f"- [{category}] {timestamp}: {fact.strip()}"
    if source:
        entry += f" (source: {source})"

    if "## Learned" in content:
        content = content.replace("## Learned", f"## Learned\n{entry}")
    else:
        content += f"\n## Learned\n{entry}"

    facts_file.write_text(content)

    # 2. Also try to index into Second Brain if server is running
    _index_to_second_brain(fact, category)

    return f"Learned: {fact[:100]}{'...' if len(fact) > 100 else ''} [{category}]"


def _index_to_second_brain(fact: str, category: str):
    """Try to push a fact into the Second Brain knowledge graph."""
    try:
        import httpx
        resp = httpx.post(
            "http://localhost:8420/api/notes",
            json={
                "title": fact[:80],
                "content": fact,
                "tags": [category, "jarvis-learned"],
                "project": "jarvis",
            },
            timeout=5.0,
        )
        # Silently ignore failures — Second Brain might not be running
    except Exception:
        pass


def recall_facts(query: str = "", category: str = "", limit: int = 15) -> str:
    """Recall facts Jarvis has learned about you and your projects.

    Args:
        query: Search term to filter facts (optional)
        category: Filter by category (optional)
        limit: Maximum facts to return

    Returns:
        Matching facts.
    """
    from jarvis import get_data_dir

    facts_file = get_data_dir() / "memory" / "facts.md"
    if not facts_file.exists():
        return "No facts learned yet. I'll remember things as we talk."

    content = facts_file.read_text()

    # Extract facts from the Learned section
    if "## Learned" in content:
        learned = content.split("## Learned", 1)[1]
    else:
        learned = content

    facts = []
    for line in learned.split("\n"):
        line = line.strip()
        if line.startswith("- ["):
            facts.append(line[2:])  # Strip the leading "- "

    if not facts:
        return "No facts learned yet."

    # Filter
    if query:
        query_lower = query.lower()
        facts = [f for f in facts if query_lower in f.lower()]
    if category:
        cat_prefix = f"[{category}]"
        facts = [f for f in facts if f.startswith(cat_prefix)]

    if not facts:
        return f"No facts matching '{query}'" + (f" in [{category}]" if category else "")

    facts = facts[-limit:]  # Most recent
    lines = [f"Learned facts ({len(facts)} shown):", "=" * 40, ""]
    for i, fact in enumerate(reversed(facts), 1):  # Reverse for newest first
        lines.append(f"{i}. {fact}")

    return "\n".join(lines)


# =============================================================================
# DAY SUMMARY
# =============================================================================

def get_day_summary(date: Optional[str] = None) -> str:
    """Get a summary of the day: plan status, reminders, and notes.

    Args:
        date: Date in YYYY-MM-DD format (default: today)

    Returns:
        Consolidated day summary.
    """
    from datetime import date as date_type

    if date:
        try:
            dt = datetime.strptime(date, "%Y-%m-%d").date()
        except ValueError:
            return "Error: Date must be YYYY-MM-DD."
    else:
        dt = date_type.today()

    date_str = dt.isoformat()
    today = date_type.today().isoformat()
    is_today = date_str == today

    lines = [f"Day Summary: {date_str} ({'Today' if is_today else dt.strftime('%A')})", "=" * 50, ""]

    # Plan
    plan_text = plan_my_day(date_str)
    lines.append(plan_text)
    lines.append("")

    # Reminders
    lines.append(get_reminders())
    lines.append("")

    # Email status (if configured)
    try:
        from jarvis.skills.email_tools import get_email_status
        status = get_email_status()
        if "Error" not in status and "not configured" not in status.lower():
            lines.append(status)
    except Exception:
        pass

    return "\n".join(lines)
