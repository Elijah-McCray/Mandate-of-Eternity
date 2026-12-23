"""Spirit-beast bonding, husbandry upkeep and mutual symbiotic cultivation.

Implements Section 100 of the Mandate of Eternity specification:
- Persistent handler-to-spirit-beast symbiotic bonds with trust and resonance
- Annual feeding/upkeep budgets paid from settlement stores
- Mutual cultivation progress bonuses when bond resonance matures
- Clean bond closure on handler death or beast loss without orphaned records
- Paginated observer inspection for active and historical bonds
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE beast_bonds(
    id INTEGER PRIMARY KEY,
    beast INTEGER NOT NULL REFERENCES spirit_beasts(id),
    handler INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    formed_year INTEGER NOT NULL,
    ended_year INTEGER,
    end_reason TEXT,
    trust INTEGER NOT NULL CHECK(trust BETWEEN 0 AND 100),
    resonance INTEGER NOT NULL CHECK(resonance BETWEEN 0 AND 100),
    status TEXT NOT NULL CHECK(status IN ('active','strained','ended'))
);
CREATE UNIQUE INDEX one_active_beast_bond ON beast_bonds(beast) WHERE ended_year IS NULL;
CREATE INDEX beast_bonds_by_handler ON beast_bonds(handler,status,id);
CREATE INDEX beast_bonds_by_site ON beast_bonds(settlement,status,id);
CREATE TABLE beast_bond_years(
    bond INTEGER NOT NULL REFERENCES beast_bonds(id),
    year INTEGER NOT NULL,
    feed_paid INTEGER NOT NULL CHECK(feed_paid>=0),
    trust_delta INTEGER NOT NULL,
    resonance_delta INTEGER NOT NULL,
    handler_bonus INTEGER NOT NULL DEFAULT 0,
    beast_bonus INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(bond,year)
);
"""


GUIDANCE_SCHEMA = """
CREATE TABLE expedition_beast_guides(
    expedition INTEGER PRIMARY KEY REFERENCES expeditions(id),
    beast INTEGER NOT NULL REFERENCES spirit_beasts(id),
    handler INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    bonus INTEGER NOT NULL CHECK(bonus BETWEEN 1 AND 6)
);
"""


def assistance(db, year, expedition, home, team):
    """Assistance.

    Parameters: db, year, expedition, home, team.
    """
    prior = db.execute('SELECT bonus FROM expedition_beast_guides WHERE expedition=?',
                       (expedition,)).fetchone()
    if prior:
        return prior[0]
    members = [row[0] for row in team]
    if not members:
        return 0
    placeholders = ','.join('?' for _ in members)
    row = db.execute(f"""SELECT b.beast,b.handler,b.trust,coalesce(d.skill,0)
        FROM beast_bonds b JOIN spirit_beasts s ON s.id=b.beast
        LEFT JOIN beast_disciplines d ON d.beast=b.beast
        WHERE b.handler IN ({placeholders}) AND b.ended_year IS NULL
          AND s.passed IS NULL AND s.settlement=? AND b.trust>=25
        ORDER BY b.trust DESC,coalesce(d.skill,0) DESC,b.id LIMIT 1""",
                     (*members, home)).fetchone()
    if not row:
        return 0
    beast, handler, trust, skill = row
    bonus = min(6, 1 + trust // 25 + skill // 40)
    db.execute('INSERT INTO expedition_beast_guides VALUES(?,?,?,?,?)',
               (expedition, beast, handler, year, bonus))
    if skill >= 40:
        db.execute('INSERT INTO beast_discipline_guidance VALUES(?,?,?,?)',
                   (expedition, beast, skill, min(3, skill // 40)))
    return bonus


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def form_bonds(db, year, seed):
    """Pair living unbonded spirit beasts with suitable local handlers."""
    if not _table_exists(db, 'spirit_beasts'):
        return 0
    beasts = db.execute(
        '''SELECT
            b.id,
            b.settlement,
            b.species
        FROM spirit_beasts b
           WHERE b.passed IS NULL
             AND NOT EXISTS (SELECT 1 FROM beast_bonds x WHERE x.beast=b.id AND x.ended_year IS NULL)
           ORDER BY b.id LIMIT 10'''
    ).fetchall()
    formed = 0
    for bid, site, species in beasts:
        rng = rng_for(seed, 'beast-bond', bid, year)
        if rng.randrange(100) >= 30:
            continue
        handler = db.execute(
            '''SELECT
                p.id,
                p.comprehension,
                p.loyalty
            FROM people p
               WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=16
                 AND (SELECT count(*) FROM beast_bonds x
                      WHERE x.handler=p.id AND x.ended_year IS NULL)<2
               ORDER BY p.realm DESC,p.loyalty DESC,p.id LIMIT 1''',
            (site, year),
        ).fetchone()
        if not handler:
            continue
        hid, comp, loy = handler
        init_trust = max(20, min(60, 25 + loy // 3 + rng.randrange(-5, 8)))
        init_res = max(5, min(35, 10 + comp // 6))
        bond_id = db.execute(
            '''INSERT INTO beast_bonds
            (beast,handler,settlement,formed_year,trust,resonance,status)
            VALUES(?,?,?,?,?,?,'active')''',
            (bid, hid, site, year, init_trust, init_res),
        ).lastrowid
        record(
            db, year, 'beast_bond_formed', hid,
            f'Formed symbiotic bond #{bond_id} with {species} #{bid} at settlement #{site}',
        )
        formed += 1
    return formed


def step_bonds(db, year):
    """Settle upkeep, trust/resonance evolution, mutual cultivation bonuses, and closures."""
    if not _table_exists(db, 'spirit_beasts'):
        return 0
    rows = db.execute(
        '''SELECT
            x.id,
            x.beast,
            x.handler,
            x.settlement,
            x.trust,
            x.resonance,
            x.status,
            p.death,
            p.realm,
            b.passed,
            s.shortage
        FROM beast_bonds x
           JOIN people p ON p.id=x.handler
           JOIN spirit_beasts b ON b.id=x.beast
           JOIN settlements s ON s.id=x.settlement
           WHERE x.ended_year IS NULL
             AND NOT EXISTS (SELECT 1 FROM beast_bond_years y WHERE y.bond=x.id AND y.year=?)
           ORDER BY x.id''', (year,)
    ).fetchall()
    updated = 0
    for bond_id, bid, hid, site, trust, res, status, p_death, realm, b_dead, shortage in rows:
        if p_death is not None or b_dead is not None:
            reason = 'handler died' if p_death is not None else 'beast lost'
            db.execute(
                "UPDATE beast_bonds SET ended_year=?,end_reason=?,status='ended' WHERE id=?",
                (year, reason, bond_id),
            )
            record(db, year, 'beast_bond_ended', hid,
                   f'Bond #{bond_id} with beast #{bid} ended: {reason}')
            continue
        feed_cost = 2
        fed = bool(not shortage and db.execute(
            'UPDATE settlements SET food=food-? WHERE id=? AND food>=?',
            (feed_cost, site, feed_cost),
        ).rowcount)
        t_delta = 3 if fed else -6
        r_delta = 2 if (fed and trust >= 50) else (-2 if not fed else 0)
        new_trust = max(0, min(100, trust + t_delta))
        new_res = max(0, min(100, res + r_delta))
        new_status = 'strained' if new_trust < 25 else 'active'
        handler_bonus = (new_res // 25) if (fed and new_status == 'active' and realm < 10) else 0
        beast_bonus = (new_res // 20) if (fed and new_status == 'active') else 0
        if handler_bonus:
            db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10',
                       (handler_bonus, hid))
        if beast_bonus and _table_exists(db, 'spirit_beast_training'):
            db.execute(
                'UPDATE spirit_beast_training SET qi_progress=min(999,qi_progress+?) WHERE beast=?',
                (beast_bonus, bid),
            )
        db.execute(
            'UPDATE beast_bonds SET trust=?,resonance=?,status=? WHERE id=?',
            (new_trust, new_res, new_status, bond_id),
        )
        db.execute(
            '''INSERT INTO beast_bond_years
               (bond,year,feed_paid,trust_delta,resonance_delta,handler_bonus,beast_bonus)
               VALUES(?,?,?,?,?,?,?)''',
            (bond_id, year, feed_cost if fed else 0, t_delta, r_delta, handler_bonus, beast_bonus),
        )
        updated += 1
    return updated


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'symbiosis-enabled'):
        return
    seed = int(world.meta('seed'))
    form_bonds(world.db, year, seed)
    step_bonds(world.db, year)


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    for bond_id, bid, site, formed, ended, trust, res, status, reason in page_rows(
        db,
        '''SELECT id,beast,settlement,formed_year,ended_year,trust,resonance,status,end_reason
           FROM beast_bonds WHERE handler=? ORDER BY id DESC''',
        (person,),
        page,
    ):
        tail = f' | ended yr {ended} ({reason})' if ended is not None else ''
        print(
            f'Bond #{bond_id} beast #{bid} [{status}] | site #{site} | formed yr {formed} '
            f'| trust {trust} | resonance {res}{tail}'
        )
