"""Evidence-based stages for persistent personal aspirations."""
from mandate_sim.society import aspirations

SCHEMA = """
CREATE TABLE intention_stages(
    aspiration INTEGER PRIMARY KEY REFERENCES aspirations(id), stage TEXT NOT NULL,
    task TEXT NOT NULL, reviewed INTEGER NOT NULL, progress INTEGER NOT NULL CHECK(progress BETWEEN 0 AND 100)
);
CREATE TABLE intention_transitions(
    aspiration INTEGER NOT NULL REFERENCES aspirations(id), year INTEGER NOT NULL,
    stage TEXT NOT NULL, task TEXT NOT NULL, progress INTEGER NOT NULL,
    evidence TEXT NOT NULL, PRIMARY KEY(aspiration,year)
);
"""

TASKS = {
    'create a technique': ('research', 'practice', 'research'),
    'preserve a method': ('practice', 'preserve', 'preserve'),
    'lead a community': ('seek_affiliation', 'livelihood', 'seek_affiliation'),
    'educate a successor': ('livelihood', 'seek_affiliation', 'livelihood'),
    'support a household': ('livelihood', 'livelihood', 'livelihood'),
    'master a technique': ('practice', 'research', 'practice'),
    'learn in another town': ('apprentice', 'seek_affiliation', 'apprentice'),
}


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    rows = db.execute("""SELECT
        a.id,
        a.person,
        a.goal,
        a.chosen,
        s.stage
    FROM aspirations a
        LEFT JOIN intention_stages s ON s.aspiration=a.id WHERE a.resolved IS NULL ORDER BY a.id""").fetchall()
    for identity, person, goal, chosen, prior in rows:
        progress, evidence = aspirations.measure(db, person, goal, chosen)
        stage = 'completion' if progress >= 100 else 'consolidation' if progress >= 65 else (
            'development' if progress >= 25 else 'preparation')
        index = 0 if stage == 'preparation' else 1 if stage == 'development' else 2
        task = TASKS[goal][index]
        db.execute("""INSERT INTO intention_stages VALUES(?,?,?,?,?) ON CONFLICT(aspiration) DO UPDATE SET
            stage=excluded.stage,task=excluded.task,reviewed=excluded.reviewed,progress=excluded.progress""",
                   (identity, stage, task, year, progress))
        if prior != stage:
            db.execute('INSERT INTO intention_transitions VALUES(?,?,?,?,?,?)',
                       (identity, year, stage, task, progress, evidence))


def preference(db, person, task):
    """Preference.

    Parameters: db, person, task.
    """
    row = db.execute("""SELECT
        s.stage,
        s.task,
        a.drive
    FROM intention_stages s JOIN aspirations a ON a.id=s.aspiration
        WHERE a.person=? AND a.resolved IS NULL""", (person,)).fetchone()
    if not row or row[1] != task or row[0] == 'completion':
        return 0
    return min(8, 2 + row[2] // 18)


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    if not 1 <= page <= 1000000:
        raise ValueError('Invalid page')
    rows = db.execute("""SELECT
        t.year,
        a.goal,
        t.stage,
        t.task,
        t.progress,
        t.evidence
    FROM intention_transitions t
        JOIN aspirations a ON a.id=t.aspiration WHERE a.person=? ORDER BY t.year DESC,a.id DESC
        LIMIT 16 OFFSET ?""", (person, (page - 1) * 15)).fetchall()
    for year, goal, stage, task, progress, evidence in rows[:15]:
        print(f'{year} | {goal} | {stage} {progress}% | {task} | {evidence}')
    if len(rows) > 15:
        print(f'More transitions on page {page+1}.')
