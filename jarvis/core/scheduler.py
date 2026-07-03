"""
Proactive scheduler for Jarvis — cron-style jobs running inside the FastAPI process.

Powers Phase 2 of the Jarvis reliability plan:
  - Morning briefing at configured time (default 08:00)
  - Hourly reminder check
  - Evening wrap-up

Uses a simple asyncio-based scheduler so we don't add a dependency.
For production use, consider APScheduler or Windows Task Scheduler.
"""

import asyncio
import logging
import os
from datetime import datetime, time, timedelta
from typing import Optional, Callable, Awaitable

logger = logging.getLogger(__name__)


class ProactiveScheduler:
    """Lightweight async scheduler for daily briefings and reminders.

    Runs inside the FastAPI event loop. Fires jobs at configured times
    and delivers results via registered notification channels.
    """

    def __init__(self):
        self._jobs: list[dict] = []
        self._running = False
        self._tasks: list[asyncio.Task] = []
        self._notifier: Optional[Callable[[str, str, str], Awaitable[bool]]] = None

        # Configurable from env vars
        self.morning_time = os.getenv("JARVIS_MORNING_BRIEFING_TIME", "08:00")
        self.evening_time = os.getenv("JARVIS_EVENING_WRAPUP_TIME", "21:00")
        self.weather_city = os.getenv("JARVIS_WEATHER_CITY", "Karachi")
        self.telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
        self.enabled = os.getenv("JARVIS_SCHEDULER_ENABLED", "false").lower() == "true"

    def set_notifier(self, notifier: Callable[[str, str, str], Awaitable[bool]]):
        """Set the notification callback for delivering briefings.

        Args:
            notifier: Async function(user_id, title, body) -> bool
        """
        self._notifier = notifier

    async def start(self):
        """Start the scheduler. Creates background tasks for each job."""
        if not self.enabled:
            logger.info("Scheduler disabled (set JARVIS_SCHEDULER_ENABLED=true to enable)")
            return

        if not self._notifier:
            logger.warning("Scheduler started but no notifier registered — briefings will be logged only")

        self._running = True
        logger.info(
            f"ProactiveScheduler started — morning={self.morning_time}, "
            f"evening={self.evening_time}, city={self.weather_city}"
        )

        # Launch background loops
        self._tasks.append(asyncio.create_task(self._morning_loop()))
        self._tasks.append(asyncio.create_task(self._hourly_loop()))
        self._tasks.append(asyncio.create_task(self._evening_loop()))

    async def stop(self):
        """Stop the scheduler and cancel all background tasks."""
        self._running = False
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        logger.info("ProactiveScheduler stopped")

    async def _morning_loop(self):
        """Check every 60s and fire morning briefing at configured time."""
        from jarvis.core.briefing import compose_morning_briefing

        last_fired_date = None

        while self._running:
            now = datetime.now()
            target_hour, target_min = map(int, self.morning_time.split(":"))

            # Fire if it's the target time and we haven't fired today
            if (now.hour == target_hour and now.minute == target_min
                    and last_fired_date != now.date()):
                last_fired_date = now.date()
                logger.info(f"Firing morning briefing for {now.date()}")

                try:
                    briefing = await compose_morning_briefing(city=self.weather_city, calendar_days=1)
                    await self._deliver("morning", "☀️ Morning Briefing", briefing)
                except Exception as e:
                    logger.exception(f"Morning briefing failed: {e}")

            # Reset the date guard if we've passed the target time without firing
            # (in case the process was down during the exact minute)
            if (now.hour > target_hour or (now.hour == target_hour and now.minute > target_min + 5)):
                if last_fired_date is None:
                    last_fired_date = now.date()
                    logger.info(f"Past morning briefing time, firing catch-up for {now.date()}")
                    try:
                        briefing = await compose_morning_briefing(city=self.weather_city, calendar_days=1)
                        await self._deliver("morning", "☀️ Morning Briefing (catch-up)", briefing)
                    except Exception as e:
                        logger.exception(f"Morning briefing catch-up failed: {e}")

            await asyncio.sleep(60)

    async def _hourly_loop(self):
        """Check reminders every hour and notify if actionable."""
        last_check = None

        while self._running:
            now = datetime.now()

            # Run at minute 7 of each hour (avoid :00/:30 contention)
            if now.minute == 7 and last_check != now.hour:
                last_check = now.hour

                try:
                    from jarvis.skills.day_planner import get_reminders
                    reminders = get_reminders()

                    # Only notify if there are actual reminders
                    if reminders and "No pending reminders" not in reminders:
                        # Check for reminders due within the next 2 hours
                        due_soon = _filter_due_soon(reminders, hours=2)
                        if due_soon:
                            msg = f"⏰ **Reminder Check**\n\nUpcoming in the next 2 hours:\n{due_soon}"
                            await self._deliver("reminder", "⏰ Upcoming Reminders", msg)
                except Exception as e:
                    logger.debug(f"Hourly reminder check failed: {e}")

            await asyncio.sleep(60)

    async def _evening_loop(self):
        """Fire evening wrap-up at configured time."""
        from jarvis.core.briefing import compose_evening_wrapup

        last_fired_date = None

        while self._running:
            now = datetime.now()
            target_hour, target_min = map(int, self.evening_time.split(":"))

            if (now.hour == target_hour and now.minute == target_min
                    and last_fired_date != now.date()):
                last_fired_date = now.date()
                logger.info(f"Firing evening wrap-up for {now.date()}")

                try:
                    wrapup = await compose_evening_wrapup()
                    await self._deliver("evening", "🌙 Evening Wrap-up", wrapup)
                except Exception as e:
                    logger.exception(f"Evening wrap-up failed: {e}")

            await asyncio.sleep(60)

    async def _deliver(self, job_type: str, title: str, body: str):
        """Deliver a briefing through the registered notifier or log it."""
        if self._notifier and self.telegram_chat_id:
            try:
                success = await self._notifier(self.telegram_chat_id, title, body)
                if success:
                    logger.info(f"Delivered {job_type} briefing to Telegram")
                else:
                    logger.warning(f"Failed to deliver {job_type} briefing")
            except Exception as e:
                logger.error(f"Delivery error for {job_type}: {e}")
        else:
            # Log-only mode
            logger.info(f"[{job_type.upper()}] {title}\n{body[:500]}")

    async def send_now(self, job_type: str = "morning"):
        """Manually trigger a briefing (useful for testing)."""
        from jarvis.core.briefing import compose_morning_briefing, compose_evening_wrapup

        if job_type == "morning":
            briefing = await compose_morning_briefing(city=self.weather_city, calendar_days=1)
            await self._deliver("morning", "☀️ Morning Briefing", briefing)
            return briefing
        elif job_type == "evening":
            wrapup = await compose_evening_wrapup()
            await self._deliver("evening", "🌙 Evening Wrap-up", wrapup)
            return wrapup
        else:
            return f"Unknown job type: {job_type}"


def _filter_due_soon(reminders_text: str, hours: int = 2) -> str:
    """Filter reminder text for items due within N hours. Best-effort string match."""
    lines = reminders_text.strip().split("\n")
    due_lines = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        # Keep lines that look like reminders (start with bullet/dash/number)
        if stripped.startswith(("-", "•", "*", "1.", "2.", "3.", "4.", "5.")):
            due_lines.append(stripped)
        elif any(word in stripped.lower() for word in ["today", "soon", "asap", "urgent", "overdue"]):
            due_lines.append(stripped)

    if not due_lines:
        # If no filtering worked, return first 5 lines
        due_lines = [l.strip() for l in lines[:5] if l.strip()]

    return "\n".join(due_lines[:10])


# Singleton
_scheduler: Optional[ProactiveScheduler] = None


def get_scheduler() -> ProactiveScheduler:
    """Get or create the singleton ProactiveScheduler."""
    global _scheduler
    if _scheduler is None:
        _scheduler = ProactiveScheduler()
    return _scheduler
