# CORVUS

![Tests](https://img.shields.io/badge/tests-90%20passed-brightgreen) ![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![License](https://img.shields.io/badge/license-Apache%202.0-blue) ![Hackathon](https://img.shields.io/badge/Slack%20Agent%20Builder%20Challenge-2026-blueviolet)

**Real-time communication intent analysis agent for Slack.**

CORVUS monitors Slack channels for manipulation, social engineering, and deceptive communication patterns. It uses six parallel theoretical frameworks and builds an adaptive per-user behavioral baseline — detecting deviation from *each person's own normal patterns*, not just absolute thresholds.

> Built for the [Slack Agent Builder Challenge](https://slackhack.devpost.com) · Track: New Slack Agent

---

## Architecture

```
SLACK EVENT (message)
        │
        ▼
┌─────────────────────────┐
│      INTAKE LAYER       │  normalize · extract user/channel/thread context
└───────────┬─────────────┘
            │
            ▼
┌─────────────────────────┐
│      MEMORY LAYER       │  SQLite WAL · Welford online baseline per user
│                         │  KDTree behavioral recall · nightly consolidation
│  baseline_context ──────┼──────────────────────────────────────┐
└───────────┬─────────────┘                                       │
            │                                                     │
            ▼                                                     │
┌───────────────────────────────────────────────────────────┐    │
│             ANALYSIS LAYER  (parallel, L1–L5)             │    │
│                                                           │    │
│  L1 · Grice           Maxim violations                   │    │
│       MANNER · QUANTITY · QUALITY · RELATION              │    │
│                                                           │    │
│  L2 · Carnegie        Influence patterns                  │    │
│     + Cialdini        6 principles: Reciprocity,          │    │
│                       Commitment, Social Proof,            │    │
│                       Authority, Liking, Scarcity          │    │
│                                                           │    │
│  L3 · Aristotle       Rhetorical imbalance                │    │
│                       Ethos / Pathos / Logos              │    │
│                                                           │    │
│  L4 · Berne           Transactional Analysis              │    │
│                       Ego states · ULTERIOR transactions  │    │
│                                                           │    │
│  L5 · Linguistics     SDA-NR · CLI · ROI (Fog) · Zipf    │    │
│                                                           │    │
│  L6 · Peirce          Abductive synthesis (after L1–L5)  ◄────┘
│                       Firstness / Secondness / Thirdness  │
│                       Miller limit 7 · oscillation det.   │
└───────────┬───────────────────────────────────────────────┘
            │  signals[]
            ▼
┌─────────────────────────┐
│      VERDICT ENGINE     │  fractions.Fraction arithmetic (zero floats)
│                         │  corroboration gate: ≥2 signals required
│                         │  baseline delta multiplier
│                         │  ┌──────────────────────────────────────┐
│                         │  │ score < 0.20  → SILENT  (memory only)│
│                         │  │ 0.20–0.45    → WATCH   (DM security) │
│                         │  │ 0.45–0.75    → ALERT   (thread reply)│
│                         │  │ ≥ 0.75       → CRITICAL (pin + bundle│
│                         │  └──────────────────────────────────────┘
└───────────┬─────────────┘
            │
    ┌───────┴──────────────────┐
    │                          │
    ▼                          ▼
[memory.store]         [slack output]
(always)               (level ≥ WATCH)
                       Block Kit formatters
                       SHA-256 audit bundle
```

---

## Theoretical Frameworks

| Layer | Framework | What it detects |
|-------|-----------|----------------|
| L1 | **Grice** (1975) | Violations of the cooperative principle: MANNER (ambiguity, fog), QUANTITY (padding, omission), QUALITY (internal contradiction), RELATION (tactical irrelevance) |
| L2 | **Carnegie** (1936) + **Cialdini** (1984) | Flattery, emotional urgency, lesser-evil framing, false familiarity, gradual escalation + Reciprocity, Commitment, Social Proof, Authority, Liking, Scarcity |
| L3 | **Aristotle** (Rhetoric) | Imbalance between Ethos (hollow credential claims), Pathos (emotional manipulation), and Logos (logical argument) |
| L4 | **Berne** (1964) | Ego state mismatches (Parent Critical/Nurturing, Adult, Child Adaptive/Rebellious) and ULTERIOR/CROSSED transactions |
| L5 | **Linguistic Forensics** | SDA-NR (noun/verb ratio deviation), CLI (cognitive load markers), ROI (Gunning Fog + obfuscation), GCI-Zipf (calculated error distribution) |
| L6 | **Peirce** (abduction) | Bounded abductive synthesis of L1–L5 signals; Firstness/Secondness/Thirdness; oscillation detection for contradictory evidence |

---

## Key Design Decisions

**Baseline-relative detection** — The corroboration gate and baseline delta multiplier mean a single suspicious signal from a user with 0 prior incidents hits harder than the same signal from someone who always writes in that style. The system learns *your organization*, not a generic ruleset.

**Zero floats in scoring** — All `Verdict.score` values are `fractions.Fraction`. Results are bit-for-bit reproducible across Python versions, auditable, and Daubert-admissible.

**Corroboration gate** — A minimum of 2 analysis layers must fire before any verdict above SILENT is issued. Single-signal hits are stored silently in memory (they contribute to baseline learning) but never generate alerts.

**Tamper-evident audit chain** — Every store, recall, and verdict appends a SHA-256 hash entry. The chain can be exported via `/corvus audit` for CISO review.

---

## Slack Commands

```
/corvus watch #channel      Enable monitoring on a channel
/corvus status              Current alert landscape (counts by level)
/corvus recall @user        Behavioral history for a user
/corvus explain             Explanation of the last alert
/corvus baseline @user      User's current baseline profile
/corvus audit               Export SHA-256 audit chain
/corvus consolidate         Trigger nightly consolidation manually (admin)
```

---

## Verdict Levels

| Level | Score | Action |
|-------|-------|--------|
| **SILENT** | < 0.20 | Memory update only. No Slack output. |
| **WATCH** | 0.20 – 0.45 | DM to `#security` channel with signal summary. |
| **ALERT** | 0.45 – 0.75 | Thread reply on the flagged message with full breakdown. |
| **CRITICAL** | ≥ 0.75 | Thread reply + post to `#corvus-alerts` + pin + sealed audit bundle. |

---

## Installation

```bash
git clone https://github.com/annatchijova/corvus.git
cd corvus
bash install.sh
```

`install.sh` creates a `.venv`, installs the package in editable mode with dev dependencies, and generates a `.env` template for your Slack credentials.

---

## Setup

### 1. Create the Slack app

Import `slack_manifest.yml` at [api.slack.com/apps](https://api.slack.com/apps) → **Create New App** → **From a manifest**.

Required scopes are pre-configured. Enable **Socket Mode** and generate an App-Level Token with `connections:write`.

### 2. Configure environment

```bash
cp .env.example .env
# Fill in SLACK_BOT_TOKEN, SLACK_APP_TOKEN, SLACK_SIGNING_SECRET
```

### 3. Run

**Local:**
```bash
pip install -e ".[dev]"
python main.py
```

**Docker:**
```bash
docker compose up
```

**Nightly consolidation (Docker):**
```bash
docker compose --profile consolidate up consolidator
```

---

## Tests

```bash
pip install -e ".[dev]"
pytest                          # all tests
pytest tests/test_analysis.py  # analysis layer only
pytest tests/test_verdict.py   # verdict engine only
pytest tests/test_memory.py    # memory + audit chain
pytest --cov=corvus --cov-report=term-missing  # with coverage
```

---

## Project Structure

```
corvus/
├── models.py               Shared dataclasses (Fraction-typed scores)
├── config.py               Environment config
├── analysis/
│   ├── l1_grice.py         Grice maxim detector
│   ├── l2_carnegie_cialdini.py  Influence pattern detector
│   ├── l3_aristotle.py     Rhetorical imbalance detector
│   ├── l4_berne.py         Transactional analysis detector
│   ├── l5_linguistics.py   Linguistic forensics detector
│   ├── l6_peirce.py        Abductive synthesis engine
│   └── __init__.py         Analyzer orchestrator (ThreadPoolExecutor)
├── memory/
│   ├── engine.py           SQLite WAL + Welford online baseline
│   ├── consolidator.py     Nightly batch recompute + 30-day pruning
│   └── audit.py            SHA-256 tamper-evident chain
├── verdict/
│   └── engine.py           Fraction scoring + verdict routing
└── slack/
    ├── bot.py              Bolt async app + command routing
    ├── events.py           Message event handler
    ├── commands.py         /corvus subcommand handlers
    └── output.py           Block Kit formatters
```

---

## License

Apache 2.0
