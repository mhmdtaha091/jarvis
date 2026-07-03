"""
Daily briefing composer — gathers data from all 5 daily job sources
and produces a formatted message for proactive delivery via Telegram.

Sources:
  1. Weather (get_weather)
  2. Calendar (get_calendar_events)
  3. Email (read_emails summary)
  4. Second Brain / Knowledge (recent facts, graph stats)
  5. Reminders / Tasks (get_reminders, get_day_summary)
"""

import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


async def compose_morning_briefing(
    city: str = "Karachi",
    calendar_days: int = 1,
    email_limit: int = 5,
) -> str:
    """Compose a morning briefing covering weather, calendar, email, and reminders.

    Designed to be called by the scheduler and sent via Telegram.
    Each section degrades gracefully if the data source is unavailable.

    Args:
        city: City for weather lookup
        calendar_days: Days of calendar to include (default: 1 = today only)
        email_limit: Max unread emails to list

    Returns:
        Markdown-formatted briefing string ready for Telegram.
    """
    now = datetime.now()
    date_str = now.strftime("%A, %B %d, %Y")
    greeting = _get_greeting(now.hour)

    sections = [f"☀️ **Good {greeting}!** — {date_str}\n"]

    # 1. Weather
    try:
        weather = await _get_weather_section(city)
        if weather:
            sections.append(weather)
    except Exception as e:
        logger.warning(f"Briefing: weather failed: {e}")

    # 2. Calendar
    try:
        calendar = await _get_calendar_section(calendar_days)
        if calendar:
            sections.append(calendar)
    except Exception as e:
        logger.warning(f"Briefing: calendar failed: {e}")

    # 3. Email
    try:
        email = await _get_email_section(email_limit)
        if email:
            sections.append(email)
    except Exception as e:
        logger.warning(f"Briefing: email failed: {e}")

    # 4. Reminders
    try:
        reminders = _get_reminders_section()
        if reminders:
            sections.append(reminders)
    except Exception as e:
        logger.warning(f"Briefing: reminders failed: {e}")

    # 5. Knowledge highlight (optional, light)
    try:
        knowledge = _get_knowledge_highlight()
        if knowledge:
            sections.append(knowledge)
    except Exception as e:
        logger.warning(f"Briefing: knowledge highlight failed: {e}")

    return "\n\n".join(sections)


async def compose_evening_wrapup() -> str:
    """Compose an evening wrap-up: what was done today, what's left.

    Returns:
        Markdown-formatted evening summary.
    """
    now = datetime.now()
    sections = [f"🌙 **Evening Wrap-up** — {now.strftime('%A, %B %d')}\n"]

    # Day summary from planner
    try:
        from jarvis.skills.day_planner import get_day_summary
        summary = get_day_summary()
        if summary and "no plan" not in summary.lower():
            sections.append(summary)
    except Exception as e:
        logger.warning(f"Evening wrap-up: day summary failed: {e}")

    # Pending reminders
    try:
        from jarvis.skills.day_planner import get_reminders
        reminders = get_reminders()
        if reminders and "No pending reminders" not in reminders:
            sections.append(f"📋 **Pending Reminders:**\n{reminders}")
    except Exception as e:
        logger.warning(f"Evening wrap-up: reminders failed: {e}")

    if len(sections) == 1:
        sections.append("No tasks or reminders tracked today. Enjoy your evening! 🎉")

    return "\n\n".join(sections)


def _get_greeting(hour: int) -> str:
    """Get time-appropriate greeting."""
    if 5 <= hour < 12:
        return "Morning"
    elif 12 <= hour < 17:
        return "Afternoon"
    else:
        return "Evening"


async def _get_weather_section(city: str) -> Optional[str]:
    """Get weather section for the briefing."""
    import subprocess
    import json

    try:
        # Use wttr.in for free weather (no API key needed)
        import urllib.request
        import urllib.parse

        encoded_city = urllib.parse.quote(city)
        url = f"https://wttr.in/{encoded_city}?format=j1"
        req = urllib.request.Request(url, headers={"User-Agent": "Jarvis"})

        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode())

        current = data.get("current_condition", [{}])[0]
        weather_desc = data.get("weather", [{}])[0]

        temp_c = current.get("temp_C", "?")
        feels_like = current.get("FeelsLikeC", "?")
        humidity = current.get("humidity", "?")
        wind = current.get("windspeedKmph", "?")
        desc = current.get("weatherDesc", [{}])[0].get("value", "?")

        # Today's high/low from forecast
        today = weather_desc
        high = today.get("maxtempC", "?")
        low = today.get("mintempC", "?")

        return (
            f"🌤 **Weather — {city}**\n"
            f"{temp_c}°C ({desc}), feels like {feels_like}°C\n"
            f"High {high}°C / Low {low}°C | Humidity {humidity}% | Wind {wind} km/h"
        )
    except Exception as e:
        logger.debug(f"Weather fetch failed: {e}")
        return None


async def _get_calendar_section(days: int) -> Optional[str]:
    """Get today's calendar events."""
    try:
        from jarvis.skills.calendar_tools import get_calendar_events
        result = get_calendar_events(days=days)

        if result and "not connected" not in result.lower():
            return f"📅 {result}"
    except Exception as e:
        logger.debug(f"Calendar fetch failed: {e}")
    return None


async def _get_email_section(limit: int) -> Optional[str]:
    """Get unread email summary."""
    try:
        from jarvis.skills.email_tools import get_email_status

        status = get_email_status()
        if not status or "not configured" in status.lower():
            return None

        # Parse the status to extract unread count
        import re
        unread_match = re.search(r'unread[:\s]*(\d+)', status, re.IGNORECASE)
        if unread_match:
            unread_count = int(unread_match.group(1))
            if unread_count > 0:
                return f"📧 **Email** — {unread_count} unread message{'s' if unread_count != 1 else ''}"

        # Fallback: just return the status
        return f"📧 **Email**\n{status[:200]}"
    except Exception as e:
        logger.debug(f"Email fetch failed: {e}")
    return None


def _get_reminders_section() -> Optional[str]:
    """Get pending reminders."""
    try:
        from jarvis.skills.day_planner import get_reminders
        reminders = get_reminders()
        if reminders and "No pending reminders" not in reminders:
            return f"📋 **Reminders**\n{reminders}"
    except Exception as e:
        logger.debug(f"Reminders fetch failed: {e}")
    return None


def _get_knowledge_highlight() -> Optional[str]:
    """Get a light knowledge highlight (recent facts or graph stats)."""
    try:
        from jarvis.skills.second_brain import get_second_brain_stats
        stats = get_second_brain_stats()
        if stats and "error" not in stats.lower():
            # Just include a trimmed version
            lines = stats.strip().split("\n")
            top_lines = [l for l in lines[:6] if l.strip()]
            if top_lines:
                return f"🧠 **Second Brain**\n" + "\n".join(top_lines)
    except Exception as e:
        logger.debug(f"Knowledge highlight failed: {e}")
    return None
