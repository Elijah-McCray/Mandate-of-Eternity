"""Multi-stage diplomatic offers, counteroffers, acceptances, and rejections.

Implements Sections 026, 060, and 076 of the Mandate of Eternity specification:
- Separates negotiation steps (`diplomatic_offers`: `offer` -> `counteroffer` ->
  `accepted` / `rejected` / `expired`) from ratified `treaty_instruments`.
- Bounds proposed tribute strictly by sender treasury solvency so envoys do not
  issue impossible treaty promises.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE diplomatic_offers(
    id INTEGER PRIMARY KEY,
    sender_org INTEGER NOT NULL REFERENCES organizations(id),
    recipient_org INTEGER NOT NULL REFERENCES organizations(id),
    offer_kind TEXT NOT NULL CHECK(offer_kind IN ('tribute','mutual_trade','archive_access','non_aggression')),
    proposed_tribute INTEGER NOT NULL DEFAULT 0 CHECK(proposed_tribute>=0),
    round_num INTEGER NOT NULL DEFAULT 1 CHECK(round_num BETWEEN 1 AND 5),
    opened_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    stage TEXT NOT NULL CHECK(stage IN ('offer','counteroffer','accepted','rejected','expired')),
    CHECK(sender_org<>recipient_org),
    CHECK(expires_year>opened_year)
);
CREATE INDEX do_by_stage ON diplomatic_offers(stage,expires_year,id);
"""

KINDS = ('tribute', 'mutual_trade', 'archive_access', 'non_aggression')


@dataclass(frozen=True)
class OfferOutcome:
    """Compact summary of a negotiation round transition."""
    stage: str
    round_num: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _open_offers(db, year, seed):
    orgs = db.execute(
        'SELECT id,home FROM organizations WHERE dissolved IS NULL ORDER BY id LIMIT 12'
    ).fetchall()
    if len(orgs) < 2:
        return
    has_se = _has_table(db, 'settlement_economy')
    for i in range(len(orgs) - 1):
        a_id, a_site = orgs[i]
        b_id, b_site = orgs[i + 1]
        if a_id == b_id:
            continue
        open_exists = db.execute(
            '''SELECT 1 FROM diplomatic_offers
               WHERE sender_org=? AND recipient_org=? AND stage IN ('offer','counteroffer') LIMIT 1''',
            (a_id, b_id),
        ).fetchone()
        if open_exists:
            continue
        rng = rng_for(seed, 'diplo-offer', a_id, b_id, year)
        if rng.randrange(100) >= 20:
            continue
        kind = KINDS[rng.randrange(len(KINDS))]
        trib = 0
        if kind == 'tribute':
            max_cap = 6
            if has_se:
                trow = db.execute(
                    'SELECT treasury FROM settlement_economy WHERE settlement=?', (a_site,)
                ).fetchone()
                max_cap = max(1, (trow[0] // 4)) if trow else 3
            trib = min(max_cap, 2 + rng.randrange(4))
        db.execute(
            '''INSERT INTO diplomatic_offers
               (sender_org,recipient_org,offer_kind,proposed_tribute,round_num,opened_year,expires_year,stage)
               VALUES(?,?,?,?,1,?,?,'offer')''',
            (a_id, b_id, kind, trib, year, year + 4),
        )


def _advance_offers(db, year, seed):
    rows = db.execute(
        '''SELECT id,proposed_tribute,round_num,expires_year,stage
           FROM diplomatic_offers WHERE stage IN ('offer','counteroffer')
           ORDER BY id LIMIT 32'''
    ).fetchall()
    for oid, trib, rnd, exp_y, stage in rows:
        if year >= exp_y:
            db.execute("UPDATE diplomatic_offers SET stage='expired' WHERE id=?", (oid,))
            continue
        rng = rng_for(seed, 'diplo-round', oid, year)
        roll = rng.randrange(100)
        if roll < 38:
            db.execute("UPDATE diplomatic_offers SET stage='accepted' WHERE id=?", (oid,))
        elif roll < 65 and rnd < 5:
            new_trib = max(0, trib - 1) if trib > 0 else 0
            db.execute(
                '''UPDATE diplomatic_offers
                   SET stage='counteroffer',round_num=?,proposed_tribute=? WHERE id=?''',
                (rnd + 1, new_trib, oid),
            )
        else:
            db.execute("UPDATE diplomatic_offers SET stage='rejected' WHERE id=?", (oid,))


def step(world, year):
    if not rules.get(world.db, 'diplomatic-envoys-enabled'):
        return
    _advance_offers(world.db, year, world.seed)
    _open_offers(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active and resolved diplomatic negotiation offers."""
    for oid, a_id, b_id, kind, trib, rnd, oy, ey, stage in page_rows(
        db,
        '''SELECT id,sender_org,recipient_org,offer_kind,proposed_tribute,round_num,opened_year,expires_year,stage
           FROM diplomatic_offers ORDER BY stage IN ('offer','counteroffer') DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Offer #{oid} | org #{a_id}->#{b_id} | {kind} (trib {trib}) | '
            f'round {rnd} yr {oy}-{ey} | {stage}'
        )
