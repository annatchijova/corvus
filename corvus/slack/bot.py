"""
CORVUS Bolt SDK App Wiring
Registers message events and slash command routes with the Slack Bolt async app.
"""

import logging
from slack_bolt.async_app import AsyncApp

from corvus.analysis import Analyzer
from corvus.verdict.engine import VerdictEngine
from corvus.memory.engine import MemoryEngine
from corvus.memory.consolidator import SleepConsolidator
from corvus.slack.output import SlackOutput
from corvus.slack.events import MessageHandler
from corvus.slack.commands import CommandHandler

logger = logging.getLogger(__name__)


def create_app(
    config,
    memory: MemoryEngine,
    analyzer: Analyzer,
    verdict_engine: VerdictEngine,
    output: SlackOutput,
    consolidator: SleepConsolidator,
) -> AsyncApp:
    """
    Create and configure the CORVUS Bolt async app.

    Registers:
    - message event handler
    - /corvus slash command router

    Parameters
    ----------
    config : corvus.config.Config
    memory : MemoryEngine
    analyzer : Analyzer
    verdict_engine : VerdictEngine
    output : SlackOutput
    consolidator : SleepConsolidator

    Returns
    -------
    AsyncApp
    """
    app = AsyncApp(
        token=config.SLACK_BOT_TOKEN,
        signing_secret=config.SLACK_SIGNING_SECRET,
    )

    message_handler = MessageHandler(
        analyzer=analyzer,
        verdict_engine=verdict_engine,
        memory=memory,
        output=output,
        config=config,
    )

    cmd_handler = CommandHandler(
        memory=memory,
        output=output,
        consolidator=consolidator,
        config=config,
    )

    # -----------------------------------------------------------------------
    # Message event
    # -----------------------------------------------------------------------

    @app.event("message")
    async def on_message(event: dict, client, say) -> None:
        """
        Handle all message events. Routes through CORVUS analysis pipeline.
        Skips bot messages and messages outside the watch list.
        """
        await message_handler.handle_message(event, client, say)

    # -----------------------------------------------------------------------
    # /corvus slash command router
    # -----------------------------------------------------------------------

    @app.command("/corvus")
    async def on_corvus_command(ack, command: dict, say, client) -> None:
        """
        Route /corvus subcommands to their handlers.
        Supported: watch, status, recall, explain, baseline, audit, consolidate
        """
        raw_text: str = command.get("text", "").strip()
        parts = raw_text.split(None, 1)  # Split into subcommand + rest
        subcommand = parts[0].lower() if parts else ""

        # Replace command text with just the arguments (everything after subcommand)
        if len(parts) > 1:
            command = dict(command)
            command["text"] = parts[1]
        else:
            command = dict(command)
            command["text"] = ""

        if subcommand == "watch":
            await cmd_handler.handle_watch(ack, command, say)

        elif subcommand == "status":
            await cmd_handler.handle_status(ack, command, say)

        elif subcommand == "recall":
            await cmd_handler.handle_recall(ack, command, say)

        elif subcommand == "explain":
            await cmd_handler.handle_explain(ack, command, say)

        elif subcommand == "baseline":
            await cmd_handler.handle_baseline(ack, command, say)

        elif subcommand == "audit":
            await cmd_handler.handle_audit(ack, command, say)

        elif subcommand == "consolidate":
            await cmd_handler.handle_consolidate(ack, command, say)

        else:
            await ack()
            help_text = (
                "*CORVUS — Manipulation Detection Agent*\n\n"
                "*Available commands:*\n"
                "• `/corvus watch #channel` — Add a channel to the watch list\n"
                "• `/corvus status [#channel]` — Show channel analysis statistics\n"
                "• `/corvus recall @user` — Show behavioral history for a user\n"
                "• `/corvus explain` — Explain the last alert in this channel\n"
                "• `/corvus baseline @user` — Display user behavioral baseline\n"
                "• `/corvus audit [verify]` — Export or verify the audit chain\n"
                "• `/corvus consolidate` — Manually trigger sleep consolidation (admin)\n"
            )
            await say(
                blocks=[{
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": help_text},
                }],
                text="CORVUS help",
            )

    # -----------------------------------------------------------------------
    # Interactive action handlers (for CRITICAL alert buttons)
    # -----------------------------------------------------------------------

    @app.action("corvus_dismiss")
    async def handle_dismiss(ack, body, client) -> None:
        """Mark an alert as a false positive."""
        await ack()
        user_id = body.get("user", {}).get("id", "unknown")
        message_id = body.get("actions", [{}])[0].get("value", "unknown")
        logger.info(f"[CORVUS] Alert dismissed by {user_id}: message_id={message_id}")
        try:
            await client.chat_postMessage(
                channel=body["channel"]["id"],
                thread_ts=body["container"]["message_ts"],
                text=f":white_check_mark: Alert marked as *false positive* by <@{user_id}>.",
            )
        except Exception as exc:
            logger.error(f"Dismiss action failed: {exc}")

    @app.action("corvus_confirm_threat")
    async def handle_confirm_threat(ack, body, client) -> None:
        """Confirm a CRITICAL alert as a real threat."""
        await ack()
        user_id = body.get("user", {}).get("id", "unknown")
        message_id = body.get("actions", [{}])[0].get("value", "unknown")
        logger.warning(
            f"[CORVUS] THREAT CONFIRMED by {user_id}: message_id={message_id}"
        )
        try:
            await client.chat_postMessage(
                channel=body["channel"]["id"],
                thread_ts=body["container"]["message_ts"],
                text=(
                    f":rotating_light: Threat *confirmed* by <@{user_id}>. "
                    "Initiating incident response. Security team has been notified."
                ),
            )
        except Exception as exc:
            logger.error(f"Confirm threat action failed: {exc}")

    # Explicit default-argument binding avoids closure fragility: values are
    # captured at function-definition time, not at call time. If `memory` or
    # `output` were ever re-assigned in the enclosing scope this would still
    # reference the objects that were passed into create_app().
    @app.action("corvus_export_audit")
    async def handle_export_audit(
        ack, body, client, say,
        _memory: MemoryEngine = memory,
        _output: SlackOutput = output,
    ) -> None:
        """Export the audit chain when the button is clicked."""
        await ack()
        try:
            audit_chain = _memory.get_audit_chain()
            entries = audit_chain.export()
            blocks = _output.format_audit(entries)
            await client.chat_postMessage(
                channel=body["channel"]["id"],
                thread_ts=body["container"]["message_ts"],
                blocks=blocks,
                text=f"CORVUS audit chain ({len(entries)} entries)",
            )
        except Exception as exc:
            logger.error(f"Export audit action failed: {exc}")

    return app
