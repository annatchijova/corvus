import os
import logging
from fractions import Fraction


class Config:
    """
    CORVUS runtime configuration.
    All values sourced from environment variables with sensible defaults.
    Fails fast on missing required credentials (P0 fix: fail-fast, not fail-late).
    """

    # --- Verdict thresholds (class-level constants — never override) ---
    WATCH_THRESHOLD: Fraction = Fraction(1, 5)     # 0.20
    ALERT_THRESHOLD: Fraction = Fraction(9, 20)    # 0.45
    CRITICAL_THRESHOLD: Fraction = Fraction(3, 4)  # 0.75

    def __init__(self) -> None:
        # Re-read env at instantiation so Config() picks up dotenv loads.
        self.SLACK_BOT_TOKEN: str = os.environ.get("SLACK_BOT_TOKEN", "")
        self.SLACK_APP_TOKEN: str = os.environ.get("SLACK_APP_TOKEN", "")
        self.SLACK_SIGNING_SECRET: str = os.environ.get("SLACK_SIGNING_SECRET", "")

        # --- Storage ---
        self.CORVUS_DB_PATH: str = os.environ.get(
            "CORVUS_DB_PATH",
            os.path.join(os.path.expanduser("~"), ".corvus", "memory.db"),
        )

        # Where CRITICAL evidence bundles are sealed and written.
        self.CORVUS_BUNDLE_DIR: str = os.environ.get(
            "CORVUS_BUNDLE_DIR",
            os.path.join(os.path.expanduser("~"), ".corvus", "bundles"),
        )

        # --- Channel routing ---
        self.CORVUS_ALERT_CHANNEL: str = os.environ.get(
            "CORVUS_ALERT_CHANNEL", "#corvus-alerts"
        )
        self.CORVUS_SECURITY_CHANNEL: str = os.environ.get(
            "CORVUS_SECURITY_CHANNEL", "#security"
        )

        # P1 fix: accept both IDs (C123…) and names (#general) in watch list.
        # At event time, channel_id (Slack ID) is normalized; names are resolved
        # by the bot at startup via conversations.list if needed.
        # Here we strip leading '#' so comparisons work for both formats.
        watch_raw = os.environ.get("CORVUS_WATCH_CHANNELS", "")
        self.CORVUS_WATCH_CHANNELS: list[str] = (
            [ch.strip().lstrip("#") for ch in watch_raw.split(",") if ch.strip()]
            if watch_raw
            else []
        )

        # --- Analysis tuning ---
        self.CORROBORATION_THRESHOLD: int = int(
            os.environ.get("CORROBORATION_THRESHOLD", "2")
        )

        # --- Logging ---
        self.LOG_LEVEL: int = getattr(
            logging,
            os.environ.get("LOG_LEVEL", "INFO").upper(),
            logging.INFO,
        )

    def validate_credentials(self) -> None:
        """
        Fail-fast on missing or malformed Slack credentials.
        Call from main.py BEFORE starting Bolt — not in __init__ — so unit
        tests can instantiate Config() without real Slack tokens.
        """
        missing = [
            name for name, val in [
                ("SLACK_BOT_TOKEN", self.SLACK_BOT_TOKEN),
                ("SLACK_APP_TOKEN", self.SLACK_APP_TOKEN),
                ("SLACK_SIGNING_SECRET", self.SLACK_SIGNING_SECRET),
            ]
            if not val
        ]
        if missing:
            raise ValueError(
                f"CORVUS cannot start — missing required environment variables: "
                f"{', '.join(missing)}. Copy .env.example to .env and fill them in."
            )

        # P1 fix: validate token prefixes to catch copy-paste errors early.
        # A token with the wrong prefix (or extra whitespace) fails at Slack API
        # call time with a cryptic 'invalid_auth' error.
        if not self.SLACK_BOT_TOKEN.startswith("xoxb-"):
            raise ValueError(
                "SLACK_BOT_TOKEN must start with 'xoxb-'. "
                "Check you copied the Bot User OAuth Token, not another token type."
            )
        if not self.SLACK_APP_TOKEN.startswith("xapp-"):
            raise ValueError(
                "SLACK_APP_TOKEN must start with 'xapp-'. "
                "Check you created an App-Level Token with connections:write scope."
            )
