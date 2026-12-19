"""Follow-up care for recovered patients at local clinics."""
SCHEMA = """
CREATE TABLE clinical_followups(
    episode INTEGER PRIMARY KEY REFERENCES illness_episodes(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    healer INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    protected_until INTEGER NOT NULL CHECK(protected_until>year)
);
CREATE INDEX followup_recurrence ON clinical_followups(protected_until,episode);
"""


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    from mandate_sim.economy import labor_capacity, clinic_operations
    towns = db.execute('''SELECT
        m.settlement,
        m.doses
    FROM medicine_stock m JOIN councils c
        ON c.settlement=m.settlement WHERE m.doses>0 AND c.policy='clinics' ORDER BY m.settlement''').fetchall()
    for site, doses in towns:
        staff = db.execute('''SELECT p.id FROM people p JOIN professions f ON f.person=p.id
            WHERE p.home=? AND p.death IS NULL AND f.profession='healer'
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
              AND NOT EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
            ORDER BY f.qualified DESC,p.comprehension DESC,p.id LIMIT 8''', (site,)).fetchall()
        slots = labor_capacity.service_slots(
            db, year, (row[0] for row in staff), 'medical service', 8)
        if not slots:
            continue
        clinic_places = clinic_operations.slots(db, site, year, 'follow-up')
        base_limit = max(1, len(staff))
        service_limit = base_limit + clinic_places
        patients = db.execute('''SELECT
            e.id,
            e.resolved
        FROM illness_episodes e JOIN people p ON p.id=e.person
            JOIN treatments t ON t.episode=e.id WHERE p.home=? AND p.death IS NULL
              AND e.outcome='recovered' AND e.resolved=? AND NOT EXISTS(
                SELECT 1 FROM clinical_followups f WHERE f.episode=e.id)
              AND NOT EXISTS(SELECT 1 FROM away_residents a WHERE a.person=p.id)
            ORDER BY p.realm,e.id LIMIT ?''', (site, year - 1, min(doses, len(slots), service_limit))).fetchall()
        completed = 0
        for index, (episode, resolved) in enumerate(patients):
            provider = slots[index]
            if index >= base_limit:
                patient = db.execute(
                    'SELECT person FROM illness_episodes WHERE id=?', (episode,)).fetchone()[0]
                if not clinic_operations.admit(db, site, year, 'follow-up', episode, patient, provider):
                    continue
            db.execute('INSERT INTO clinical_followups VALUES(?,?,?,?,?)',
                       (episode, site, provider, year, resolved + 12))
            labor_capacity.record_service(
                db, year, provider, 'medical service', 'followup', episode)
            completed += 1
        if completed:
            db.execute('UPDATE medicine_stock SET doses=doses-? WHERE settlement=?', (completed, site))


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute('''SELECT
        f.year,
        f.healer,
        f.settlement,
        e.illness,
        f.protected_until
    FROM clinical_followups f JOIN illness_episodes e ON e.id=f.episode WHERE e.person=?
        ORDER BY f.year DESC,e.id DESC LIMIT 16 OFFSET ?''', (person, (page - 1) * 15)).fetchall()
    for year, healer, site, illness, until in rows[:15]:
        print(f'{year} | {illness} follow-up by #{healer} at #{site} | protection through {until}')
    if len(rows) > 15:
        print(f'More follow-ups on page {page+1}.')
