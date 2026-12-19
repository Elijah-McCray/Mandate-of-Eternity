"""Inspect a disaster's documented protection, damage and recovery chain."""


def inspect(db, disaster):
    """Inspect.

    Parameters: db, disaster.
    """
    row = db.execute('''SELECT
        id,
        settlement,
        kind,
        began,
        resolved,
        intensity
    FROM disasters WHERE id=?''',
                     (disaster,)).fetchone()
    if not row:
        print('No such disaster.')
        return
    identity, site, kind, began, resolved, intensity = row
    print(f'Disaster #{identity} | {kind} | settlement #{site} | intensity {intensity} '
          f'| began {began} | resolved {resolved if resolved is not None else "active"}')
    entries = []
    for year, damage in db.execute('''SELECT
        year,
        damage
    FROM climate_years
            WHERE disaster=? AND settlement=? ORDER BY year''', (identity, site)):
        entries.append((year, 0, f'Recorded infrastructure damage {damage}'))
    for year, name, prevented in db.execute('''SELECT
        a.year,
        d.kind,
        a.prevented
    FROM civil_defense_actions a
            JOIN civil_defenses d ON d.id=a.defense WHERE a.disaster=? ORDER BY a.year,d.id''', (identity,)):
        entries.append((year, 1, f'{name} prevented {prevented} damage'))
    site_record = db.execute(
        'SELECT opened,finished FROM reconstruction_sites WHERE disaster=?', (identity,)).fetchone()
    if site_record:
        entries.append((site_record[0], 2, 'Reconstruction opened'))
        if site_record[1] is not None:
            entries.append((site_record[1], 5, 'Reconstruction completed'))
    for year, donor, wood, tools, relation in db.execute('''SELECT
        year,
        donor,
        wood,
        tools,
        relation
    FROM recovery_shipments WHERE disaster=? ORDER BY year,id''', (identity,)):
        entries.append(
            (year, 3, f'Assistance from #{donor} through {relation} | wood {wood}, tools {tools}'))
    for year, units, funds, wood, tools in db.execute('''SELECT
        year,
        units,
        funds,
        wood,
        tools
    FROM reconstruction_work WHERE disaster=? ORDER BY year''', (identity,)):
        entries.append(
            (year, 4, f'Restored {units} infrastructure | spent {funds} coins, {wood} wood, {tools} tools'))
    for year, _, description in sorted(entries):
        print(f'{year} | {description}')
    if not entries:
        print('No linked protection or recovery records.')
