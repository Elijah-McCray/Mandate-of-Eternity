"""Material custody and staged civic construction, including abandoned sites."""

from mandate_sim.world import provenance

SCHEMA = """
CREATE TABLE construction_sites(
    project INTEGER PRIMARY KEY REFERENCES civic_projects(id), progress INTEGER NOT NULL CHECK(progress BETWEEN 0 AND 100),
    observed INTEGER NOT NULL, updated INTEGER NOT NULL, state TEXT NOT NULL CHECK(state IN ('active','complete','abandoned'))
);
CREATE TABLE construction_materials(
    project INTEGER NOT NULL REFERENCES construction_sites(project), material TEXT NOT NULL CHECK(material IN ('ore','tools')),
    initial INTEGER NOT NULL CHECK(initial>=0), available INTEGER NOT NULL CHECK(available>=0),
    installed INTEGER NOT NULL DEFAULT 0 CHECK(installed>=0), returned INTEGER NOT NULL DEFAULT 0 CHECK(returned>=0),
    lost INTEGER NOT NULL DEFAULT 0 CHECK(lost>=0), PRIMARY KEY(project,material),
    CHECK(initial=available+installed+returned+lost)
);
CREATE TABLE construction_work(
    project INTEGER NOT NULL REFERENCES construction_sites(project), year INTEGER NOT NULL,
    before INTEGER NOT NULL, after INTEGER NOT NULL, wages INTEGER NOT NULL CHECK(wages>=0),
    reason TEXT NOT NULL, PRIMARY KEY(project,year), CHECK(after>=before)
);
CREATE TABLE construction_events(
    project INTEGER NOT NULL REFERENCES civic_projects(id), event INTEGER NOT NULL UNIQUE REFERENCES events(id),
    stage TEXT NOT NULL, PRIMARY KEY(project,event)
);
"""


def record_stage(db, project, year, kind, person, detail, stage):
    """Record stage.

    Parameters: db, project, year, kind, person, detail, stage.
    """
    prior = db.execute('''SELECT event FROM construction_events WHERE project=? ORDER BY event DESC LIMIT 1''',
                       (project,)).fetchone()
    event = provenance.record_after(db, year, kind, person, detail,
                                    ((prior[0], 'construction ' + stage),) if prior else ())
    db.execute('INSERT INTO construction_events VALUES(?,?,?)', (project, event, stage))
    return event


def observe(db, project, year, ore, tools):
    """Observe.

    Parameters: db, project, year, ore, tools.
    """
    db.execute('INSERT OR IGNORE INTO construction_sites VALUES(?,0,?,?,\'active\')',
               (project, year, year))
    for material, amount in (('ore', ore), ('tools', tools)):
        db.execute('''INSERT OR IGNORE INTO construction_materials(project,material,initial,available)
            VALUES(?,?,?,?)''', (project, material, amount, amount))


def advance(db, year):
    """Advance.

    Parameters: db, year.
    """
    projects = db.execute('''SELECT p.id,p.started,p.due,p.ore,p.tools,s.shortage,
        EXISTS(SELECT 1 FROM disasters d WHERE d.settlement=s.id AND d.resolved IS NULL AND d.intensity>=55)
        FROM civic_projects p JOIN settlements s ON s.id=p.settlement WHERE p.state='building' ORDER BY p.id''').fetchall()
    for project, started, due, ore, tools, shortage, hazard in projects:
        observe(db, project, year, ore, tools)
        if started >= year:
            continue
        progress, updated, state = db.execute('SELECT progress,updated,state FROM construction_sites WHERE project=?',
                                              (project,)).fetchone()
        if state != 'active' or db.execute('SELECT 1 FROM construction_work WHERE project=? AND year=?',
                                           (project, year)).fetchone():
            continue
        wages = db.execute('SELECT coalesce(sum(amount),0) FROM project_wages WHERE project=? AND year=?',
                           (project, year)).fetchone()[0]
        if shortage or hazard:
            gain = 0
            reason = 'shortage' if shortage else 'disaster'
        elif not wages:
            gain = 0
            reason = 'no funded crew'
        else:
            # Partial crews deliver a fraction of the scope. Extending the due
            # date cannot make an unchanged amount of paid work worth less.
            allocated, paid = db.execute('''SELECT
                allocated,
                paid
            FROM project_labor_budgets
                WHERE project=?''', (project,)).fetchone()
            remaining_budget = max(wages, allocated - paid + wages)
            gain = (100 - progress) * wages // remaining_budget
            if progress < 100:
                gain = max(1, gain)
            reason = 'crew work'
        after = min(100, progress + gain)
        for material, initial, available in db.execute('''SELECT
            material,
            initial,
            available
        FROM construction_materials
            WHERE project=?''', (project,)).fetchall():
            target = initial * after // 100
            installed = db.execute('SELECT installed FROM construction_materials WHERE project=? AND material=?',
                                   (project, material)).fetchone()[0]
            take = min(available, max(0, target - installed))
            db.execute('''UPDATE construction_materials SET available=available-?,installed=installed+?
                WHERE project=? AND material=?''', (take, take, project, material))
        db.execute('UPDATE construction_sites SET progress=?,updated=? WHERE project=?',
                   (after, year, project))
        db.execute('INSERT INTO construction_work VALUES(?,?,?,?,?,?)',
                   (project, year, progress, after, wages, reason))


def complete(db, project):
    """Complete.

    Parameters: db, project.
    """
    db.execute("UPDATE construction_sites SET state='complete',progress=100 WHERE project=?", (project,))
    db.execute('''UPDATE construction_materials SET installed=installed+available,available=0 WHERE project=?''',
               (project,))


def abandon(db, project, town):
    """Abandon.

    Parameters: db, project, town.
    """
    db.execute("UPDATE construction_sites SET state='abandoned' WHERE project=?", (project,))
    recovered = {}
    for material, available, installed in db.execute('''SELECT
        material,
        available,
        installed
    FROM construction_materials
        WHERE project=?''', (project,)).fetchall():
        salvage = available + installed // 3
        loss = installed - installed // 3
        db.execute('''UPDATE construction_materials SET available=0,installed=0,returned=returned+?,lost=lost+?
            WHERE project=? AND material=?''', (salvage, loss, project, material))
        recovered[material] = salvage
    db.execute('UPDATE settlement_economy SET ore=ore+?,tools=tools+? WHERE settlement=?',
               (recovered.get('ore', 0), recovered.get('tools', 0), town))


def inspect(db, project, page=1):
    """Inspect.

    Parameters: db, project, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    row = db.execute(
        'SELECT progress,observed,updated,state FROM construction_sites WHERE project=?', (project,)).fetchone()
    if not row:
        print('No construction record.')
        return
    print(f'Project #{project} | {row[0]}% | first observed {row[1]} | updated {row[2]} | {row[3]}')
    for material, initial, available, installed, returned, lost in db.execute('''SELECT
        material,
        initial,
        available,
        installed,
        returned,
        lost
    FROM construction_materials WHERE project=? ORDER BY material''', (project,)):
        print(f'  {material}: {initial} reserved, {available} on site, {installed} installed, {returned} returned, {lost} lost')
    for year, before, after, wages, reason in db.execute('''SELECT
        year,
        before,
        after,
        wages,
        reason
    FROM construction_work
        WHERE project=? ORDER BY year DESC LIMIT 15 OFFSET ?''', (project, (page - 1) * 15)):
        print(f'  {year}: {before}->{after}% | wages {wages} | {reason}')
