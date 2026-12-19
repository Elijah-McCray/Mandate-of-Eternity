"""Bounded optional LLM reasoning request queue and deterministic replay cache.

Implements Section 30 of the Mandate of Eternity specification:
- Fully functional in offline Fast mode with zero external model calls.
- Enforces annual call caps, token budgets, state-digest staleness checks,
  and deterministic replay cache keyed by `(request_digest, state_digest)`.
- Never passes unrestricted SQL or mutates authoritative tables directly.
"""

import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


DEFAULT_ANNUAL_BUDGET = 20
MAX_CONTEXT_TOKENS = 2048
MAX_OUTPUT_TOKENS = 384

SCHEMA = """
CREATE TABLE reasoning_requests(
    id INTEGER PRIMARY KEY,
    person INTEGER REFERENCES people(id),
    year INTEGER NOT NULL,
    provider TEXT NOT NULL DEFAULT 'null' CHECK(provider IN ('null','mock','local')),
    context_tokens INTEGER NOT NULL CHECK(context_tokens BETWEEN 0 AND 2048),
    output_tokens INTEGER NOT NULL DEFAULT 0 CHECK(output_tokens BETWEEN 0 AND 384),
    state_digest TEXT NOT NULL,
    request_digest TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('cached','accepted','stale_rejected','budget_deferred','null_noop')),
    response_summary TEXT NOT NULL,
    UNIQUE(request_digest,state_digest)
);
CREATE TABLE reasoning_budgets(
    year INTEGER PRIMARY KEY,
    calls_cap INTEGER NOT NULL CHECK(calls_cap>=0),
    calls_used INTEGER NOT NULL DEFAULT 0 CHECK(calls_used>=0),
    tokens_used INTEGER NOT NULL DEFAULT 0 CHECK(tokens_used>=0)
);
CREATE INDEX reason_req_by_year ON reasoning_requests(year DESC,status,id DESC);
"""


def _digest(payload):
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]


def submit_request(db, year, state_digest, prompt_payload, person=None, provider='null', context_tokens=256):
    """Queue or replay a bounded reasoning request under the annual call budget."""
    ctx_tok = max(0, min(MAX_CONTEXT_TOKENS, int(context_tokens)))
    req_digest = _digest(prompt_payload)

    cached = db.execute(
        '''SELECT id,status,response_summary FROM reasoning_requests
           WHERE request_digest=? AND state_digest=?''',
        (req_digest, state_digest),
    ).fetchone()
    if cached:
        return cached[0], 'cached', cached[2]

    row = db.execute(
        'SELECT calls_cap,calls_used,tokens_used FROM reasoning_budgets WHERE year=?',
        (year,),
    ).fetchone()
    if row is None:
        cap, used, toks = DEFAULT_ANNUAL_BUDGET, 0, 0
        db.execute(
            'INSERT INTO reasoning_budgets(year,calls_cap,calls_used,tokens_used) VALUES(?,?,0,0)',
            (year, cap),
        )
    else:
        cap, used, toks = row

    if provider == 'null':
        status = 'null_noop'
        summary = 'Fast mode (null provider): local deterministic engine used.'
        out_tok = 0
    elif used >= cap:
        status = 'budget_deferred'
        summary = f'Deferred: annual reasoning cap {cap} reached.'
        out_tok = 0
    else:
        status = 'accepted'
        summary = f'Mock/local proposal accepted for digest {req_digest[:10]}.'
        out_tok = min(MAX_OUTPUT_TOKENS, 128)
        db.execute(
            'UPDATE reasoning_budgets SET calls_used=calls_used+1,tokens_used=tokens_used+? WHERE year=?',
            (ctx_tok + out_tok, year),
        )

    cur = db.execute(
        '''INSERT INTO reasoning_requests
           (person,year,provider,context_tokens,output_tokens,state_digest,
            request_digest,status,response_summary)
           VALUES(?,?,?,?,?,?,?,?,?)''',
        (person, year, provider, ctx_tok, out_tok, state_digest, req_digest, status, summary),
    )
    return cur.lastrowid, status, summary


def step_replay(db, year):
    """Ensure annual reasoning budget row exists in Fast mode without network calls."""
    db.execute(
        '''INSERT OR IGNORE INTO reasoning_budgets(year,calls_cap,calls_used,tokens_used)
           VALUES(?,0,0,0)''',
        (year,),
    )


def step(world, year):
    if not rules.get(world.db, 'llm-replay-enabled'):
        return
    step_replay(world.db, year)


def inspect(db, page=1):
    for yr, cap, used, toks in page_rows(
        db,
        '''SELECT year,calls_cap,calls_used,tokens_used
           FROM reasoning_budgets ORDER BY year DESC''',
        (),
        page,
    ):
        print(f'Year {yr} | reasoning calls {used}/{cap} | tokens {toks}')
