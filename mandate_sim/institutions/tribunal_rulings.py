"""Institutional tribunal rulings, land/inheritance disputes, and restitution.

Implements Sections 028, 059, and 075 of the Mandate of Eternity specification:
- Logs explicit `institutional_tribunal_rulings` adjudicating local disputes (`land_boundary`,
  `inheritance_claim`, `contract_breach`, `market_fraud`, `offense_appeal`).
- Records linked `offense_records` when available, integer restitution sums,
  and deterministic verdict outcomes (`upheld`, `reduced`, `dismissed`).
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE institutional_tribunal_rulings(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    magistrate INTEGER NOT NULL REFERENCES people(id),
    offense_id INTEGER,
    year INTEGER NOT NULL,
    dispute_kind TEXT NOT NULL CHECK(dispute_kind IN ('land_boundary','inheritance_claim','contract_breach','market_fraud','offense_appeal')),
    restitution INTEGER NOT NULL CHECK(restitution>=0),
    verdict TEXT NOT NULL CHECK(verdict IN ('upheld','reduced','dismissed'))
);
CREATE INDEX tr_by_site_yr ON institutional_tribunal_rulings(settlement,year DESC,id DESC);
"""

DISPUTES = ('land_boundary', 'inheritance_claim', 'contract_breach', 'market_fraud', 'offense_appeal')


@dataclass(frozen=True)
class RulingSummary:
    """Compact summary of a magistrate tribunal ruling."""
    dispute_kind: str
    verdict: str
    restitution: int


def _step_rulings(db, year, seed):
    """Adjudicate actual local warrants and documented boundary disputes."""
    benches=db.execute("""SELECT b.id,b.settlement,b.magistrate,p.comprehension
        FROM tribunal_benches b JOIN people p ON p.id=b.magistrate
        WHERE b.status<>'suspended' AND p.death IS NULL AND p.birth<=? AND p.home=b.settlement
        ORDER BY b.id""",(year-18,)).fetchall()
    for bench,site_id,pid,comp in benches:
        rng=rng_for(seed,'tribunal-ruling',site_id,year)
        if rng.randrange(100)>=24:
            continue
        offense=db.execute("""SELECT o.id,o.offense_kind,o.fine_due,o.fine_paid
            FROM offense_records o JOIN people p ON p.id=o.offender
            WHERE o.settlement=? AND o.occurred_year<=? AND o.status IN ('open','warrant')
            AND p.death IS NULL AND o.offender<>?
            AND NOT EXISTS(SELECT 1 FROM institutional_tribunal_rulings r
                WHERE r.offense_id=o.id AND r.offense_link_verified=1)
            ORDER BY o.occurred_year,o.id LIMIT 1""",(site_id,year,pid)).fetchone()
        offense_id=None
        marker_id=None
        restitution=0
        if offense:
            offense_id,kind,owed,paid=offense
            dispute='contract_breach' if kind=='contract_breach' else 'offense_appeal'
            roll=rng.randrange(100)+min(15,comp//7)
            if roll>=55:
                verdict='upheld'
                restitution=owed-paid
            elif roll>=28:
                verdict='reduced'
                new_due=max(1,paid,owed-max(1,(owed-paid)//2))
                restitution=new_due-paid
                db.execute("UPDATE offense_records SET fine_due=?,status=? WHERE id=?",
                    (new_due,'settled' if restitution==0 else 'warrant',offense_id))
            else:
                verdict='dismissed'
                db.execute("UPDATE offense_records SET status='dismissed' WHERE id=?",(offense_id,))
                db.execute("""INSERT INTO enforcement_actions(offense,year,action_code,amount,detail)
                    VALUES(?,?,'DISMISSED',0,'Local tribunal dismissed the appeal.')""",(offense_id,year))
        else:
            marker=db.execute("""SELECT id,condition FROM boundary_markers
                WHERE disputed=1 AND (first_site=? OR second_site=?)
                AND NOT EXISTS(SELECT 1 FROM institutional_tribunal_rulings r
                    WHERE r.boundary_marker=boundary_markers.id AND r.year=?)
                ORDER BY condition,id LIMIT 1""",(site_id,site_id,year)).fetchone()
            if not marker:
                continue
            marker_id,condition=marker
            dispute='land_boundary'
            # The observed marker condition determines the review; a legal
            # verdict alone cannot magically repair the physical marker.
            verdict='upheld' if condition<20 else 'reduced'
        db.execute("""INSERT INTO institutional_tribunal_rulings
            (settlement,magistrate,offense_id,year,dispute_kind,restitution,verdict,offense_link_verified,boundary_marker)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (site_id,pid,offense_id,year,dispute,restitution,verdict,int(offense_id is not None),marker_id))


def step(world, year):
    if not rules.get(world.db, 'tribunal-rulings-enabled'):
        return
    _step_rulings(world.db, year, world.seed)


def inspect(db, page=1):
    """Display tribunal rulings, dispute types, and restitution verdicts."""
    for rid, site_id, pid, oid, yr, dispute, rest, verdict in page_rows(
        db,
        '''SELECT id,settlement,magistrate,offense_id,year,dispute_kind,restitution,verdict
           FROM institutional_tribunal_rulings ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        ref = f'offense #{oid}' if oid is not None else 'civil docket'
        print(
            f'Ruling #{rid} | site #{site_id} magistrate #{pid} yr {yr} | '
            f'{dispute} ({ref}) -> {verdict} (restitution {rest})'
        )
