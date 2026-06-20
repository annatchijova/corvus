"""
CORVUS Slash Command Handlers
All /corvus subcommands implemented here.
Commands: watch, status, recall, explain, baseline, audit, consolidate
"""

import logging
import re
from typing import Optional

from corvus.memory.engine import MemoryEngine
from corvus.memory.consolidator import SleepConsolidator
from corvus.slack.output import SlackOutput

logger = logging.getLogger(__name__)

# Admin user IDs allowed to run privileged commands (/corvus consolidate)
# Can be overridden via CORVUS_ADMIN_USERS environment variable
_ADMIN_COMMANDS = {"consolidate", "audit"}


def _parse_user_id(text: str) -> Optional[str]:
    """Extract a Slack user ID from @mention or raw ID format."""
    m = re.search(r"<@([A-Z0-9]+)(?:\|[^>]*)?>", text)
    if m:
        return m.group(1)
    # Try raw ID (e.g. U12345678)
    m = re.search(r"\b(U[A-Z0-9]{6,})\b", text)
    if m:
        return m.group(1)
    return None


def _parse_channel_id(text: str) -> Optional[str]:
    """Extract a Slack channel ID from #mention or raw ID format."""
    m = re.search(r"<#([A-Z0-9]+)(?:\|[^>]*)?>", text)
    if m:
        return m.group(1)
    # Try raw channel name (e.g. #general)
    m = re.search(r"#(\w+)", text)
    if m:
        return m.group(1)
    return None


class CommandHandler:
    """
    Routes /corvus slash command subcommands to their handlers.
    Usage: /corvus <subcommand> [args]
    """

    def __init__(
        self,
        memory: MemoryEngine,
        output: SlackOutput,
        consolidator: SleepConsolidator,
        config,
    ) -> None:
        self._memory = memory
        self._output = output
        self._consolidator = consolidator
        self._config = config

    # ------------------------------------------------------------------
    # /corvus watch #channel
    # ------------------------------------------------------------------

    async def handle_watch(self, ack, command: dict, say) -> None:
        """
        Add a channel to the CORVUS watch list.
        Usage: /corvus watch #channel-name
        """
        await ack()
        text: str = command.get("text", "").strip()
        channel_id = _parse_channel_id(text)

        if not channel_id:
            await say(
                blocks=[{
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": ":warning: Usage: `/corvus watch #channel-name`",
                    },
                }],
                text="Usage: /corvus watch #channel",
            )
            return

        # Add to in-memory watch list (runtime only; restart requires env var update)
        if channel_id not in self._config.CORVUS_WATCH_CHANNELS:
            self._config.CORVUS_WATCH_CHANNELS.append(channel_id)
            msg = (
                f":white_check_mark: CORVUS now watching <#{channel_id}>.\n"
                f"To persist across restarts, add `{channel_id}` to "
                f"`CORVUS_WATCH_CHANNELS` environment variable."
            )
        else:
            msg = f":information_source: CORVUS is already watching <#{channel_id}>."

        await say(
            blocks=[{
                "type": "section",
                "text": {"type": "mrkdwn", "text": msg},
            }],
            text=msg,
        )

    # ------------------------------------------------------------------
    # /corvus status
    # ------------------------------------------------------------------

    async def handle_status(self, ack, command: dict, say) -> None:
        """
        Show aggregate channel statistics.
        Usage: /corvus status [#channel]
        """
        await ack()
        text: str = command.get("text", "").strip()
        channel_id = _parse_channel_id(text) or command.get("channel_id", "")

        try:
            stats = self._memory.get_channel_stats(channel_id)
            blocks = self._output.format_status(stats)
            await say(blocks=blocks, text="CORVUS channel status")
        except Exception as exc:
            logger.error(f"handle_status failed: {exc}")
            await say(text=f":x: Error fetching status: {exc}")

    # ------------------------------------------------------------------
    # /corvus recall @user
    # ------------------------------------------------------------------

    async def handle_recall(self, ack, command: dict, say) -> None:
        """
        Show behavioral history for a specific user.
        Usage: /corvus recall @username
        """
        await ack()
        text: str = command.get("text", "").strip()
        user_id = _parse_user_id(text)

        if not user_id:
            await say(
                text="Usage: `/corvus recall @username`",
                blocks=[{
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": ":warning: Usage: `/corvus recall @username`"},
                }],
            )
            return

        try:
            history = self._memory.get_user_history(user_id, limit=20)
            blocks = self._output.format_recall(user_id, history)
            await say(blocks=blocks, text=f"CORVUS recall for <@{user_id}>")
        except Exception as exc:
            logger.error(f"handle_recall failed for {user_id}: {exc}")
            await say(text=f":x: Error fetching history for <@{user_id}>: {exc}")

    # ------------------------------------------------------------------
    # /corvus explain
    # ------------------------------------------------------------------

    async def handle_explain(self, ack, command: dict, say) -> None:
        """
        Show the rationale for the most recent CORVUS alert in this channel.
        Usage: /corvus explain
        """
        await ack()
        channel_id: str = command.get("channel_id", "")

        try:
            stats = self._memory.get_channel_stats(channel_id)
            highest_risk_user = stats.get("highest_risk_user")

            if not highest_risk_user:
                await say(text=":information_source: No alerts have been recorded in this channel yet.")
                return

            # Fetch recent history for highest-risk user as proxy for "last alert"
            history = self._memory.get_user_history(highest_risk_user, limit=1)
            if not history:
                await say(text=":information_source: No recent alert to explain.")
                return

            last = history[0]
            msg = (
                f":mag: *Last CORVUS alert in this channel:*\n"
                f"User: <@{highest_risk_user}>\n"
                f"Verdict: *{last['verdict_level']}*\n"
                f"Active signals: {last['active_signals']}\n"
                f"NV ratio: {last['nv_ratio']:.3f}\n"
                f"CLI stress: {last['cli_stress']}\n"
                f"Timestamp: {last['timestamp']}\n"
                f"Audit hash: `{last['audit_hash'][:32]}…`\n\n"
                f"Run `/corvus recall <@{highest_risk_user}>` for full history."
            )
            await say(
                blocks=[{"type": "section", "text": {"type": "mrkdwn", "text": msg}}],
                text=msg,
            )
        except Exception as exc:
            logger.error(f"handle_explain failed: {exc}")
            await say(text=f":x: Error: {exc}")

    # ------------------------------------------------------------------
    # /corvus baseline @user
    # ------------------------------------------------------------------

    async def handle_baseline(self, ack, command: dict, say) -> None:
        """
        Display the behavioral baseline profile for a user.
        Usage: /corvus baseline @username
        """
        await ack()
        text: str = command.get("text", "").strip()
        user_id = _parse_user_id(text)

        if not user_id:
            await say(
                text="Usage: `/corvus baseline @username`",
                blocks=[{
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": ":warning: Usage: `/corvus baseline @username`"},
                }],
            )
            return

        try:
            baseline = self._memory.get_user_baseline(user_id)
            blocks = self._output.format_baseline(user_id, baseline)
            await say(blocks=blocks, text=f"CORVUS baseline for <@{user_id}>")
        except Exception as exc:
            logger.error(f"handle_baseline failed for {user_id}: {exc}")
            await say(text=f":x: Error fetching baseline for <@{user_id}>: {exc}")

    # ------------------------------------------------------------------
    # /corvus audit
    # ------------------------------------------------------------------

    async def handle_audit(self, ack, command: dict, say) -> None:
        """
        Export the CORVUS audit chain.
        Usage: /corvus audit [verify]
        """
        await ack()
        text: str = command.get("text", "").strip().lower()
        invoker_id: str = command.get("user_id", "")

        try:
            audit_chain = self._memory.get_audit_chain()

            if "verify" in text:
                # Verify chain integrity
                ok, errors = audit_chain.verify()
                if ok:
                    await say(
                        text=":white_check_mark: Audit chain integrity verified — no tampering detected.",
                        blocks=[{
                            "type": "section",
                            "text": {
                                "type": "mrkdwn",
                                "text": ":white_check_mark: *Audit chain integrity verified.*\nAll hashes match. No tampering detected.",
                            },
                        }],
                    )
                else:
                    error_text = "\n".join(f"• {e}" for e in errors)
                    await say(
                        text=f":rotating_light: Audit chain integrity FAILED: {len(errors)} error(s)",
                        blocks=[{
                            "type": "section",
                            "text": {
                                "type": "mrkdwn",
                                "text": (
                                    f":rotating_light: *AUDIT CHAIN INTEGRITY FAILURE*\n"
                                    f"{len(errors)} error(s) detected:\n{error_text}"
                                ),
                            },
                        }],
                    )
            else:
                # Export entries
                entries = audit_chain.export()
                blocks = self._output.format_audit(entries)
                await say(blocks=blocks, text=f"CORVUS audit chain ({len(entries)} entries)")

        except Exception as exc:
            logger.error(f"handle_audit failed: {exc}")
            await say(text=f":x: Audit export failed: {exc}")

    # ------------------------------------------------------------------
    # /corvus consolidate
    # ------------------------------------------------------------------

    async def handle_consolidate(self, ack, command: dict, say) -> None:
        """
        Manually trigger sleep consolidation (admin only).
        Recomputes baselines for all users with > 50 messages and prunes old data.
        Usage: /corvus consolidate
        """
        await ack()
        invoker_id: str = command.get("user_id", "")

        # Check admin status via config (admin users stored as comma-separated env var)
        admin_users_raw = getattr(self._config, "CORVUS_ADMIN_USERS", "")
        admin_users = [u.strip() for u in admin_users_raw.split(",") if u.strip()] if admin_users_raw else []

        if admin_users and invoker_id not in admin_users:
            await say(
                text=":lock: Consolidation requires admin privileges.",
                blocks=[{
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": ":lock: *Access denied.* `/corvus consolidate` requires admin privileges.",
                    },
                }],
            )
            return

        await say(
            text=":night_with_stars: Starting CORVUS sleep consolidation…",
            blocks=[{
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": ":night_with_stars: Starting CORVUS sleep consolidation… this may take a moment.",
                },
            }],
        )

        try:
            summary = self._consolidator.consolidate()
            errors = summary.get("errors", [])
            error_text = "\n".join(f"• {e}" for e in errors) if errors else "None"
            result_msg = (
                f":white_check_mark: *Consolidation complete.*\n"
                f"• Users updated: {summary['users_updated']}\n"
                f"• Messages pruned: {summary['messages_pruned']}\n"
                f"• Errors: {len(errors)}"
            )
            if errors:
                result_msg += f"\n\n*Error details:*\n{error_text}"

            await say(
                text=f"Consolidation complete: {summary['users_updated']} users updated",
                blocks=[{
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": result_msg},
                }],
            )
        except Exception as exc:
            logger.error(f"handle_consolidate failed: {exc}")
            await say(text=f":x: Consolidation failed: {exc}")
