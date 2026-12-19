"""Guild-owned tool reserves for workshop capital projects."""

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE guild_tool_reserves(
    guild INTEGER PRIMARY KEY REFERENCES guilds(id),
    tools INTEGER NOT NULL CHECK(tools>=0)
);
CREATE TABLE guild_tool_movements(
    guild INTEGER NOT NULL REFERENCES guilds(id), year INTEGER NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('stocked','upgrade','returned')),
    tools INTEGER NOT NULL CHECK(tools>0), funds INTEGER NOT NULL CHECK(funds>=0),
    PRIMARY KEY(guild,year,action)
);
"""


def stock(db, year):
    """Stock.

    Parameters: db, year.
    """
    rows = db.execute('''SELECT g.id,g.settlement,g.closed,g.treasury,e.tools,
        coalesce(r.tools,0),s.shortage FROM guilds g
        JOIN settlement_economy e ON e.settlement=g.settlement
        JOIN settlements s ON s.id=g.settlement
        LEFT JOIN guild_tool_reserves r ON r.guild=g.id
        WHERE g.profession='artisan' AND (g.closed IS NULL OR r.tools>0)
        ORDER BY g.id''').fetchall()
    for guild, town, closed, funds, available, held, shortage in rows:
        if closed is not None:
            db.execute('UPDATE settlement_economy SET tools=tools+? WHERE settlement=?', (held, town))
            db.execute('UPDATE guild_tool_reserves SET tools=0 WHERE guild=?', (guild,))
            db.execute("INSERT INTO guild_tool_movements VALUES(?,?,'returned',?,0)",
                       (guild, year, held))
        elif not shortage and (guild + year) % 3 == 0:
            quantity = min(3, 8 - held, max(0, available - 12), max(0, funds - 16) // 2)
            if quantity <= 0:
                continue
            cost = quantity * 2
            db.execute('UPDATE guilds SET treasury=treasury-? WHERE id=?', (cost, guild))
            db.execute('UPDATE settlement_economy SET tools=tools-?,treasury=treasury+? WHERE settlement=?',
                       (quantity, cost, town))
            db.execute('''INSERT INTO guild_tool_reserves VALUES(?,?)
                ON CONFLICT(guild) DO UPDATE SET tools=tools+excluded.tools''', (guild, quantity))
            db.execute("INSERT INTO guild_tool_movements VALUES(?,?,'stocked',?,?)",
                       (guild, year, quantity, cost))
            record(db, year, 'guild_tools_stocked', None,
                   f'Guild #{guild} bought {quantity} tools for its reserve')


def available(db, guild):
    """Available.

    Parameters: db, guild.
    """
    row = db.execute('SELECT tools FROM guild_tool_reserves WHERE guild=?', (guild,)).fetchone()
    return row[0] if row else 0


def draw(db, year, guild, quantity):
    """Draw.

    Parameters: db, year, guild, quantity.
    """
    if quantity <= 0:
        return
    if not db.execute('UPDATE guild_tool_reserves SET tools=tools-? WHERE guild=? AND tools>=?',
                      (quantity, guild, quantity)).rowcount:
        raise RuntimeError(f'Tool reserve for guild #{guild} changed before payment')
    db.execute("""INSERT INTO guild_tool_movements VALUES(?,?,'upgrade',?,0)
        ON CONFLICT(guild,year,action) DO UPDATE SET tools=tools+excluded.tools""", (guild, year, quantity))


def inspect(db, guild):
    """Inspect.

    Parameters: db, guild.
    """
    print(f'Guild #{guild} tool reserve | {available(db,guild)} available')
    for year, action, tools, funds in db.execute('''SELECT
        year,
        action,
        tools,
        funds
    FROM guild_tool_movements
        WHERE guild=? ORDER BY year DESC,action LIMIT 20''', (guild,)):
        print(f'Year {year} | {action} | {tools} tools | {funds} funds')
