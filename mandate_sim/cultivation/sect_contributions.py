"""Sect contribution-point liability ledger and stock-backed redemption engine.

Implements Sections 025, 059, and 075 of the Mandate of Eternity specification:
- Models contribution points strictly as internal institutional liabilities, not
  infinite goods: issuance requires active membership and completed duty.
- Redemption requires real available `material_lots` stock at the organization's
  home settlement and records a waitlisted/rejected outcome when unavailable.
- Enforces non-negative balances and immutable SHA-256 entry digests.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE contribution_accounts(
    organization INTEGER NOT NULL REFERENCES organizations(id),
    person INTEGER NOT NULL REFERENCES people(id),
    balance INTEGER NOT NULL DEFAULT 0 CHECK(balance>=0),
    earned_total INTEGER NOT NULL DEFAULT 0 CHECK(earned_total>=0),
    redeemed_total INTEGER NOT NULL DEFAULT 0 CHECK(redeemed_total>=0),
    updated_year INTEGER NOT NULL,
    PRIMARY KEY(organization,person),
    CHECK(balance<=earned_total)
);
CREATE TABLE contribution_ledger(
    id INTEGER PRIMARY KEY,
    organization INTEGER NOT NULL REFERENCES organizations(id),
    person INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    entry_kind TEXT NOT NULL CHECK(entry_kind IN ('earned','redeemed','waitlisted','expired')),
    points INTEGER NOT NULL CHECK(points>=0),
    reward_lot INTEGER REFERENCES material_lots(id),
    entry_digest TEXT NOT NULL UNIQUE,
    detail TEXT NOT NULL
);
CREATE INDEX contrib_by_org ON contribution_ledger(organization,year DESC,id DESC);
CREATE INDEX contrib_by_kind ON contribution_ledger(entry_kind,year DESC);
"""


@dataclass(frozen=True)
class RedemptionResult:
    """Result of attempting to redeem contribution points against real stock."""
    outcome: str
    points_spent: int
    lot_id: int | None
    detail: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _digest(payload):
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:24]


def _issue_duties(db, year, seed):
    """Issue contribution points to active living members performing duties."""
    rows = db.execute(
        '''SELECT m.organization,m.person,p.realm
           FROM memberships m
           JOIN organizations o ON o.id=m.organization
           JOIN people p ON p.id=m.person
           WHERE o.dissolved IS NULL AND p.death IS NULL
           ORDER BY m.organization,m.person LIMIT 40'''
    ).fetchall()
    for oid, pid, realm in rows:
        rng = rng_for(seed, 'contrib-earn', oid, pid, year)
        if rng.randrange(100) >= 48:
            continue
        pts = 3 + rng.randrange(6) + min(5, realm)
        digest = _digest({'org': oid, 'p': pid, 'y': year, 'k': 'earn', 'pts': pts})
        cur = db.execute(
            '''INSERT OR IGNORE INTO contribution_ledger
               (organization,person,year,entry_kind,points,reward_lot,entry_digest,detail)
               VALUES(?,?,?,'earned',?,NULL,?,?)''',
            (oid, pid, year, pts, digest, f'Completed annual duty for +{pts} points.'),
        )
        if not cur.rowcount:
            continue
        db.execute(
            '''INSERT INTO contribution_accounts(organization,person,balance,earned_total,redeemed_total,updated_year)
               VALUES(?,?,?,?,0,?)
               ON CONFLICT(organization,person) DO UPDATE SET
                 balance=balance+excluded.balance,
                 earned_total=earned_total+excluded.earned_total,
                 updated_year=excluded.updated_year''',
            (oid, pid, pts, pts, year),
        )


def _attempt_redemption(db, oid, pid, site, cost, year):
    """Redeem points only if an actual available material lot exists at home site."""
    if not _has_table(db, 'material_lots'):
        return RedemptionResult('waitlisted', 0, None, 'No material lot ledger installed.')
    row = db.execute(
        '''SELECT id,material,remaining_qty FROM available_material_lots
           WHERE current_site=? AND status='available' AND remaining_qty>=2
           ORDER BY grade DESC,id LIMIT 1''',
        (site,),
    ).fetchone()
    if not row:
        return RedemptionResult(
            'waitlisted', 0, None,
            f'No stock available at site #{site}; redemption waitlisted.',
        )
    lot_id, mat, rem = row
    changed = db.execute(
        '''UPDATE material_lots
           SET consumed_qty=consumed_qty+1,
               remaining_qty=remaining_qty-1,
               status=CASE WHEN remaining_qty-1=0 THEN 'exhausted' ELSE 'partial' END
           WHERE id=? AND remaining_qty>=1''',
        (lot_id,),
    ).rowcount
    if not changed:
        return RedemptionResult('waitlisted', 0, None, f'Lot #{lot_id} depleted concurrently.')
    db.execute('''INSERT INTO material_lot_events(lot,year,kind,qty,target_site,note)
                  VALUES(?,?,'consumed',1,?,?)''', (lot_id,year,site,f'Sect contribution redemption by person #{pid}.'))
    return RedemptionResult(
        'redeemed', cost, lot_id,
        f'Redeemed {cost} points for 1 {mat} from lot #{lot_id}.',
    )


def _process_redemptions(db, year, seed):
    """Allow eligible accounts to redeem points against live stock without conjuration."""
    accts = db.execute(
        '''SELECT ca.organization,ca.person,ca.balance,o.home
           FROM contribution_accounts ca
           JOIN organizations o ON o.id=ca.organization
           JOIN people p ON p.id=ca.person
           WHERE ca.balance>=12 AND o.dissolved IS NULL AND p.death IS NULL
           ORDER BY ca.balance DESC,ca.organization,ca.person LIMIT 16'''
    ).fetchall()
    for oid, pid, bal, site in accts:
        rng = rng_for(seed, 'contrib-redeem', oid, pid, year)
        if rng.randrange(100) >= 40:
            continue
        cost = 12
        result = _attempt_redemption(db, oid, pid, site, cost, year)
        digest = _digest({'org': oid, 'p': pid, 'y': year, 'k': result.outcome, 'lot': result.lot_id})
        cur = db.execute(
            '''INSERT OR IGNORE INTO contribution_ledger
               (organization,person,year,entry_kind,points,reward_lot,entry_digest,detail)
               VALUES(?,?,?,?,?,?,?,?)''',
            (oid, pid, year, result.outcome, result.points_spent, result.lot_id, digest, result.detail),
        )
        if cur.rowcount and result.outcome == 'redeemed':
            db.execute(
                '''UPDATE contribution_accounts
                   SET balance=balance-?,redeemed_total=redeemed_total+?,updated_year=?
                   WHERE organization=? AND person=? AND balance>=?''',
                (cost, cost, year, oid, pid, cost),
            )


def step_contributions(db, year, seed):
    """Run annual duty point issuance and stock-backed redemptions."""
    _issue_duties(db, year, seed)
    _process_redemptions(db, year, seed)


def step(world, year):
    if not rules.get(world.db, 'sect-contributions-enabled'):
        return
    step_contributions(world.db, year, world.seed)


def inspect(db, page=1):
    """Display recent contribution-point ledger entries."""
    for eid, oid, pid, yr, kind, pts, lot_id, detail in page_rows(
        db,
        '''SELECT id,organization,person,year,entry_kind,points,reward_lot,detail
           FROM contribution_ledger ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Entry #{eid} | org #{oid} p#{pid} yr {yr} | '
            f'{kind} {pts}pts lot={lot_id} | {detail}'
        )
