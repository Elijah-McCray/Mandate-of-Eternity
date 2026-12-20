"""Asset title registry, bounded leases, rent collection, arrears, and repossession.

Implements Sections 027, 077, and 080 of the Mandate of Eternity specification:
- Separates legal ownership (`asset_titles`) from time-bounded occupancy/use
  (`asset_leases`) so leasing never overwrites or destroys titleholder custody.
- Collects annual rent strictly against live `household_budgets.savings` when
  available; records arrears and defaults transparently, returning defaulted
  assets to the titleholder without deleting prior lease history.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.economy import person_cash
from mandate_sim.institutions import sect_finance
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE asset_titles(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    asset_kind TEXT NOT NULL CHECK(asset_kind IN ('land_plot','workshop','spirit_well','granary')),
    owner_person INTEGER REFERENCES people(id),
    owner_org INTEGER REFERENCES organizations(id),
    recorded_year INTEGER NOT NULL,
    assessed_value INTEGER NOT NULL CHECK(assessed_value>0),
    status TEXT NOT NULL CHECK(status IN ('unencumbered','leased','repossessed')),
    CHECK((owner_person IS NOT NULL) OR (owner_org IS NOT NULL))
);
CREATE TABLE asset_leases(
    id INTEGER PRIMARY KEY,
    title INTEGER NOT NULL REFERENCES asset_titles(id),
    lessee INTEGER NOT NULL REFERENCES people(id),
    start_year INTEGER NOT NULL,
    end_year INTEGER NOT NULL,
    annual_rent INTEGER NOT NULL CHECK(annual_rent>0),
    rent_paid_total INTEGER NOT NULL DEFAULT 0 CHECK(rent_paid_total>=0),
    arrears_count INTEGER NOT NULL DEFAULT 0 CHECK(arrears_count>=0),
    status TEXT NOT NULL CHECK(status IN ('active','completed','defaulted')),
    CHECK(end_year>start_year)
);
CREATE UNIQUE INDEX one_active_lease_per_title ON asset_leases(title) WHERE status='active';
CREATE INDEX at_by_site_status ON asset_titles(settlement,status,id);
CREATE INDEX al_by_status ON asset_leases(status,end_year,id);
"""

ASSET_SPECS = (
    ('land_plot', 24),
    ('workshop', 36),
    ('spirit_well', 60),
    ('granary', 42),
)


@dataclass(frozen=True)
class LeaseCycleSummary:
    """Compact outcome summary for one annual lease-settlement pass."""
    paid: int
    missed: int
    defaulted: int
    completed: int


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _seed_titles(db, year, seed):
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    for (site_id,) in sites:
        count = db.execute(
            'SELECT count(*) FROM asset_titles WHERE settlement=?', (site_id,)
        ).fetchone()[0]
        if count >= 2:
            continue
        org_row = db.execute(
            'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
            (site_id,),
        ).fetchone()
        person_row = db.execute(
            'SELECT id FROM people WHERE home=? AND death IS NULL ORDER BY realm DESC,id LIMIT 1',
            (site_id,),
        ).fetchone()
        if not org_row and not person_row:
            continue
        rng = rng_for(seed, 'title-seed', site_id, year)
        kind, base_val = ASSET_SPECS[rng.randrange(len(ASSET_SPECS))]
        val = base_val + rng.randrange(18)
        db.execute(
            '''INSERT INTO asset_titles
               (settlement,asset_kind,owner_person,owner_org,recorded_year,assessed_value,status)
               VALUES(?,?,?,?,?,?,'unencumbered')''',
            (
                site_id,
                kind,
                person_row[0] if (person_row and not org_row) else None,
                org_row[0] if org_row else None,
                year,
                val,
            ),
        )


def _open_leases(db, year, seed):
    titles = db.execute(
        '''SELECT id,settlement,assessed_value,owner_person,owner_org
           FROM asset_titles WHERE status IN ('unencumbered','repossessed')
           ORDER BY id LIMIT 24'''
    ).fetchall()
    for tid, site_id, val, owner_person, owner_org in titles:
        if owner_org is not None and not _organization_account(db, owner_org):
            continue
        lessee = db.execute(
            '''SELECT p.id FROM people p JOIN household_budgets b ON p.id=b.head_person
               WHERE p.home=? AND p.death IS NULL AND (?-p.birth)>=18 AND p.id<>coalesce(?,0)
                 AND b.savings>=?
               ORDER BY b.savings DESC,p.id LIMIT 1''',
            (site_id, year, owner_person, max(2, val // 8)),
        ).fetchone()
        if not lessee:
            continue
        rng = rng_for(seed, 'lease-open', tid, lessee[0], year)
        if rng.randrange(100) >= 30:
            continue
        duration = 3 + rng.randrange(5)
        rent = max(2, val // 8)
        cur = db.execute(
            '''INSERT OR IGNORE INTO asset_leases
               (title,lessee,start_year,end_year,annual_rent,status)
               VALUES(?,?,?,?,?,'active')''',
            (tid, lessee[0], year, year + duration, rent),
        )
        if cur.rowcount:
            db.execute("UPDATE asset_titles SET status='leased' WHERE id=?", (tid,))


def _organization_account(db, org):
    if db.execute('SELECT 1 FROM sect_endowments WHERE sect=?', (org,)).fetchone():
        return 'sect'
    if db.execute('SELECT 1 FROM clan_treasuries WHERE clan=?', (org,)).fetchone():
        return 'clan'
    return None


def _settle_leases(db, year):
    rows = db.execute(
        '''SELECT al.id,al.title,al.lessee,al.end_year,al.annual_rent,al.arrears_count,
                  at.settlement,at.owner_org,at.owner_person,p.death
           FROM asset_leases al
           JOIN asset_titles at ON at.id=al.title
           JOIN people p ON p.id=al.lessee
           WHERE al.status='active'
           ORDER BY al.id'''
    ).fetchall()
    paid = 0
    missed = 0
    defaulted = 0
    completed = 0
    has_hb = _has_table(db, 'household_budgets')
    has_se = _has_table(db, 'settlement_economy')
    for lid, tid, lessee, end_y, rent, arrears, site_id, owner_org, owner_person, death in rows:
        if death is not None or year >= end_y:
            db.execute("UPDATE asset_leases SET status='completed' WHERE id=?", (lid,))
            db.execute("UPDATE asset_titles SET status='unencumbered' WHERE id=?", (tid,))
            completed += 1
            continue
        collected = False
        if has_hb and owner_person is not None and owner_person != lessee:
            collected = person_cash.transfer(db, lessee, owner_person, rent)
        elif has_hb and owner_org is not None:
            account = _organization_account(db, owner_org)
            if account and person_cash.debit(db, lessee, rent):
                if account == 'sect':
                    collected = sect_finance.post(db, owner_org, year, 'asset lease rent', rent, lessee)
                else:
                    collected = bool(db.execute('UPDATE clan_treasuries SET balance=balance+? WHERE clan=?', (rent, owner_org)).rowcount)
                if not collected:
                    raise ValueError('Rent payment has no titleholder account')
        if collected:
            db.execute(
                'UPDATE asset_leases SET rent_paid_total=rent_paid_total+? WHERE id=?',
                (rent, lid),
            )
            paid += 1
        else:
            new_arrears = arrears + 1
            if new_arrears >= 3:
                db.execute(
                    '''UPDATE asset_leases SET arrears_count=?,status='defaulted' WHERE id=?''',
                    (new_arrears, lid),
                )
                db.execute("UPDATE asset_titles SET status='repossessed' WHERE id=?", (tid,))
                defaulted += 1
            else:
                db.execute(
                    'UPDATE asset_leases SET arrears_count=? WHERE id=?',
                    (new_arrears, lid),
                )
                missed += 1
    return LeaseCycleSummary(paid, missed, defaulted, completed)


def step(world, year):
    if not rules.get(world.db, 'asset-leases-enabled'):
        return
    _seed_titles(world.db, year, world.seed)
    _settle_leases(world.db, year)
    _open_leases(world.db, year, world.seed)


def inspect(db, page=1):
    """Display tracked asset titles and active/defaulted lease agreements."""
    for lid, tid, kind, site_id, lessee, sy, ey, rent, paid, arr, status in page_rows(
        db,
        '''SELECT al.id,al.title,at.asset_kind,at.settlement,al.lessee,
                  al.start_year,al.end_year,al.annual_rent,al.rent_paid_total,al.arrears_count,al.status
           FROM asset_leases al
           JOIN asset_titles at ON at.id=al.title
           ORDER BY al.status='defaulted' DESC,al.status='active' DESC,al.id DESC''',
        (),
        page,
    ):
        print(
            f'Lease #{lid} | title #{tid} ({kind}, site #{site_id}) | lessee #{lessee} | '
            f'yr {sy}-{ey} | rent {rent} paid {paid} arr {arr} | {status}'
        )
