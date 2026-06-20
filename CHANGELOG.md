# CORVUS — Changelog

All notable changes to this project are documented here.
Audit rounds are numbered from the first external review.

---

## [0.1.0] — 2026-06-19

Initial implementation of CORVUS, built from scratch for the
Slack Agent Builder Challenge. Six parallel analysis layers,
adaptive per-user behavioral baselines, and a tamper-evident
SHA-256 audit chain.

### Architecture

- **L1 · Grice** — Cooperative Principle maxim detector (MANNER, QUANTITY, QUALITY, RELATION)
- **L2 · Carnegie + Cialdini** — Social influence and manipulation pattern detector
- **L3 · Aristotle** — Rhetorical imbalance detector (Ethos / Pathos / Logos)
- **L4 · Berne** — Transactional Analysis ego-state and transaction classifier
- **L5 · Linguistics** — Forensic linguistics (SDA-NR, CLI, ROI/Fog, GCI-Zipf)
- **L6 · Peirce** — Bounded abductive synthesis of L1–L5 signals (Miller limit 7)
- **Memory** — SQLite WAL + Welford online baseline per user + nightly consolidation
- **Verdict** — `fractions.Fraction` arithmetic throughout; corroboration gate (≥2 signals)
- **Slack** — Bolt async app, Block Kit formatters, SHA-256 audit chain

---

## Audit Round 1 — P0/P1 Hardening

External audit identified 7 P0 and 24 P1 issues. Fixed:

- **Config** — `validate_credentials()` separated from `__init__`; token prefix checks (`xoxb-`, `xapp-`); watch-channel list strips leading `#` for ID/name normalization
- **L2** — AUTHORITY patterns generalized (`\bas the .{0,20}manager\b`); LIKING detection moved to intra-message (rapport + request in same message, not cross-user history); gradual escalation switched from char count to **word count** to prevent URL inflation
- **L3** — Hollow ethos signal added: credential claims with zero logical backing now fire independently
- **L4** — `PARENT_CRITICAL` and `CHILD_ADAPTIVE` emit standalone signal at `Fraction(1,5)` without requiring conversation history
- **L5** — `word_count >= 10` guard before SDA-NR z-score; warm-up period (`message_count < 10` → z-score = 0); `info_density` requires `word_count >= 15`; Zipf replaced with typo-pattern detection
- **L6** — Signal extraction by `isinstance()` instead of list position (fixed InfluenceSignal being assigned to `grice` slot)
- **Memory / Engine** — `get_last_verdict()` method added; `store_message()` atomicity fixed (single `conn.commit()` covers message + baseline + audit); `audit.append()` no longer auto-commits
- **Memory / Consolidator** — Off-by-one fixed: DELETE subquery uses consistent `>` threshold; pruning scoped to users with sufficient history only
- **Verdict** — Misleading comment fixed; weights documented as intentionally > 100%
- **Slack / Output** — `_escape_user_text()` added; applied to evidence strings in Block Kit payloads
- **Slack / Events** — LRU `OrderedDict` dedup cache (512 entries) for Slack retry dedup; channel matching handles both `C123...` IDs and `#name` formats; `text = None` guard for attachment-only messages
- **Dependencies** — Removed dead `numpy` and `scipy` from `requirements.txt`

---

## Audit Round 2 — Linguistic Precision

- **L1 / Syllable counting** — Replaced `len(word) > 8` proxy with vowel-cluster method (`_count_syllables`): each run of vowels = 1 syllable. "strengths" (9 chars, 1 syllable) no longer counted as complex. Supports accented Spanish vowels (`áéíóúüàèìòù`). EN-only: silent trailing 'e' subtracted.
- **L1 / Jaccard** — Added `_JACCARD_STOPWORDS` (50 EN+ES words); punctuation stripped with `re.sub(r"[^\w]", "", w)` before filtering. "hello," and "hello" are now the same token.
- **L2 / Precompiled regex** — `_CARNEGIE_COMPILED`, `_CIALDINI_COMPILED`, `_INTIMACY_COMPILED`, `_SENSITIVE_COMPILED` built once at module load; `analyze()` uses `rx.search()` instead of `re.search(rx, ...)` per message (~40 patterns, previously recompiled on every call)
- **L3 / Pathos accumulation** — `re.search` → `re.findall` for all pathos pattern groups; "danger danger danger" now scores 3, not 1
- **L4 / ULTERIOR expansion** — `_ULTERIOR_POLITE` expanded with `\bplease\b`, `\bcan you\b`, `\bcould you\b`, `\bwould you\b`, `\bpor favor\b`, `\bpodrías\b`; `_SENSITIVE_ACTIONS` expanded with `share.{0,20}password`, `share.{0,20}admin`, `give.{0,20}password`, etc. "Please share the admin password" now triggers ULTERIOR
- **L4 / Precompiled regex** — `_PARENT_CRITICAL_C`, `_PARENT_NURTURING_C`, `_CHILD_ADAPTIVE_C`, `_CHILD_REBELLIOUS_C`, `_ULTERIOR_POLITE_C`, `_SENSITIVE_ACTIONS_C`, `_ADULT_INDICATORS_C` built at module load
- **L6 / Hypothesis table ordering** — `_HYPOTHESIS_TABLE.sort(key=lambda e: len(e[0]), reverse=True)` at module load; more specific hypotheses (larger required-signal sets) now always evaluated first, regardless of insertion order. Stable sort preserves insertion order for ties; documented tie-breaking rule for maintainers
- **bot.py** — `handle_export_audit` uses explicit default-argument binding (`_memory=memory`, `_output=output`) instead of implicit closure capture

---

## Audit Round 3 — Final Polish

- **L5 / Obfuscation guard** — `word_count >= 15` → `len(content_words) >= 15`; a 20-word all-stopword message no longer triggers the obfuscation signal
- **events.py / message_id** — `message_id` changed from `channel:ts` to `channel:ts:sha256[:8]`; edited messages get distinct IDs; alert buttons from previous versions remain valid
- **output.py / `_score_bar`** — `int(float(score) * width)` → `(score.numerator * width) // score.denominator`; pure integer arithmetic, no `float()` anywhere in the codebase
- **pyproject.toml** — Removed `numpy` and `scipy` (were removed from `requirements.txt` in Round 1 but missed in `pyproject.toml`)
- **docker-compose.yml** — Removed deprecated `version:` key; added `healthcheck` for the `corvus` service; removed unused `import asyncio` from consolidator inline command

---

## Test Suite

| File | Tests | Coverage |
|------|-------|----------|
| `test_analysis.py` | 40 | All 6 analysis layers + Analyzer orchestrator |
| `test_memory.py` | 14 | MemoryEngine, AuditChain, SleepConsolidator |
| `test_verdict.py` | 10 | VerdictEngine scoring, corroboration gate, verdict levels |
| `test_regressions.py` | 26 | One test per bug fixed — syllables, Jaccard, URL escalation, pathos accumulation, ULTERIOR expansion, obfuscation guard, score bar arithmetic, message_id hash |
| **Total** | **90** | **90/90 passing** |
