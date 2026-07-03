"""
Calendar tools — Google Calendar and Apple Calendar integration.

Wraps the existing REST API logic from ui/app.py into LLM-callable tools.
Supports reading events, creating events, and checking connection status.
"""

import os
import asyncio
from datetime import datetime, timedelta
from typing import Optional


def _get_calendar_credentials() -> dict:
    """Get calendar credentials from credential store and env vars."""
    try:
        from jarvis.auth.credentials import get_credential
    except ImportError:
        get_credential = lambda ns, key: os.getenv(f"{ns}_{key}".upper())

    return {
        "google_access": get_credential("google_calendar", "access_token"),
        "google_refresh": get_credential("google_calendar", "refresh_token"),
        "google_client_id": get_credential("google_calendar", "client_id") or os.getenv("GOOGLE_CLIENT_ID"),
        "google_client_secret": get_credential("google_calendar", "client_secret") or os.getenv("GOOGLE_CLIENT_SECRET"),
        "apple_username": get_credential("apple_calendar", "username"),
        "apple_password": get_credential("apple_calendar", "app_password"),
    }


def _run_async(coro):
    """Run an async coroutine from a sync context."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import nest_asyncio
            nest_asyncio.apply()
            return loop.run_until_complete(coro)
        return asyncio.run(coro)
    except RuntimeError:
        return asyncio.run(coro)


def get_calendar_events(days: int = 7, source: str = "all") -> str:
    """Get calendar events for the next N days.

    Args:
        days: Number of days to look ahead (default: 7)
        source: Which calendar to query — 'google', 'apple', or 'all' (default)

    Returns:
        Formatted list of upcoming events, or an error message.
    """
    creds = _get_calendar_credentials()

    if not creds["google_access"] and not creds["google_refresh"] and not creds["apple_username"]:
        return (
            "No calendar connected. To connect Google Calendar:\n"
            "1. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in your .env\n"
            "2. Visit http://localhost:7777/api/calendar/auth/url in your browser\n"
            "3. Follow the OAuth flow to grant calendar access"
        )

    import httpx

    all_events = []

    # --- Google Calendar ---
    google_access = creds["google_access"]
    google_refresh = creds["google_refresh"]

    if (google_access or google_refresh) and source in ("all", "google"):
        access_token = google_access

        async def _refresh_token():
            nonlocal access_token
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    "https://oauth2.googleapis.com/token",
                    data={
                        "client_id": creds["google_client_id"],
                        "client_secret": creds["google_client_secret"],
                        "refresh_token": google_refresh,
                        "grant_type": "refresh_token",
                    },
                )
                if resp.status_code == 200:
                    tokens = resp.json()
                    access_token = tokens.get("access_token")
                    try:
                        from jarvis.auth.credentials import set_credential
                        set_credential("google_calendar", "access_token", access_token)
                    except ImportError:
                        pass
                    return True
            return False

        async def _fetch_google():
            nonlocal access_token
            now = datetime.utcnow()
            time_min = now.isoformat() + "Z"
            time_max = (now + timedelta(days=days)).isoformat() + "Z"

            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                    headers={"Authorization": f"Bearer {access_token}"},
                    params={
                        "timeMin": time_min,
                        "timeMax": time_max,
                        "singleEvents": "true",
                        "orderBy": "startTime",
                        "maxResults": 50,
                    },
                )

                if resp.status_code == 401 and google_refresh:
                    if await _refresh_token():
                        resp = await client.get(
                            "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                            headers={"Authorization": f"Bearer {access_token}"},
                            params={
                                "timeMin": time_min,
                                "timeMax": time_max,
                                "singleEvents": "true",
                                "orderBy": "startTime",
                                "maxResults": 50,
                            },
                        )

                if resp.status_code == 200:
                    data = resp.json()
                    for item in data.get("items", []):
                        start = item.get("start", {})
                        end = item.get("end", {})
                        all_events.append({
                            "id": item.get("id"),
                            "title": item.get("summary", "Untitled"),
                            "start": start.get("dateTime") or start.get("date"),
                            "end": end.get("dateTime") or end.get("date"),
                            "allDay": "date" in start,
                            "location": item.get("location"),
                            "description": item.get("description"),
                            "source": "google",
                        })

        try:
            _run_async(_fetch_google())
        except Exception as e:
            return f"Error fetching Google Calendar events: {str(e)}"

    # --- Apple Calendar ---
    if creds["apple_username"] and creds["apple_password"] and source in ("all", "apple"):
        try:
            apple_events = _run_async(_fetch_apple_calendar(days))
            if apple_events:
                all_events.extend(apple_events)
        except Exception as e:
            # Apple calendar is best-effort; don't fail the whole request
            pass

    # --- Format output ---
    if not all_events:
        today = datetime.now().strftime("%A, %B %d")
        return f"No upcoming events in the next {days} days (as of {today})."

    all_events.sort(key=lambda x: x.get("start", ""))

    lines = [f"Calendar — next {days} days:\n"]
    for ev in all_events:
        start = ev["start"]
        all_day = ev.get("allDay", False)

        if all_day:
            # Date-only format: "2026-07-04"
            try:
                dt = datetime.strptime(start[:10], "%Y-%m-%d")
                when = dt.strftime("%a %b %d") + " (all day)"
            except (ValueError, IndexError):
                when = start[:10] + " (all day)"
        else:
            # DateTime format: "2026-07-04T09:00:00" or "2026-07-04T09:00:00+05:00"
            try:
                # Strip timezone for parsing
                ts = start[:19] if len(start) >= 19 else start
                dt = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S")
                when = dt.strftime("%a %b %d, %I:%M %p")
            except (ValueError, IndexError):
                when = start

        title = ev.get("title", "Untitled")
        location = ev.get("location", "")
        loc_str = f" @ {location}" if location else ""
        source_tag = "" if ev.get("source") == "all" else f" [{ev.get('source', '')}]"
        lines.append(f"• {when}: **{title}**{loc_str}{source_tag}")

    return "\n".join(lines)


async def _fetch_apple_calendar(days: int) -> list:
    """Fetch events from Apple Calendar via CalDAV (placeholder).

    Apple Calendar CalDAV integration requires xml.etree + caldav library.
    For now, returns empty list — the hook is here for future implementation.
    """
    # TODO: Implement CalDAV fetch using credentials from get_credential("apple_calendar", ...)
    return []


def create_calendar_event(
    title: str,
    start: str,
    end: Optional[str] = None,
    all_day: bool = False,
    location: Optional[str] = None,
    description: Optional[str] = None,
) -> str:
    """Create a new calendar event on Google Calendar.

    Args:
        title: Event title/summary
        start: Start time in ISO format (e.g. '2026-07-04T09:00:00' or '2026-07-04')
        end: End time in ISO format (defaults to start + 1 hour)
        all_day: Whether this is an all-day event
        location: Optional event location
        description: Optional event description/notes

    Returns:
        Confirmation message or error.
    """
    creds = _get_calendar_credentials()
    access_token = creds["google_access"]

    if not access_token:
        return (
            "Not connected to Google Calendar. To connect:\n"
            "1. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in your .env\n"
            "2. Visit http://localhost:7777/api/calendar/auth/url\n"
            "3. Follow the OAuth flow"
        )

    import httpx

    # Build event body
    event_body = {
        "summary": title,
        "location": location,
        "description": description,
    }

    if all_day:
        event_body["start"] = {"date": start[:10]}
        event_body["end"] = {"date": (end or start)[:10]}
    else:
        event_body["start"] = {"dateTime": start, "timeZone": "UTC"}
        # Default to 1 hour if no end provided
        if not end:
            try:
                start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
                end_dt = start_dt + timedelta(hours=1)
                end = end_dt.isoformat()
            except (ValueError, AttributeError):
                end = start
        event_body["end"] = {"dateTime": end, "timeZone": "UTC"}

    async def _create():
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                },
                json=event_body,
            )
            return resp

    try:
        resp = _run_async(_create())
        if resp.status_code in (200, 201):
            event_data = resp.json()
            event_link = event_data.get("htmlLink", "")
            return f"✓ Event created: **{title}** on {start[:10]}" + (
                f"\nLink: {event_link}" if event_link else ""
            )
        elif resp.status_code == 401:
            return "Calendar authorization expired. Please reconnect at http://localhost:7777/api/calendar/auth/url"
        else:
            return f"Failed to create event: {resp.text[:200]}"
    except Exception as e:
        return f"Error creating calendar event: {str(e)}"


def get_calendar_status() -> str:
    """Check which calendars are connected and configured.

    Returns:
        Status message indicating connected calendars and setup instructions.
    """
    creds = _get_calendar_credentials()

    google_connected = bool(creds["google_access"] or creds["google_refresh"])
    google_configured = bool(creds["google_client_id"] and creds["google_client_secret"])
    apple_connected = bool(creds["apple_username"] and creds["apple_password"])

    lines = ["Calendar Status:\n"]

    if google_connected:
        lines.append("✓ Google Calendar: Connected")
    elif google_configured:
        lines.append("⚡ Google Calendar: Configured but not connected")
        lines.append("   Visit http://localhost:7777/api/calendar/auth/url to connect")
    else:
        lines.append("✗ Google Calendar: Not configured")
        lines.append("   Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env")

    if apple_connected:
        lines.append("✓ Apple Calendar: Connected (CalDAV)")
    elif creds["apple_username"]:
        lines.append("⚡ Apple Calendar: Username set but no app password")
    else:
        lines.append("✗ Apple Calendar: Not configured")

    return "\n".join(lines)
