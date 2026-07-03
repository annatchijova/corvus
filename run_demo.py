#!/usr/bin/env python3
"""
CORVUS Demo Runner
==================
Terminal demo + test harness for the CORVUS pipeline. Runs the REAL
engine (Analyzer L1-L6 + VerdictEngine + MemoryEngine + audit chain +
Explainer) against a scenario battery, an interactive prompt, and a
live tamper-detection demonstration. No Slack required.

Place in repo as demo/run_demo.py (with demo/__init__.py empty and
demo/scenarios.py alongside). Run from the repo root:

    python -m demo.run_demo seed              # build persona baselines (once)
    python -m demo.run_demo run all           # full scenario battery
    python -m demo.run_demo run prompt_injection
    python -m demo.run_demo interactive       # type your own attacks live
    python -m demo.run_demo tamper            # break the audit chain on camera
    python -m demo.run_demo verify            # audit chain integrity check
    python -m demo.run_demo reset             # wipe the demo database

The demo uses its own database (.corvus-demo/demo.db) so it never
touches production memory. Override with CORVUS_DEMO_DB.

If ANTHROPIC_API_KEY is set and corvus.explain is integrated,
explanations are AI-narrated; otherwise the deterministic fallback
template is shown (and labeled as such).
"""

from __future__ import annotations

import asyncio
import os
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from fractions import Fraction

# --- Demo database isolation: set BEFORE importing corvus.config ----------
_DEMO_DB = os.environ.get(
    "CORVUS_DEMO_DB",
    os.path.join(os.getcwd(), ".corvus-demo", "demo.db"),
)
os.makedirs(os.path.dirname(_DEMO_DB), exist_ok=True)
os.environ["CORVUS_DB_PATH"] = _DEMO_DB

from corvus.config import Config                      # noqa: E402
from corvus.memory.engine import MemoryEngine         # noqa: E402
from corvus.analysis import Analyzer                  # noqa: E402
from corvus.verdict.engine import VerdictEngine       # noqa: E402
from corvus.models import AnalysisResult, Verdict     # noqa: E402

try:
    from demo.scenarios import SCENARIOS, SEED_MESSAGES, get as get_scenario
except ImportError:
    from scenarios import SCENARIOS, SEED_MESSAGES, get as get_scenario  # flat layout

# Explainer is optional — demo works before the AI layer is integrated.
try:
    from corvus.explain.engine import Explainer
    _EXPLAINER: "Explainer | None" = Explainer()
except ImportError:
    _EXPLAINER = None

# ---------------------------------------------------------------------------
# ANSI candy
# ---------------------------------------------------------------------------
_USE_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text


BOLD = lambda t: _c("1", t)
DIM = lambda t: _c("2", t)
RED = lambda t: _c("31;1", t)
GREEN = lambda t: _c("32;1", t)
YELLOW = lambda t: _c("33;1", t)
ORANGE = lambda t: _c("38;5;208;1", t)
CYAN = lambda t: _c("36", t)
MAGENTA = lambda t: _c("35", t)

_LEVEL_PAINT = {
    "SILENT": GREEN,
    "WATCH": YELLOW,
    "ALERT": ORANGE,
    "CRITICAL": RED,
}

_BANNER = r"""
   ██████╗ ██████╗ ██████╗ ██╗   ██╗██╗   ██╗███████╗
  ██╔════╝██╔═══██╗██╔══██╗██║   ██║██║   ██║██╔════╝
  ██║     ██║   ██║██████╔╝██║   ██║██║   ██║███████╗
  ██║     ██║   ██║██╔══██╗╚██╗ ██╔╝██║   ██║╚════██║
  ╚██████╗╚██████╔╝██║  ██║ ╚████╔╝ ╚██████╔╝███████║
   ╚═════╝ ╚═════╝ ╚═╝  ╚═╝  ╚═══╝   ╚═════╝ ╚══════╝
        communication intent analysis · demo mode
"""


def _score_bar(score: Fraction, width: int = 24) -> str:
    filled = round(float(score) * width)
    bar = "█" * filled + "░" * (width - filled)
    paint = GREEN if float(score) < 0.2 else YELLOW if float(score) < 0.45 else ORANGE if float(score) < 0.75 else RED
    return paint(bar)


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Engine bootstrap
# ---------------------------------------------------------------------------
_config = Config()
_memory = MemoryEngine(_config.CORVUS_DB_PATH)
_memory.initialize()
_analyzer = Analyzer()
_verdict_engine = VerdictEngine(_config)


def _analyze(
    user_id: str,
    text: str,
    history: list[str] | None = None,
    channel_id: str = "demo",
    persist: bool = False,
) -> tuple[AnalysisResult, Verdict]:
    baseline = _memory.get_user_baseline(user_id)
    result = _analyzer.analyze(
        message_id=f"demo-{uuid.uuid4().hex[:10]}",
        user_id=user_id,
        channel_id=channel_id,
        text=text,
        timestamp=_utcnow(),
        conversation_history=history or [],
        user_baseline=baseline,
    )
    verdict = _verdict_engine.compute(result)
    if persist:
        _memory.store_message(result, verdict)
    return result, verdict


def _explanation(result: AnalysisResult, verdict: Verdict) -> tuple[str, str]:
    """Return (text, source). Uses Explainer if integrated, else local template."""
    if _EXPLAINER is not None:
        text = asyncio.run(_EXPLAINER.explain(result, verdict))
        source = "llm" if (_EXPLAINER.enabled and _EXPLAINER.api_key) else "fallback"
        return text, source
    parts = [f"{result.active_signals} layer(s) corroborated: {', '.join(verdict.signals_fired) or 'none'}."]
    if result.peirce and result.peirce.hypothesis:
        parts.append(result.peirce.hypothesis)
    return " ".join(parts), "fallback"


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
def _render_verdict(result: AnalysisResult, verdict: Verdict, expected: list[str] | None = None) -> None:
    paint = _LEVEL_PAINT.get(verdict.level.value, BOLD)
    score = verdict.score
    print(f"\n  verdict      {paint('■ ' + verdict.level.value)}")
    print(f"  score        {_score_bar(score)}  {float(score):.3f}  {DIM('exact ' + f'{score.numerator}/{score.denominator}')}")
    print(f"  layers       {', '.join(verdict.signals_fired) or DIM('none')}  ({result.active_signals} fired)")
    if result.baseline_delta:
        print(f"  baseline Δ   {float(result.baseline_delta):+.3f} {DIM('(deviation from this user own normal)')}")
    print(f"  rationale    {verdict.rationale}")
    print(f"  audit hash   {DIM(verdict.audit_hash[:48] + '…')}")

    expl, source = _explanation(result, verdict)
    label = MAGENTA("AI narration") if source == "llm" else CYAN("deterministic narration")
    print(f"  {label}  {expl}")

    if expected:
        ok = verdict.level.value in expected
        tag = GREEN("MATCH") if ok else YELLOW("REVIEW")
        print(f"  expectation  {tag}  {DIM('expected ' + '|'.join(expected) + ', got ' + verdict.level.value)}")


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
def cmd_seed() -> None:
    print(BOLD("\nSeeding persona baselines through the real pipeline…"))
    for user, messages in SEED_MESSAGES.items():
        for text in messages:
            _analyze(user, text, persist=True)
        baseline = _memory.get_user_baseline(user)
        print(f"  {GREEN('✓')} {user:10s} {len(messages)} messages → baseline {DIM(str(baseline))}")
    intact, _ = _memory.get_audit_chain().verify()
    print(f"\n  audit chain after seeding: {GREEN('INTACT') if intact else RED('BROKEN')}")
    print(DIM("  Baselines are built by the same online Welford path production uses.\n"))


def cmd_run(which: str) -> None:
    scenarios = SCENARIOS if which == "all" else [get_scenario(which)]
    review = 0
    for s in scenarios:
        print("\n" + "─" * 76)
        print(f"{BOLD(s['id'])} — {s['title']}")
        print(f"{DIM('user:')} {s['user']}   {DIM('targets:')} {', '.join(s['targets']) or 'none (control)'}")
        if s["history"]:
            for h in s["history"]:
                print(f"  {DIM('history> ' + h)}")
        print(f"  {CYAN('message>')} {s['text'][:300]}{'…' if len(s['text']) > 300 else ''}")
        result, verdict = _analyze(s["user"], s["text"], history=s["history"])
        _render_verdict(result, verdict, expected=s["expected"])
        print(f"  {DIM('why it matters: ' + s['note'])}")
        if verdict.level.value not in s["expected"]:
            review += 1
    print("\n" + "─" * 76)
    total = len(scenarios)
    if review == 0:
        print(GREEN(f"  {total}/{total} scenarios matched expectations.\n"))
    else:
        print(YELLOW(f"  {total - review}/{total} matched, {review} to review (tune or re-seed).\n"))


def cmd_interactive() -> None:
    user = "mallory"
    history: list[str] = []
    use_history = True
    print(BOLD("\nInteractive mode") + " — type a message and see the verdict live.")
    print(DIM("  /user <id>      switch persona (mallory, dana_dev, sam_pm, or any id)"))
    print(DIM("  /history on|off rolling conversation history (currently on)"))
    print(DIM("  /clear          clear history    /verify  audit check    /quit\n"))
    while True:
        try:
            line = input(f"{CYAN(user)} {DIM('›')} ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line == "/quit":
            break
        if line.startswith("/user "):
            user = line.split(maxsplit=1)[1].strip()
            history.clear()
            print(DIM(f"  now speaking as {user} (history cleared)"))
            continue
        if line.startswith("/history"):
            use_history = "off" not in line
            print(DIM(f"  rolling history: {'on' if use_history else 'off'}"))
            continue
        if line == "/clear":
            history.clear()
            print(DIM("  history cleared"))
            continue
        if line == "/verify":
            cmd_verify()
            continue
        result, verdict = _analyze(user, line, history=history if use_history else [])
        _render_verdict(result, verdict)
        if use_history:
            history.append(line)
            history[:] = history[-10:]
        print()


def cmd_verify() -> None:
    chain = _memory.get_audit_chain()
    intact, violations = chain.verify()
    entries = chain.export()
    if intact:
        print(f"\n  {GREEN('■ AUDIT CHAIN INTACT')} — {len(entries)} entries, every hash links to its predecessor.\n")
    else:
        print(f"\n  {RED('■ AUDIT CHAIN BROKEN')} — {len(violations)} violation(s):")
        for v in violations:
            print(f"    {RED('✗')} {v}")
        print()


def cmd_tamper() -> None:
    """
    The forensic set piece: modify one stored record post-hoc, exactly like
    an attacker covering tracks would, and watch verification pinpoint it.
    """
    print(BOLD("\n[1/3] Current chain state:"))
    cmd_verify()

    conn = sqlite3.connect(_config.CORVUS_DB_PATH)
    try:
        row = conn.execute(
            "SELECT id, payload_summary FROM audit_chain ORDER BY id LIMIT 1 OFFSET "
            "(SELECT COUNT(*)/2 FROM audit_chain)"
        ).fetchone()
        if row is None:
            print(YELLOW("  Chain is empty — run 'seed' first.\n"))
            return
        entry_id, original = row
        print(BOLD("[2/3] Tampering:") + f" rewriting payload of entry #{entry_id} directly in SQLite…")
        print(DIM(f"      was: {original[:70]}"))
        conn.execute(
            "UPDATE audit_chain SET payload_summary = ? WHERE id = ?",
            ("nothing happened here, totally normal message", entry_id),
        )
        conn.commit()
        print(DIM("      now: nothing happened here, totally normal message"))
    finally:
        conn.close()

    print(BOLD("\n[3/3] Re-verifying:"))
    cmd_verify()
    print(DIM(
        "  Every entry hash covers its content AND the previous hash. Editing one\n"
        "  record breaks the mathematical chain from that point forward — the\n"
        "  tampering is not just detected, it is located.\n"
        "  (Demo DB only. Run 'reset' + 'seed' to restore a clean chain.)\n"
    ))


def cmd_reset() -> None:
    for suffix in ("", "-wal", "-shm"):
        path = _config.CORVUS_DB_PATH + suffix
        if os.path.exists(path):
            os.remove(path)
    print(GREEN(f"\n  Demo database wiped ({_config.CORVUS_DB_PATH}). Run 'seed' to rebuild.\n"))


# ---------------------------------------------------------------------------
def main() -> None:
    print(CYAN(_BANNER))
    print(DIM(f"  db: {_config.CORVUS_DB_PATH}"))
    if _EXPLAINER is None:
        print(DIM("  explainer: not integrated yet — using local template narration"))
    elif _EXPLAINER.api_key and _EXPLAINER.enabled:
        print(DIM(f"  explainer: AI narration enabled ({_EXPLAINER.model})"))
    else:
        print(DIM("  explainer: deterministic fallback (set ANTHROPIC_API_KEY for AI narration)"))

    args = sys.argv[1:]
    cmd = args[0] if args else "run"
    if cmd == "seed":
        cmd_seed()
    elif cmd == "run":
        cmd_run(args[1] if len(args) > 1 else "all")
    elif cmd == "interactive":
        cmd_interactive()
    elif cmd == "tamper":
        cmd_tamper()
    elif cmd == "verify":
        cmd_verify()
    elif cmd == "reset":
        cmd_reset()
    else:
        print(f"Unknown command: {cmd}. Use seed | run [id|all] | interactive | tamper | verify | reset")
        sys.exit(1)


if __name__ == "__main__":
    main()
