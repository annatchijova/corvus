"""
CORVUS Entry Point
Starts the CORVUS Slack agent using Bolt Socket Mode.
"""

import asyncio
import logging

from corvus.config import Config
from corvus.memory.engine import MemoryEngine
from corvus.memory.consolidator import SleepConsolidator
from corvus.analysis import Analyzer
from corvus.verdict.engine import VerdictEngine
from corvus.slack.output import SlackOutput
from corvus.slack.bot import create_app

try:
    from slack_bolt.adapter.socket_mode.async_handler import AsyncSocketModeHandler
except ImportError:
    raise ImportError(
        "slack-bolt is required. Install with: pip install slack-bolt>=1.18.0"
    )


async def main() -> None:
    """
    Initialize all CORVUS components and start the Slack Socket Mode handler.

    Boot sequence:
    1. Load config from environment
    2. Initialize SQLite memory (WAL mode)
    3. Set up analysis, verdict, and consolidation components
    4. Wire Slack Bolt app
    5. Start Socket Mode handler
    """
    config = Config()

    # Configure logging first so all components emit correctly
    logging.basicConfig(
        level=config.LOG_LEVEL,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    log = logging.getLogger(__name__)

    # P0 fix: fail-fast here, before any I/O, not inside Bolt's async startup
    config.validate_credentials()

    log.info("CORVUS initializing…")

    # Memory
    memory = MemoryEngine(config.CORVUS_DB_PATH)
    memory.initialize()
    log.info(f"Memory initialized at {config.CORVUS_DB_PATH}")

    # Components
    consolidator = SleepConsolidator(memory)
    analyzer = Analyzer()
    verdict_engine = VerdictEngine(config)
    output = SlackOutput()

    # Bolt app
    app = create_app(
        config=config,
        memory=memory,
        analyzer=analyzer,
        verdict_engine=verdict_engine,
        output=output,
        consolidator=consolidator,
    )

    # Socket Mode handler
    handler = AsyncSocketModeHandler(app, config.SLACK_APP_TOKEN)

    log.info(
        f"CORVUS starting — watching channels: "
        f"{config.CORVUS_WATCH_CHANNELS or 'all'}"
    )

    await handler.start_async()


if __name__ == "__main__":
    asyncio.run(main())
