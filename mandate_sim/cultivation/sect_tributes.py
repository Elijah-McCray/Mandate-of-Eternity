"""Annual internal sect dues and branch tribute obligations with arrears tracking.

Implements Sections 025, 059, and 075 of the Mandate of Eternity specification:
- Records recurring internal `sect_tribute_obligations` between active
  organizations (`payer_org` -> `receiver_org`) separate from sovereign treaties.
- Settles payments strictly against live `settlement_economy.treasury` reserves
  and tracks arrears streaks transparently.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE sect_tribute_obligations(
    id INTEGER PRIMARY KEY,
    payer_org INTEGER NOT NULL REFERENCES organizations(id),
    receiver_org INTEGER NOT NULL REFERENCES organizations(id),
    annual_due INTEGER NOT NULL CHECK(annual_due>0),
    paid_total INTEGER NOT NULL DEFAULT 0 CHECK(paid_total>=0),
    arrears_streak INTEGER NOT NULL DEFAULT 0 CHECK(arrears_streak>=0),
    status TEXT NOT NULL CHECK(status IN ('current','arrears','suspended')),
    updated_year INTEGER NOT NULL,
    UNIQUE(payer_org,receiver_org),
    CHECK(payer_org<>receiver_org)
);
CREATE INDEX sto_by_status ON sect_tribute_obligations(status,arrears_streak DESC);
"""


@dataclass(frozen=True)
class TributeStatus:
    """Compact summary of an organization's internal tribute standing."""
    arrears_streak: int
    status: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _seed_obligations(db, year, seed):
    orgs = [r[0] for r in db.execute('SELECT id FROM organizations WHERE dissolved IS NULL ORDER BY id LIMIT 10').fetchall()]
    if len(orgs) < 2:
        return
    for i in range(1, len(orgs)):
        payer = orgs[i]
        receiver = orgs[0]
        if payer == receiver:
            continue
        rng = rng_for(seed, 'sect-tribute-seed', payer, receiver)
        due = 2 + rng.randrange(4)
        db.execute(
            '''INSERT OR IGNORE INTO sect_tribute_obligations
               (payer_org,receiver_org,annual_due,paid_total,arrears_streak,status,updated_year)
               VALUES(?,?,?,0,0,'current',?)''',
            (payer, receiver, due, year),
        )


def _settle_obligations(db, year):
    rows = db.execute(
        '''SELECT st.id,st.annual_due,st.paid_total,st.arrears_streak,
                  op.home,orcv.home,op.dissolved,orcv.dissolved
           FROM sect_tribute_obligations st
           JOIN organizations op ON op.id=st.payer_org
           JOIN organizations orcv ON orcv.id=st.receiver_org
           WHERE st.status<>'suspended'
           ORDER BY st.id LIMIT 32'''
    ).fetchall()
    has_se = _has_table(db, 'settlement_economy')
    for oid, due, paid_total, arrears, p_home, r_home, p_dis, r_dis in rows:
        if p_dis is not None or r_dis is not None:
            db.execute(
                "UPDATE sect_tribute_obligations SET status='suspended',updated_year=? WHERE id=?",
                (year, oid),
            )
            continue
        paid = False
        if has_se:
            paid = bool(
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                    (due, p_home, due + 4),
                ).rowcount
            )
            if paid:
                db.execute(
                    'UPDATE settlement_economy SET treasury=treasury+? WHERE settlement=?',
                    (due, r_home),
                )
        if paid:
            db.execute(
                '''UPDATE sect_tribute_obligations
                   SET paid_total=?,arrears_streak=0,status='current',updated_year=? WHERE id=?''',
                (paid_total + due, year, oid),
            )
        else:
            new_arr = arrears + 1
            new_st = 'suspended' if new_arr >= 4 else 'arrears'
            db.execute(
                '''UPDATE sect_tribute_obligations
                   SET arrears_streak=?,status=?,updated_year=? WHERE id=?''',
                (new_arr, new_st, year, oid),
            )


def step(world, year):
    if not rules.get(world.db, 'sect-tributes-enabled'):
        return
    _seed_obligations(world.db, year, world.seed)
    _settle_obligations(world.db, year)


def inspect(db, page=1):
    """Display internal sect dues and branch tribute obligations."""
    for oid, payer, rcv, due, paid, arr, status, yr in page_rows(
        db,
        '''SELECT id,payer_org,receiver_org,annual_due,paid_total,arrears_streak,status,updated_year
           FROM sect_tribute_obligations ORDER BY status='arrears' DESC,id''',
        (),
        page,
    ):
        print(
            f'Tribute #{oid} | org #{payer}->#{rcv} | due {due}/yr paid {paid} | '
            f'arrears {arr} | {status} (yr {yr})'
        )
