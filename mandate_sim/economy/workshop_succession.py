"""Guild custody preserves a workshop while a qualified successor is sought."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE workshop_custody(
    id INTEGER PRIMARY KEY, workshop INTEGER NOT NULL REFERENCES artisan_shops(id),
    guild INTEGER NOT NULL REFERENCES guilds(id), former_owner INTEGER NOT NULL REFERENCES people(id),
    opened INTEGER NOT NULL, expires INTEGER NOT NULL,
    former_capacity INTEGER NOT NULL CHECK(former_capacity>0), ended INTEGER,
    successor INTEGER REFERENCES people(id),
    outcome TEXT CHECK(outcome IN ('transferred','returned','expired','guild closed')),
    CHECK(expires>=opened), CHECK((ended IS NULL)=(outcome IS NULL)),
    CHECK((outcome IS 'transferred' OR outcome IS 'returned')=(successor IS NOT NULL))
);
CREATE UNIQUE INDEX active_workshop_custody ON workshop_custody(workshop) WHERE ended IS NULL;
CREATE INDEX workshop_custody_guild ON workshop_custody(guild,opened);
CREATE TABLE workshop_custody_costs(
    custody INTEGER NOT NULL REFERENCES workshop_custody(id), year INTEGER NOT NULL,
    funds INTEGER NOT NULL CHECK(funds>0), PRIMARY KEY(custody,year)
);
"""


def petition(db, year, shop, town, former):
    """Petition.

    Parameters: db, year, shop, town, former.
    """
    sponsor = db.execute('''SELECT
        g.id,
        a.capacity
    FROM artisan_shops a JOIN guilds g ON g.settlement=a.settlement
        WHERE a.id=? AND g.settlement=? AND g.profession='artisan' AND g.closed IS NULL AND g.treasury>=9
            AND NOT EXISTS (SELECT 1 FROM workshop_custody c WHERE c.workshop=a.id AND c.ended IS NULL)
            AND NOT EXISTS (SELECT 1 FROM workshop_custody c WHERE c.workshop=a.id AND c.ended>=?-2)
            AND (SELECT count(*) FROM workshop_custody c WHERE c.guild=g.id AND c.ended IS NULL)<2''',
                         (shop, town, year)).fetchone()
    if sponsor is None:
        return False
    guild, capacity = sponsor
    identity = db.execute('''INSERT INTO workshop_custody(workshop,guild,former_owner,opened,expires,former_capacity)
        VALUES(?,?,?,?,?,?)''', (shop, guild, former, year, year + 3, capacity)).lastrowid
    preserve(db, year, identity, guild)
    record(db, year, 'workshop_custody_opened', former,
           f'Guild #{guild} took custody of workshop #{shop}')
    return True


def preserve(db, year, identity, guild):
    """Preserve.

    Parameters: db, year, identity, guild.
    """
    if not db.execute('UPDATE guilds SET treasury=treasury-3 WHERE id=? AND treasury>=6 AND closed IS NULL',
                      (guild,)).rowcount:
        return False
    db.execute('INSERT INTO workshop_custody_costs VALUES(?,?,3)', (identity, year))
    return True


def candidate(db, year, shop, guild, town, former):
    """Candidate.

    Parameters: db, year, shop, guild, town, former.
    """
    return db.execute('''SELECT
        p.id,
        p.comprehension,
        m.standing
    FROM guild_members m
        JOIN people p ON p.id=m.person JOIN professions f ON f.person=p.id
        WHERE m.guild=? AND m.left IS NULL AND p.home=? AND p.death IS NULL AND ?-p.birth BETWEEN 23 AND 70
          AND f.profession='artisan' AND f.qualified AND m.standing>=55
          AND NOT EXISTS (SELECT 1 FROM artisan_shops a WHERE a.owner=p.id AND a.closed IS NULL AND a.id<>?)
          AND NOT EXISTS (SELECT 1 FROM away_residents a WHERE a.person=p.id)
          AND NOT EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        ORDER BY (p.id=?) DESC,m.standing DESC,p.comprehension DESC,p.id LIMIT 1''',
                      (guild, town, year, shop, former)).fetchone()


def settle(db, year):
    """Settle.

    Parameters: db, year.
    """
    queue = db.execute('''SELECT
        c.id,
        c.workshop,
        c.guild,
        c.former_owner,
        c.expires,
        c.former_capacity,
        a.settlement,
        g.closed,
        s.shortage
    FROM workshop_custody c JOIN artisan_shops a ON a.id=c.workshop
        JOIN guilds g ON g.id=c.guild JOIN settlements s ON s.id=a.settlement
        WHERE c.ended IS NULL AND c.opened<? AND NOT EXISTS (
            SELECT 1 FROM workshop_custody_costs p WHERE p.custody=c.id AND p.year=?)
        ORDER BY c.opened,c.id''', (year, year)).fetchall()
    for identity, shop, guild, former, expires, capacity, town, closed, shortage in queue:
        successor = None
        if closed is not None:
            outcome = 'guild closed'
        elif year > expires:
            outcome = 'expired'
        else:
            person = candidate(db, year, shop, guild, town, former) if not shortage else None
            if person is None:
                if preserve(db, year, identity, guild):
                    continue
                outcome = 'expired'
            else:
                successor, skill, standing = person
                outcome = 'returned' if successor == former else 'transferred'
                retained = min(capacity, max(1, 1 + (skill + standing) // 40))
                db.execute('UPDATE artisan_shops SET owner=?,capacity=? WHERE id=?',
                           (successor, retained, shop))
        if successor is None:
            db.execute('UPDATE artisan_shops SET closed=? WHERE id=?', (year, shop))
        db.execute('UPDATE workshop_custody SET ended=?,successor=?,outcome=? WHERE id=?',
                   (year, successor, outcome, identity))
        record(db, year, 'workshop_custody_' + outcome.replace(' ', '_'), successor or former,
               f'Guild custody #{identity} for workshop #{shop} {outcome}')


def inspect(db, shop):
    """Inspect.

    Parameters: db, shop.
    """
    for identity, guild, former, opened, expires, outcome, successor in db.execute('''SELECT
        id,
        guild,
        former_owner,
        opened,
        expires,
        outcome,
        successor
    FROM workshop_custody
        WHERE workshop=? ORDER BY opened DESC,id DESC LIMIT 20''', (shop,)):
        state = f'held through {expires}' if outcome is None else outcome
        if successor is not None:
            state += f' by person #{successor}'
        print(
            f'Custody #{identity} | year {opened} | guild #{guild} | former artisan #{former} | {state}')
