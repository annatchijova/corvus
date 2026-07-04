"""
CORVUS Slack Message Event Handler
Processes incoming Slack messages and routes CORVUS verdicts
to the appropriate output channels.
"""

import hashlib
import logging
from collections import OrderedDict
from typing import Optional

from corvus.analysis import Analyzer
from corvus.verdict.engine import VerdictEngine
from corvus.verdict.bundle import seal_bundle
from corvus.memory.engine import MemoryEngine
from corvus.slack.output import SlackOutput
from corvus.models import VerdictLevel

logger = logging.getLogger(__name__)

# P0 fix: deduplication cache for Slack event retries.
# Slack retries failed events with the same event_id — cache last 512 IDs.
_EVENT_SEEN_CACHE: OrderedDict[str, bool] = OrderedDict()
_EVENT_CACHE_MAX = 512


def _is_duplicate_event(event_id: str) -> bool:
    """Return True if this event_id was already processed."""
    if event_id in _EVENT_SEEN_CACHE:
        return True
    _EVENT_SEEN_CACHE[event_id] = True
    if len(_EVENT_SEEN_CACHE) > _EVENT_CACHE_MAX:
        _EVENT_SEEN_CACHE.popitem(last=False)
    return False


class MessageHandler:
    """
    Handles Slack message events.
    Implements the full CORVUS pipeline:
      1. Filter (bots, unwatched channels)
      2. Fetch baseline + history
      3. Analyze (L1-L6)
      4. Compute verdict
      5. Store to memory
      6. Route output by verdict level
    """

    def __init__(
        self,
        analyzer: Analyzer,
        verdict_engine: VerdictEngine,
        memory: MemoryEngine,
        output: SlackOutput,
        config,
    ) -> None:
        self._analyzer = analyzer
        self._verdict_engine = verdict_engine
        self._memory = memory
        self._output = output
        self._config = config

    async def handle_message(self, event: dict, client, say) -> None:
        """
        Process a Slack message event through the full CORVUS pipeline.

        Parameters
        ----------
        event : dict
            Slack message event payload.
        client : slack_sdk.web.async_client.AsyncWebClient
            Slack Web API client.
        say : callable
            Bolt say() helper for replying in the current channel.
        """
        # -------------------------------------------------------------------
        # Step 1: Filter — skip bots and non-watched channels
        # -------------------------------------------------------------------
        # P0 fix: deduplicate Slack retry events
        event_id: str = event.get("event_id", "") or event.get("client_msg_id", "")
        if event_id and _is_duplicate_event(event_id):
            logger.debug(f"Skipping duplicate event {event_id}")
            return

        subtype = event.get("subtype", "")
        bot_id = event.get("bot_id")
        if bot_id or subtype in ("bot_message", "message_changed", "message_deleted"):
            return

        channel_id: str = event.get("channel", "")
        watched = self._config.CORVUS_WATCH_CHANNELS

        # P1 fix: compare channel_id (Slack ID like C123…) against watch list.
        # Config strips '#' from names; also match raw IDs.
        if watched and channel_id not in watched and channel_id.lstrip("C") not in watched:
            return

        user_id: str = event.get("user", "")
        # P2 fix: text can be None for attachment-only messages — guard explicitly
        raw_text = event.get("text")
        text: str = raw_text if isinstance(raw_text, str) else ""
        timestamp: str = event.get("ts", "")
        text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
        message_id: str = f"{channel_id}:{timestamp}:{text_hash}"

        if not user_id or not text.strip():
            return

        # -------------------------------------------------------------------
        # Step 2: Fetch user baseline and conversation history
        # -------------------------------------------------------------------
        try:
            user_baseline = self._memory.get_user_baseline(user_id)
        except Exception as exc:
            logger.error(f"Failed to fetch baseline for {user_id}: {exc}")
            user_baseline = {}

        conversation_history: list[str] = []
        try:
            history_result = await client.conversations_history(
                channel=channel_id,
                limit=11,  # Fetch 11, drop the current message
                latest=timestamp,
                inclusive=False,
            )
            conversation_history = [
                msg.get("text", "")
                for msg in reversed(history_result.get("messages", []))
                if msg.get("text")
            ][:10]
        except Exception as exc:
            logger.warning(f"Could not fetch conversation history for {channel_id}: {exc}")

        # -------------------------------------------------------------------
        # Step 3: Run analysis (L1-L6 via Analyzer)
        # -------------------------------------------------------------------
        try:
            result = self._analyzer.analyze(
                message_id=message_id,
                user_id=user_id,
                channel_id=channel_id,
                text=text,
                timestamp=timestamp,
                conversation_history=conversation_history,
                user_baseline=user_baseline,
            )
        except Exception as exc:
            logger.error(f"Analysis failed for message {message_id}: {exc}")
            return

        # -------------------------------------------------------------------
        # Step 4: Compute verdict
        # -------------------------------------------------------------------
        try:
            verdict = self._verdict_engine.compute(result)
        except Exception as exc:
            logger.error(f"Verdict computation failed for {message_id}: {exc}")
            return

        # -------------------------------------------------------------------
        # Step 5: Store to memory
        # -------------------------------------------------------------------
        try:
            self._memory.store_message(result, verdict)
        except Exception as exc:
            logger.error(f"Memory store failed for {message_id}: {exc}")
            # Continue — don't let storage failure block alerting

        # -------------------------------------------------------------------
        # Step 6: Route output by verdict level
        # -------------------------------------------------------------------
        if verdict.level == VerdictLevel.SILENT:
            # No output — baseline updated, nothing surfaced
            logger.debug(
                f"SILENT: user={user_id} channel={channel_id} "
                f"score={float(verdict.score):.3f}"
            )
            return

        if verdict.level == VerdictLevel.WATCH:
            # DM security channel with compact alert
            await self._send_watch_alert(client, result, verdict)

        elif verdict.level == VerdictLevel.ALERT:
            # Reply in thread with detailed breakdown
            await self._send_alert_reply(client, say, result, verdict, timestamp)
            # Also notify security channel
            await self._send_watch_alert(client, result, verdict)

        elif verdict.level == VerdictLevel.CRITICAL:
            # Reply in thread + post to alert channel + pin message
            await self._send_critical(client, say, result, verdict, timestamp, channel_id)

    # ------------------------------------------------------------------
    # Private routing methods
    # ------------------------------------------------------------------

    async def _send_watch_alert(self, client, result, verdict) -> None:
        """Send compact WATCH alert to the security channel."""
        security_channel = self._config.CORVUS_SECURITY_CHANNEL
        blocks = self._output.format_watch_alert(result, verdict)
        try:
            await client.chat_postMessage(
                channel=security_channel,
                blocks=blocks,
                text=f"[CORVUS WATCH] Elevated pattern from <@{result.user_id}>",
            )
        except Exception as exc:
            logger.error(f"Failed to post WATCH alert to {security_channel}: {exc}")

    async def _send_alert_reply(
        self, client, say, result, verdict, thread_ts: str
    ) -> None:
        """Reply in thread with detailed ALERT breakdown."""
        blocks = self._output.format_alert(result, verdict)
        try:
            await say(
                blocks=blocks,
                text=f"[CORVUS ALERT] Manipulation pattern detected from <@{result.user_id}>",
                thread_ts=thread_ts,
            )
        except Exception as exc:
            logger.error(f"Failed to post ALERT thread reply: {exc}")

    async def _send_critical(
        self, client, say, result, verdict, thread_ts: str, channel_id: str
    ) -> None:
        """Post CRITICAL alert in thread, alert channel, and pin the message."""
        # Seal the evidence bundle BEFORE rendering, so the alert shows the real
        # sealed path instead of the "pending sealing" placeholder. A sealing
        # failure must not block the alert — degrade to the placeholder.
        try:
            verdict.bundle_path = seal_bundle(
                result, verdict, self._config.CORVUS_BUNDLE_DIR
            )
            self._memory.append_audit(
                operation="verdict",
                user_id=result.user_id,
                channel_id=channel_id,
                payload_summary=(
                    f"CRITICAL bundle sealed message_id={result.message_id} "
                    f"path={verdict.bundle_path}"
                ),
            )
        except Exception as exc:
            logger.error(f"Failed to seal evidence bundle for {result.message_id}: {exc}")

        blocks = self._output.format_critical_alert(result, verdict)

        # 1. Thread reply
        try:
            await say(
                blocks=blocks,
                text=f"[CORVUS CRITICAL] High-confidence manipulation from <@{result.user_id}>",
                thread_ts=thread_ts,
            )
        except Exception as exc:
            logger.error(f"Failed to post CRITICAL thread reply: {exc}")

        # 2. Alert channel broadcast
        alert_channel = self._config.CORVUS_ALERT_CHANNEL
        try:
            await client.chat_postMessage(
                channel=alert_channel,
                blocks=blocks,
                text=(
                    f"[CORVUS CRITICAL] High-confidence manipulation detected from "
                    f"<@{result.user_id}> in <#{channel_id}>"
                ),
            )
        except Exception as exc:
            logger.error(f"Failed to post CRITICAL to alert channel {alert_channel}: {exc}")

        # 3. Pin the original message
        try:
            await client.pins_add(channel=channel_id, timestamp=thread_ts)
        except Exception as exc:
            logger.warning(f"Failed to pin message {thread_ts} in {channel_id}: {exc}")
