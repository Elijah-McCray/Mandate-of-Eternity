"""Puppets, spiritual constructs, maintenance cycles and bounded automation.

Implements Section 104 of the Mandate of Eternity specification:
- Construct blueprints with material, core and control requirements
- Deterministic fabrication tied to artisan skill and local discovered principles
- Operational role assignments (workshop assistant, agricultural tender, courier,
  perimeter sentry, archive keeper) with measurable output modifiers
- Wear, spirit-core depletion, scheduled maintenance, malfunction and salvage
- Strict custody and ownership records preventing orphaned active constructs
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE puppet_blueprints(
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK(role IN (
        'workshop_assistant','field_tender','courier','sentry','archive_keeper'
    )),
    tier INTEGER NOT NULL CHECK(tier BETWEEN 1 AND 5),
    ore_cost INTEGER NOT NULL CHECK(ore_cost>0),
    tools_cost INTEGER NOT NULL CHECK(tools_cost>0),
    coin_cost INTEGER NOT NULL CHECK(coin_cost>0),
    core_capacity INTEGER NOT NULL CHECK(core_capacity>0),
    min_skill INTEGER NOT NULL CHECK(min_skill BETWEEN 0 AND 100),
    upkeep_cost INTEGER NOT NULL CHECK(upkeep_cost>0)
);
CREATE TABLE spiritual_puppets(
    id INTEGER PRIMARY KEY,
    blueprint INTEGER NOT NULL REFERENCES puppet_blueprints(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    owner_person INTEGER REFERENCES people(id),
    owner_org INTEGER REFERENCES organizations(id),
    maker INTEGER NOT NULL REFERENCES people(id),
    role TEXT NOT NULL,
    tier INTEGER NOT NULL CHECK(tier BETWEEN 1 AND 5),
    quality INTEGER NOT NULL CHECK(quality BETWEEN 1 AND 100),
    integrity INTEGER NOT NULL CHECK(integrity BETWEEN 0 AND 100),
    core_charge INTEGER NOT NULL CHECK(core_charge>=0),
    core_capacity INTEGER NOT NULL CHECK(core_capacity>0),
    status TEXT NOT NULL CHECK(status IN (
        'active','idle','damaged','decommissioned'
    )),
    created_year INTEGER NOT NULL,
    last_maintained INTEGER,
    retired_year INTEGER,
    CHECK(owner_person IS NOT NULL OR owner_org IS NOT NULL)
);
CREATE INDEX puppets_by_site ON spiritual_puppets(settlement,status,id);
CREATE INDEX puppets_by_owner_person ON spiritual_puppets(owner_person,status,id);
CREATE INDEX puppets_by_owner_org ON spiritual_puppets(owner_org,status,id);
CREATE TABLE puppet_service_logs(
    id INTEGER PRIMARY KEY,
    puppet INTEGER NOT NULL REFERENCES spiritual_puppets(id),
    year INTEGER NOT NULL,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    action TEXT NOT NULL CHECK(action IN (
        'fabricated','operated','recharged','repaired','malfunction','salvaged','transferred'
    )),
    output_units INTEGER NOT NULL DEFAULT 0,
    wear_delta INTEGER NOT NULL DEFAULT 0,
    charge_delta INTEGER NOT NULL DEFAULT 0,
    detail TEXT NOT NULL
);
CREATE INDEX puppet_logs_by_puppet ON puppet_service_logs(puppet,year DESC,id DESC);
"""


@dataclass(frozen=True)
class BlueprintSpec:
    """Blueprint spec data and behavior."""
    name: str
    role: str
    tier: int
    ore_cost: int
    tools_cost: int
    coin_cost: int
    core_capacity: int
    min_skill: int
    upkeep_cost: int


DEFAULT_BLUEPRINTS = (
    BlueprintSpec('Iron-Jointed Mill Hand', 'workshop_assistant', 1, 4, 2, 18, 40, 20, 2),
    BlueprintSpec('Terrace Plow Automaton', 'field_tender', 1, 5, 2, 22, 45, 25, 2),
    BlueprintSpec('Wind-Strider Courier', 'courier', 2, 6, 3, 30, 60, 35, 3),
    BlueprintSpec('Bronze Gate Sentinel', 'sentry', 2, 9, 4, 42, 75, 40, 4),
    BlueprintSpec('Ink-Keeper Automaton', 'archive_keeper', 2, 4, 3, 28, 55, 38, 2),
    BlueprintSpec('Star-Alloy Forge Tender', 'workshop_assistant', 3, 12, 5, 60, 95, 55, 5),
    BlueprintSpec('Spirit-Vein Warden', 'sentry', 4, 18, 7, 90, 130, 70, 7),
)


def install_blueprints(db):
    """Seed canonical construct blueprints idempotently."""
    for spec in DEFAULT_BLUEPRINTS:
        db.execute(
            '''INSERT OR IGNORE INTO puppet_blueprints
            (name,role,tier,ore_cost,tools_cost,coin_cost,core_capacity,min_skill,upkeep_cost)
            VALUES(?,?,?,?,?,?,?,?,?)''',
            (
                spec.name, spec.role, spec.tier, spec.ore_cost, spec.tools_cost,
                spec.coin_cost, spec.core_capacity, spec.min_skill, spec.upkeep_cost,
            ),
        )


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _law_bonus(db, site):
    """Law bonus.

    Parameters: db, site.
    """
    if not _table_exists(db, 'discovered_principles'):
        return 0
    count = db.execute(
        'SELECT count(*) FROM discovered_principles WHERE site=? AND confidence>=50',
        (site,),
    ).fetchone()[0]
    return min(8, count * 2)


def _fabricate_one(db, year, seed, site, org_id, maker_id, skill, bp):
    """Fabricate one.

    Parameters: db, year, seed, site, org_id, maker_id, skill, bp.
    """
    (bp_id, bp_name, role, tier, ore_cost, tools_cost, coin_cost, core_cap, min_skill, _upkeep) = bp
    if skill < min_skill:
        return None
    if not db.execute(
        '''UPDATE settlement_economy SET ore=ore-?,tools=tools-?,treasury=treasury-?
           WHERE settlement=? AND ore>=? AND tools>=? AND treasury>=?''',
        (ore_cost, tools_cost, coin_cost, site, ore_cost, tools_cost, coin_cost + 20),
    ).rowcount:
        return None
    rng = rng_for(seed, 'puppet-build', site, bp_id, year)
    quality = max(20, min(100, 35 + skill // 2 + _law_bonus(db, site) + rng.randrange(-8, 13)))
    initial_integrity = max(65, min(100, 75 + quality // 4))
    pid = db.execute(
        '''INSERT INTO spiritual_puppets
        (blueprint,settlement,owner_person,owner_org,maker,role,tier,quality,
         integrity,core_charge,core_capacity,status,created_year,last_maintained)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,'active',?,?)''',
        (bp_id, site, None if org_id else maker_id, org_id, maker_id, role, tier,
         quality, initial_integrity, core_cap, core_cap, year, year),
    ).lastrowid
    db.execute(
        '''INSERT INTO puppet_service_logs
        (puppet,year,settlement,action,output_units,wear_delta,charge_delta,detail)
        VALUES(?,?,?,'fabricated',0,0,?,?)''',
        (pid, year, site, core_cap, f'Assembled {bp_name} (quality {quality})'),
    )
    record(
        db, year, 'puppet_fabricated', maker_id,
        f'Fabricated {bp_name} #{pid} ({role}) at settlement #{site}, quality {quality}',
    )
    if _table_exists(db, 'news_notices') and tier >= 3:
        from mandate_sim.society import news
        news.add_notice(
            db, year, site, 'craft',
            f'Tier-{tier} construct {bp_name} #{pid} commissioned at settlement #{site}',
            witness=maker_id, lifetime=6,
        )
    return pid


def fabricate_new(db, year, seed):
    """Commission bounded annual construct builds in wealthy settlements with skilled artisans."""
    install_blueprints(db)
    blueprints = db.execute(
        '''SELECT
            id,
            name,
            role,
            tier,
            ore_cost,
            tools_cost,
            coin_cost,
            core_capacity,
            min_skill,
            upkeep_cost
        FROM puppet_blueprints ORDER BY tier,id'''
    ).fetchall()
    if not blueprints:
        return 0
    sites = db.execute(
        '''SELECT
            s.id,
            e.ore,
            e.tools,
            e.treasury
        FROM settlements s
           JOIN settlement_economy e ON e.settlement=s.id
           WHERE s.population>=120 AND s.shortage=0 AND e.treasury>=45
           AND (SELECT count(*) FROM spiritual_puppets p
                WHERE p.settlement=s.id AND p.status IN ('active','idle'))<6
           ORDER BY e.treasury DESC,s.id LIMIT 6'''
    ).fetchall()
    built = 0
    for site, ore, tools, treasury in sites:
        rng = rng_for(seed, 'puppet-site', site, year)
        if rng.randrange(100) >= 35:
            continue
        maker = db.execute(
            '''SELECT p.id,coalesce(p.comprehension,40),coalesce(v.score,0)
               FROM people p JOIN professions f ON f.person=p.id
               LEFT JOIN vocational_expertise v ON v.person=p.id AND v.trade='artisan'
               WHERE p.home=? AND p.death IS NULL AND f.profession='artisan'
               ORDER BY coalesce(v.score,0)+p.comprehension DESC,p.id LIMIT 1''',
            (site,),
        ).fetchone()
        if not maker:
            continue
        maker_id, comp, exp_score = maker
        skill = min(100, comp // 2 + exp_score // 2 + 10)
        org = db.execute(
            'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
            (site,),
        ).fetchone()
        candidates = [
            bp for bp in blueprints
            if bp[4] <= ore and bp[5] <= tools and bp[6] + 20 <= treasury and bp[8] <= skill
        ]
        if not candidates:
            continue
        chosen = candidates[rng.randrange(len(candidates))]
        if _fabricate_one(db, year, seed, site, org[0] if org else None, maker_id, skill, chosen):
            built += 1
    return built


def operate_and_maintain(db, year, seed):
    """Run annual duty, wear, recharging, malfunction handling, and salvage."""
    rows = db.execute(
        '''SELECT
            p.id,
            p.blueprint,
            p.settlement,
            p.owner_person,
            p.owner_org,
            p.maker,
            p.role,
            p.tier,
            p.quality,
            p.integrity,
            p.core_charge,
            p.core_capacity,
            p.status,
            b.upkeep_cost,
            b.ore_cost,
            s.qi,
            s.shortage
        FROM spiritual_puppets p
           JOIN puppet_blueprints b ON b.id=p.blueprint
           JOIN settlements s ON s.id=p.settlement
           WHERE p.status IN ('active','idle','damaged')
           ORDER BY p.settlement,p.id'''
    ).fetchall()
    output_summary = {}
    for (pid, _bp, site, owner_p, owner_o, maker, role, tier, quality, integrity,
         charge, cap, status, upkeep, ore_cost, qi, shortage) in rows:
        rng = rng_for(seed, 'puppet-step', pid, year)

        # Reassign orphaned custody if owner organization dissolved or owner person died
        if owner_o is not None:
            alive_org = db.execute(
                'SELECT 1 FROM organizations WHERE id=? AND dissolved IS NULL', (owner_o,)
            ).fetchone()
            if not alive_org:
                new_org = db.execute(
                    'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
                    (site,),
                ).fetchone()
                if new_org:
                    db.execute('UPDATE spiritual_puppets SET owner_org=? WHERE id=?',
                               (new_org[0], pid))
                    owner_o = new_org[0]
                    db.execute(
                        '''INSERT INTO puppet_service_logs
                           (puppet,year,settlement,action,detail)
                           VALUES(?,?,?,'transferred',?)''',
                        (pid, year, site, f'Custody transferred to organization #{new_org[0]}'),
                    )
        elif owner_p is not None:
            alive_p = db.execute(
                'SELECT 1 FROM people WHERE id=? AND death IS NULL', (owner_p,)).fetchone()
            if not alive_p:
                new_org = db.execute(
                    'SELECT id FROM organizations WHERE home=? AND dissolved IS NULL ORDER BY id LIMIT 1',
                    (site,),
                ).fetchone()
                if new_org:
                    db.execute(
                        'UPDATE spiritual_puppets SET owner_person=NULL,owner_org=? WHERE id=?',
                        (new_org[0], pid),
                    )
                    owner_o = new_org[0]
                    db.execute(
                        '''INSERT INTO puppet_service_logs
                           (puppet,year,settlement,action,detail)
                           VALUES(?,?,?,'transferred',?)''',
                        (pid, year, site,
                         f'Owner deceased; custody passed to organization #{new_org[0]}'),
                    )

        # Decommission irredeemably broken constructs and recover partial ore
        if integrity <= 10:
            salvaged = max(1, ore_cost // 3)
            db.execute(
                "UPDATE spiritual_puppets SET status='decommissioned',retired_year=?,core_charge=0 WHERE id=?",
                (year, pid),
            )
            db.execute(
                'UPDATE settlement_economy SET ore=ore+? WHERE settlement=?', (salvaged, site)
            )
            db.execute(
                '''INSERT INTO puppet_service_logs
                   (puppet,year,settlement,action,output_units,detail)
                   VALUES(?,?,?,'salvaged',?,?)''',
                (pid, year, site, salvaged, f'Decommissioned; recovered {salvaged} ore'),
            )
            continue

        # Repair damaged constructs if settlement can fund upkeep
        if status == 'damaged' or integrity < 55:
            repair_cost = upkeep + 1
            if db.execute(
                '''UPDATE settlement_economy SET treasury=treasury-?,tools=tools-1
                   WHERE settlement=? AND treasury>=? AND tools>=1''',
                (repair_cost, site, repair_cost),
            ).rowcount:
                gain = min(100 - integrity, 18 + quality // 8)
                integrity += gain
                status = 'active' if charge >= upkeep * 2 else 'idle'
                db.execute(
                    '''UPDATE spiritual_puppets SET integrity=?,status=?,last_maintained=? WHERE id=?''',
                    (integrity, status, year, pid),
                )
                db.execute(
                    '''INSERT INTO puppet_service_logs
                       (puppet,year,settlement,action,wear_delta,detail)
                       VALUES(?,?,?,'repaired',?,?)''',
                    (pid, year, site, gain,
                     f'Restored {gain} integrity for {repair_cost} coin and 1 tool'),
                )

        # Recharge spirit core using local ambient qi or treasury maintenance
        if charge < cap // 2:
            qi_recharge = max(0, (qi - 25) // 4)
            paid = 0
            if qi_recharge < 8 and db.execute(
                'UPDATE settlement_economy SET treasury=treasury-? WHERE settlement=? AND treasury>=?',
                (upkeep, site, upkeep),
            ).rowcount:
                paid = 15 + tier * 5
            added = min(cap - charge, qi_recharge + paid)
            if added > 0:
                charge += added
                db.execute(
                    'UPDATE spiritual_puppets SET core_charge=?,last_maintained=? WHERE id=?',
                    (charge, year, pid),
                )
                db.execute(
                    '''INSERT INTO puppet_service_logs
                       (puppet,year,settlement,action,charge_delta,detail)
                       VALUES(?,?,?,'recharged',?,?)''',
                    (pid, year, site, added,
                     f'Recharged {added} core units (qi {qi_recharge}, paid {paid})'),
                )

        # Active operation: produce bounded domain output and incur wear/drain
        if status == 'active' and charge >= upkeep * 2 and not shortage:
            drain = max(2, upkeep * 2 + tier)
            wear = max(1, 3 + rng.randrange(4) - quality // 45)
            # Small chance of malfunction when integrity is low
            if integrity < 40 and rng.randrange(100) < 25:
                integrity = max(0, integrity - 12)
                charge = max(0, charge - drain)
                db.execute(
                    "UPDATE spiritual_puppets SET integrity=?,core_charge=?,status='damaged' WHERE id=?",
                    (integrity, charge, pid),
                )
                db.execute(
                    '''INSERT INTO puppet_service_logs
                       (puppet,year,settlement,action,wear_delta,charge_delta,detail)
                       VALUES(?,?,?,'malfunction',-12,?,?)''',
                    (pid, year, site, -drain, f'Control joint malfunctioned during {role} duty'),
                )
                continue
            charge = max(0, charge - drain)
            integrity = max(0, integrity - wear)
            units = max(1, (quality // 25) + tier)
            next_status = 'damaged' if integrity < 30 else (
                'idle' if charge < upkeep * 2 else 'active')
            db.execute(
                'UPDATE spiritual_puppets SET core_charge=?,integrity=?,status=? WHERE id=?',
                (charge, integrity, next_status, pid),
            )
            if role == 'field_tender':
                db.execute('UPDATE settlements SET food=food+? WHERE id=?', (units * 2, site))
            elif role == 'workshop_assistant':
                db.execute('UPDATE settlement_economy SET tools=tools+? WHERE settlement=?', (1, site))
            db.execute(
                '''INSERT INTO puppet_service_logs
                   (puppet,year,settlement,action,output_units,wear_delta,charge_delta,detail)
                   VALUES(?,?,?,'operated',?,?,?,?)''',
                (pid, year, site, units, -wear, -drain, f'Performed {role} duty ({units} output)'),
            )
            output_summary[(site, role)] = output_summary.get((site, role), 0) + units
    return output_summary


def active_role_bonus(db, site, role):
    """Return bounded operational bonus from active constructs of a given role at a site."""
    if not _table_exists(db, 'spiritual_puppets'):
        return 0
    row = db.execute(
        '''SELECT coalesce(sum(tier + quality/50),0) FROM spiritual_puppets
           WHERE settlement=? AND role=? AND status='active' ''',
        (site, role),
    ).fetchone()
    return min(15, row[0] if row else 0)


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'puppets-enabled'):
        return
    seed = int(world.meta('seed'))
    fabricate_new(world.db, year, seed)
    operate_and_maintain(world.db, year, seed)


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    for pid, name, role, tier, qual, integ, chg, cap, status, yr in page_rows(
        db,
        '''SELECT p.id,b.name,p.role,p.tier,p.quality,p.integrity,
                  p.core_charge,p.core_capacity,p.status,p.created_year
           FROM spiritual_puppets p JOIN puppet_blueprints b ON b.id=p.blueprint
           WHERE p.settlement=? ORDER BY p.id DESC''',
        (site,),
        page,
    ):
        print(
            f'Puppet #{pid} {name} [{status}] | role {role} | T{tier} Q{qual} '
            f'| integrity {integ}% | core {chg}/{cap} | built yr {yr}'
        )


def inspect_logs(db, puppet_id, page=1):
    """Inspect logs.

    Parameters: db, puppet_id, page.
    """
    for yr, action, out_u, w_d, c_d, detail in page_rows(
        db,
        '''SELECT year,action,output_units,wear_delta,charge_delta,detail
           FROM puppet_service_logs WHERE puppet=? ORDER BY year DESC,id DESC''',
        (puppet_id,),
        page,
    ):
        print(
            f'Year {yr} [{action}] out={out_u} wear={w_d:+d} charge={c_d:+d} | {detail}'
        )
