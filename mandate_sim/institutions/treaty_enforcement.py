"""Bilateral treaty instruments, tribute settlement, expiry, and breach audits.

Implements Sections 026, 060, and 076 of the Mandate of Eternity specification:
- Records ratified agreements between active organizations (`treaty_instruments`)
  with explicit terms (`tribute`, `mutual_trade`, `archive_access`, `non_aggression`),
  annual tribute dues, and expiry years.
- Enforces tribute payments strictly against live settlement treasuries; records
  breaches transparently without erasing historical treaties.
"""

import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE treaty_instruments(
    id INTEGER PRIMARY KEY,
    first_org INTEGER NOT NULL REFERENCES organizations(id),
    second_org INTEGER NOT NULL REFERENCES organizations(id),
    treaty_kind TEXT NOT NULL CHECK(treaty_kind IN ('tribute','mutual_trade','archive_access','non_aggression')),
    ratified_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    annual_tribute INTEGER NOT NULL DEFAULT 0 CHECK(annual_tribute>=0),
    breaches_count INTEGER NOT NULL DEFAULT 0 CHECK(breaches_count>=0),
    treaty_digest TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK(status IN ('active','breached','expired')),
    CHECK(first_org<second_org),
    CHECK(expires_year>ratified_year)
);
CREATE TABLE treaty_compliance_logs(
    id INTEGER PRIMARY KEY,
    treaty INTEGER NOT NULL REFERENCES treaty_instruments(id),
    year INTEGER NOT NULL,
    event_code TEXT NOT NULL CHECK(event_code IN ('RATIFIED','TRIBUTE_PAID','TRIBUTE_MISSED','EXPIRED','BREACHED')),
    amount INTEGER NOT NULL DEFAULT 0 CHECK(amount>=0),
    detail TEXT NOT NULL
);
CREATE INDEX treaty_by_status ON treaty_instruments(status,expires_year,id);
CREATE INDEX treaty_log_by_tr ON treaty_compliance_logs(treaty,year DESC,id DESC);
"""

KINDS = ('tribute', 'mutual_trade', 'archive_access', 'non_aggression')


def _digest(payload):
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]


def _ratify_new_treaties(db, year, seed):
    orgs = db.execute(
        'SELECT id,home FROM organizations WHERE dissolved IS NULL ORDER BY id LIMIT 16'
    ).fetchall()
    if len(orgs) < 2:
        return
    for i in range(len(orgs) - 1):
        a_id, a_site = orgs[i]
        b_id, b_site = orgs[i + 1]
        if a_id >= b_id:
            continue
        rng = rng_for(seed, 'treaty-ratify', a_id, b_id, year)
        if rng.randrange(100) >= 18:
            continue
        active = db.execute(
            '''SELECT 1 FROM treaty_instruments
               WHERE first_org=? AND second_org=? AND status='active' LIMIT 1''',
            (a_id, b_id),
        ).fetchone()
        if active:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        duration = 6 + rng.randrange(10)
        tribute = (2 + rng.randrange(5)) if kind == 'tribute' else 0
        digest = _digest({'a': a_id, 'b': b_id, 'k': kind, 'y': year})
        cur = db.execute(
            '''INSERT OR IGNORE INTO treaty_instruments
               (first_org,second_org,treaty_kind,ratified_year,expires_year,annual_tribute,treaty_digest,status)
               VALUES(?,?,?,?,?,?,?,'active')''',
            (a_id, b_id, kind, year, year + duration, tribute, digest),
        )
        if cur.rowcount:
            db.execute(
                '''INSERT INTO treaty_compliance_logs(treaty,year,event_code,amount,detail)
                   VALUES(?,?,'RATIFIED',0,?)''',
                (cur.lastrowid, year, f'Ratified {kind} treaty until year {year + duration}.'),
            )


def _enforce_active_treaties(db, year):
    rows = db.execute(
        '''SELECT t.id,t.first_org,t.second_org,t.treaty_kind,t.expires_year,
                  t.annual_tribute,t.breaches_count,o1.home,o2.home
           FROM treaty_instruments t
           JOIN organizations o1 ON o1.id=t.first_org
           JOIN organizations o2 ON o2.id=t.second_org
           WHERE t.status='active'
           ORDER BY t.id LIMIT 32'''
    ).fetchall()
    for tid, a_id, b_id, kind, exp, trib, breaches, a_site, b_site in rows:
        if year >= exp:
            db.execute("UPDATE treaty_instruments SET status='expired' WHERE id=?", (tid,))
            db.execute(
                '''INSERT INTO treaty_compliance_logs(treaty,year,event_code,amount,detail)
                   VALUES(?,?,'EXPIRED',0,'Treaty reached scheduled expiration.')''',
                (tid, year),
            )
            continue
        if trib <= 0:
            continue
        paid = db.execute(
            'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
            (trib, a_site, trib + 4),
        ).rowcount
        if paid:
            db.execute(
                'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                (trib, b_site),
            )
            db.execute(
                '''INSERT INTO treaty_compliance_logs(treaty,year,event_code,amount,detail)
                   VALUES(?,?,'TRIBUTE_PAID',?,?)''',
                (tid, year, trib, f'Transferred tribute {trib} from #{a_site} to #{b_site}.'),
            )
        else:
            new_b = breaches + 1
            if new_b >= 2:
                db.execute(
                    "UPDATE treaty_instruments SET breaches_count=?,status='breached' WHERE id=?",
                    (new_b, tid),
                )
                code = 'BREACHED'
                msg = f'Treaty breached after {new_b} missed tribute payments.'
            else:
                db.execute(
                    'UPDATE treaty_instruments SET breaches_count=? WHERE id=?',
                    (new_b, tid),
                )
                code = 'TRIBUTE_MISSED'
                msg = f'Missed tribute payment {trib} at site #{a_site}.'
            db.execute(
                '''INSERT INTO treaty_compliance_logs(treaty,year,event_code,amount,detail)
                   VALUES(?,?,?,?,?)''',
                (tid, year, code, trib, msg),
            )


def step_treaties(db, year, seed):
    """Ratify new bilateral treaties and enforce active tribute/expiry terms."""
    _ratify_new_treaties(db, year, seed)
    _enforce_active_treaties(db, year)


def step(world, year):
    if not rules.get(world.db, 'treaty-enforcement-enabled'):
        return
    step_treaties(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active and historical bilateral treaty instruments."""
    for tid, a_id, b_id, kind, rat, exp, trib, breaches, status in page_rows(
        db,
        '''SELECT id,first_org,second_org,treaty_kind,ratified_year,expires_year,
                  annual_tribute,breaches_count,status
           FROM treaty_instruments ORDER BY ratified_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Treaty #{tid} | org #{a_id}<->#{b_id} | {kind} | '
            f'yr {rat}-{exp} trib={trib} breaches={breaches} | {status}'
        )
