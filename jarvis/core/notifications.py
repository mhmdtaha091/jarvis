"""
Proactive notification system for Jarvis.

Allows Jarvis to push notifications to users via multiple channels
(desktop, Telegram) when long-running tasks complete or scheduled
events fire.

Usage:
    from jarvis.core.notifications import NotificationManager

    nm = NotificationManager()
    nm.register_channel("desktop", desktop_callback)
    nm.send(user_id, "Build finished", "The build completed successfully")
"""

import logging
from typing import Callable, Awaitable

logger = logging.getLogger(__name__)

# Callback signature: async (user_id: str, title: str, body: str) -> bool
NotificationCallback = Callable[[str, str, str], Awaitable[bool]]


class NotificationManager:
    """Singleton manager for sending notifications across registered channels."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._channels: dict[str, NotificationCallback] = {}
        return cls._instance

    def register_channel(self, name: str, callback: NotificationCallback) -> None:
        """Register a notification channel.

        Args:
            name: Channel name (e.g. 'telegram', 'desktop').
            callback: Async function(user_id, title, body) -> bool (True if sent).
        """
        self._channels[name] = callback
        logger.info(f"Notification channel '{name}' registered")

    def unregister_channel(self, name: str) -> None:
        """Remove a notification channel."""
        self._channels.pop(name, None)

    @property
    def channels(self) -> list[str]:
        """List registered channel names."""
        return list(self._channels.keys())

    async def send(self, user_id: str, title: str, body: str) -> dict[str, bool]:
        """Send a notification through all registered channels.

        Args:
            user_id: The target user identifier.
            title: Notification title.
            body: Notification body text.

        Returns:
            Dict mapping channel name to success status.
        """
        results = {}
        for name, callback in self._channels.items():
            try:
                results[name] = await callback(user_id, title, body)
            except Exception as e:
                logger.warning(f"Notification channel '{name}' failed: {e}")
                results[name] = False
        return results

    async def send_to_channel(self, channel: str, user_id: str, title: str, body: str) -> bool:
        """Send a notification through a specific channel only."""
        callback = self._channels.get(channel)
        if callback is None:
            return False
        try:
            return await callback(user_id, title, body)
        except Exception as e:
            logger.warning(f"Notification channel '{channel}' failed: {e}")
            return False
