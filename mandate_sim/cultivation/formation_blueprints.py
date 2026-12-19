"""Reusable supernatural civil-engineering formation blueprints.

Implements Section 097 of the Mandate of Eternity specification:
- Standardized formation blueprints for civic protection, grain preservation,
  qi condensation, river stabilization and acoustic calming
- Anchor stone requirements, upkeep cost, failure mode classification
- Versioned adoption logs linking blueprints to active settlements
- Paginated observer queries for blueprints and site installations
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE formation_blueprints(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    purpose TEXT NOT NULL CHECK(purpose IN (
        'protective_veil','qi_condenser','grain_preserver','river_stabilizer','calm_courtyard'
    )),
    tier INTEGER NOT NULL CHECK(tier BETWEEN 1 AND 4),
    anchor_stones INTEGER NOT NULL CHECK(anchor_stones>=3),
    upkeep_coin INTEGER NOT NULL CHECK(upkeep_coin>0),
    failure_mode TEXT NOT NULL,
    base_rating INTEGER NOT NULL CHECK(base_rating BETWEEN 10 AND 100)
);
CREATE TABLE blueprint_installations(
    id INTEGER PRIMARY KEY,
    blueprint INTEGER NOT NULL REFERENCES formation_blueprints(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    engineer INTEGER NOT NULL REFERENCES people(id),
    installed_year INTEGER NOT NULL,
    condition INTEGER NOT NULL DEFAULT 90 CHECK(condition BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','worn','decommissioned'))
);
CREATE INDEX bp_install_by_site ON blueprint_installations(settlement,status,id DESC);
"""


@dataclass(frozen=True)
class BlueprintDef:
    """Blueprint def data and behavior."""
    name: str
    purpose: str
    tier: int
    stones: int
    upkeep: int
    failure_mode: str
    rating: int


DEFAULT_BLUEPRINTS = (
    BlueprintDef('Dry-Vault Granary Lattice', 'grain_preserver', 1, 4, 2, 'moisture drift', 45),
    BlueprintDef('Quiet Gate Ward Ring', 'protective_veil', 2, 6, 3, 'keystone fracture', 58),
    BlueprintDef('Spiral Mist Condenser', 'qi_condenser', 2, 5, 4, 'ambient depletion', 55),
    BlueprintDef('Embankment Binding Array', 'river_stabilizer', 3, 8, 5, 'silt overload', 68),
    BlueprintDef('Clear Bell Calm Matrix', 'calm_courtyard', 1, 3, 2, 'acoustic feedback', 42),
)


def install_defaults(db):
    """Install defaults.

    Parameters: db.
    """
    for bp in DEFAULT_BLUEPRINTS:
        db.execute(
            '''INSERT OR IGNORE INTO formation_blueprints
            (name,purpose,tier,anchor_stones,upkeep_coin,failure_mode,base_rating)
            VALUES(?,?,?,?,?,?,?)''',
            (bp.name, bp.purpose, bp.tier, bp.stones, bp.upkeep, bp.failure_mode, bp.rating),
        )


def deploy_and_maintain(db, year, seed):
    """Deploy civic formation blueprints in qualifying towns and maintain existing arrays."""
    install_defaults(db)
    bps = db.execute(
        'SELECT id,name,purpose,tier,anchor_stones,upkeep_coin,base_rating FROM formation_blueprints ORDER BY tier,id'
    ).fetchall()
    if bps:
        sites = db.execute(
            '''SELECT
                s.id,
                e.ore,
                e.treasury
            FROM settlements s
               JOIN settlement_economy e ON e.settlement=s.id
               WHERE s.population>=110 AND e.ore>=6 AND e.treasury>=35
                 AND (SELECT count(*) FROM blueprint_installations b
                      WHERE b.settlement=s.id AND b.status<>'decommissioned')<3
               ORDER BY e.treasury DESC,s.id LIMIT 6'''
        ).fetchall()
        for site, ore, _treasury in sites:
            rng = rng_for(seed, 'bp-deploy', site, year)
            if rng.randrange(100) >= 22:
                continue
            eng = db.execute(
                '''SELECT id FROM people WHERE home=? AND death IS NULL AND realm>=1
                   ORDER BY comprehension DESC,id LIMIT 1''',
                (site,),
            ).fetchone()
            if not eng:
                continue
            affordable = [b for b in bps if b[4] <= ore]
            if not affordable:
                continue
            b_id, b_name, _purp, _tier, stones, upkeep, _rat = affordable[rng.randrange(
                len(affordable))]
            if not db.execute(
                '''UPDATE settlement_economy SET ore=ore-?,treasury=treasury-?
                   WHERE settlement=? AND ore>=? AND treasury>=?''',
                (stones, upkeep * 3, site, stones, upkeep * 3 + 15),
            ).rowcount:
                continue
            iid = db.execute(
                '''INSERT INTO blueprint_installations
                (blueprint,settlement,engineer,installed_year,condition,status)
                VALUES(?,?,?,?,90,'active')''',
                (b_id, site, eng[0], year),
            ).lastrowid
            record(db, year, 'formation_blueprint_deployed', eng[0],
                   f'Deployed {b_name} (#{iid}) at settlement #{site}')

    rows = db.execute(
        '''SELECT
            i.id,
            i.settlement,
            i.condition,
            b.upkeep_coin
        FROM blueprint_installations i JOIN formation_blueprints b ON b.id=i.blueprint
           WHERE i.status IN ('active','worn') ORDER BY i.id'''
    ).fetchall()
    for iid, site, cond, upkeep in rows:
        paid = bool(db.execute(
            'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
            (upkeep, site, upkeep),
        ).rowcount)
        new_cond = min(100, cond + 2) if paid else max(0, cond - 6)
        new_status = 'decommissioned' if new_cond == 0 else ('worn' if new_cond < 35 else 'active')
        db.execute(
            'UPDATE blueprint_installations SET condition=?,status=? WHERE id=?',
            (new_cond, new_status, iid),
        )


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'formation-blueprints-enabled'):
        return
    deploy_and_maintain(world.db, year, int(world.meta('seed')))


def inspect(db, site=None, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    if site is not None:
        sql = '''SELECT i.id,b.name,b.purpose,b.tier,i.condition,i.status,i.installed_year
                 FROM blueprint_installations i JOIN formation_blueprints b ON b.id=i.blueprint
                 WHERE i.settlement=? ORDER BY i.id DESC'''
        args = (site,)
    else:
        sql = '''SELECT i.id,b.name,b.purpose,b.tier,i.condition,i.status,i.installed_year
                 FROM blueprint_installations i JOIN formation_blueprints b ON b.id=i.blueprint
                 ORDER BY i.id DESC'''
        args = ()
    for iid, name, purp, tier, cond, status, yr in page_rows(db, sql, args, page):
        print(f'#{iid} {name} ({purp}, T{tier}) [{status}] | cond {cond}% | installed yr {yr}')
