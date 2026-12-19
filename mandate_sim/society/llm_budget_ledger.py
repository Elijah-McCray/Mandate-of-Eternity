"""Optional LLM advice call budgets, replay digests, and deterministic cache ledger.

Implements Sections 030 and 061 of the Mandate of Eternity specification:
- Enforces strict per-year call/token budgets (`llm_budget_windows`) so optional
  external narrative/hypothesis advice can never run unbounded.
- Caches responses by canonical SHA-256 `prompt_digest` (`llm_advice_cache`) so
  deterministic replays reuse cached outputs without live network calls.
- Gated behind `llm-advice-enabled` (default `0`).
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE llm_budget_windows(
    year INTEGER PRIMARY KEY,
    call_limit INTEGER NOT NULL CHECK(call_limit>=0),
    calls_used INTEGER NOT NULL DEFAULT 0 CHECK(calls_used>=0 AND calls_used<=call_limit),
    token_limit INTEGER NOT NULL CHECK(token_limit>=0),
    tokens_used INTEGER NOT NULL DEFAULT 0 CHECK(tokens_used>=0 AND tokens_used<=token_limit)
);
CREATE TABLE llm_advice_cache(
    id INTEGER PRIMARY KEY,
    prompt_digest TEXT NOT NULL UNIQUE,
    year INTEGER NOT NULL,
    purpose TEXT NOT NULL CHECK(purpose IN ('hypothesis','naming','chronicle','dialogue')),
    tokens_spent INTEGER NOT NULL CHECK(tokens_spent>=0),
    source_mode TEXT NOT NULL CHECK(source_mode IN ('cached','local_stub','live_recorded')),
    response_text TEXT NOT NULL
);
CREATE INDEX lac_by_year ON llm_advice_cache(year DESC,id DESC);
"""


@dataclass(frozen=True)
class BudgetQuota:
    """Remaining call and token allowance for the current year."""
    calls_left: int
    tokens_left: int


def prompt_digest(purpose, payload):
    """Return canonical SHA-256 digest for deterministic cache replay."""
    raw = json.dumps({'p': purpose, 'd': payload}, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]


def _ensure_window(db, year):
    limit = int(rules.get(db, 'llm-annual-call-limit'))
    tok_limit = limit * 500
    db.execute(
        '''INSERT OR IGNORE INTO llm_budget_windows(year,call_limit,calls_used,token_limit,tokens_used)
           VALUES(?,?,0,?,0)''',
        (year, limit, tok_limit),
    )


def record_stub_advice(db, year, purpose, payload, text):
    """Record a deterministic local-stub advice entry strictly inside budget."""
    _ensure_window(db, year)
    dg = prompt_digest(purpose, payload)
    existing = db.execute(
        'SELECT response_text FROM llm_advice_cache WHERE prompt_digest=?', (dg,)
    ).fetchone()
    if existing:
        return existing[0]
    tokens = max(1, len(text) // 4)
    debited = db.execute(
        '''UPDATE llm_budget_windows
           SET calls_used=calls_used+1,tokens_used=tokens_used+?
           WHERE year=? AND calls_used<call_limit AND tokens_used+?<=token_limit''',
        (tokens, year, tokens),
    ).rowcount
    if not debited:
        return None
    db.execute(
        '''INSERT OR IGNORE INTO llm_advice_cache
           (prompt_digest,year,purpose,tokens_spent,source_mode,response_text)
           VALUES(?,?,?,?, 'local_stub', ?)''',
        (dg, year, purpose, tokens, text),
    )
    return text


def step(world, year):
    if not rules.get(world.db, 'llm-advice-enabled'):
        return
    _ensure_window(world.db, year)


def inspect(db, page=1):
    """Display annual LLM advice budget windows and usage."""
    for yr, c_used, c_lim, t_used, t_lim in page_rows(
        db,
        '''SELECT year,calls_used,call_limit,tokens_used,token_limit
           FROM llm_budget_windows ORDER BY year DESC''',
        (),
        page,
    ):
        print(
            f'LLM Budget yr {yr} | calls {c_used}/{c_lim} | tokens {t_used}/{t_lim}'
        )
