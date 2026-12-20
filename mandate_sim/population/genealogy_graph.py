"""Multi-generation genealogy summary and lineage-continuity analyzer.

Implements Section 009 of the Mandate of Eternity specification:
- Computes settlement-level demographic snapshots: living cohorts (youth, adult,
  elder), active cultivators, median/max age, and recorded memorial ratios.
- Tracks continuity risk when elder ratios climb without youth replacement.
- Purely additive and read-safe against existing `people` tables.
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE demographic_snapshots(
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    living_total INTEGER NOT NULL CHECK(living_total>=0),
    youth_count INTEGER NOT NULL CHECK(youth_count>=0),
    adult_count INTEGER NOT NULL CHECK(adult_count>=0),
    elder_count INTEGER NOT NULL CHECK(elder_count>=0),
    cultivator_count INTEGER NOT NULL CHECK(cultivator_count>=0),
    max_age INTEGER NOT NULL CHECK(max_age>=0),
    continuity TEXT NOT NULL CHECK(continuity IN ('growing','stable','aging','declining')),
    PRIMARY KEY(settlement,year)
);
CREATE INDEX demo_snap_by_year ON demographic_snapshots(year DESC,settlement);
CREATE TABLE kinship_links(
    first_person INTEGER NOT NULL REFERENCES people(id),
    second_person INTEGER NOT NULL REFERENCES people(id),
    relation TEXT NOT NULL CHECK(relation IN ('parent','child','sibling','grandparent','grandchild','aunt_uncle','niece_nephew','cousin')),
    degree INTEGER NOT NULL CHECK(degree BETWEEN 1 AND 4),
    evidence_kind TEXT NOT NULL CHECK(evidence_kind IN ('recorded_parentage','shared_parent','ancestry_path')),
    recorded_year INTEGER NOT NULL,
    PRIMARY KEY(first_person,second_person,relation)
);
CREATE INDEX kinship_links_by_second ON kinship_links(second_person,relation,degree);
CREATE TABLE legal_family_memberships(
    id INTEGER PRIMARY KEY,
    child INTEGER NOT NULL REFERENCES people(id),
    guardian INTEGER REFERENCES people(id),
    household INTEGER REFERENCES households(id),
    placement INTEGER REFERENCES care_placements(id),
    began_year INTEGER NOT NULL,
    ended_year INTEGER,
    kind TEXT NOT NULL CHECK(kind IN ('kinship_care','foster_care','public_care','adoption')),
    status TEXT NOT NULL CHECK(status IN ('active','ended')),
    CHECK(guardian IS NULL OR guardian<>child)
);
CREATE UNIQUE INDEX one_active_legal_family ON legal_family_memberships(child)
    WHERE status='active';
CREATE INDEX legal_family_by_guardian ON legal_family_memberships(guardian,status,began_year DESC);
CREATE INDEX legal_family_by_child ON legal_family_memberships(child,began_year DESC);
CREATE TABLE lineage_branches(
    id INTEGER PRIMARY KEY,
    founder INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER REFERENCES settlements(id),
    first_recorded_year INTEGER NOT NULL,
    last_recorded_year INTEGER NOT NULL,
    living_descendants INTEGER NOT NULL DEFAULT 0 CHECK(living_descendants>=0),
    generations INTEGER NOT NULL DEFAULT 1 CHECK(generations>0),
    continuity TEXT NOT NULL CHECK(continuity IN ('continuing','fragile','ended')),
    UNIQUE(founder)
);
CREATE INDEX lineage_branches_by_site ON lineage_branches(settlement,continuity,living_descendants DESC);
CREATE TABLE lineage_observations(
    branch INTEGER NOT NULL REFERENCES lineage_branches(id),
    year INTEGER NOT NULL,
    living_descendants INTEGER NOT NULL CHECK(living_descendants>=0),
    generations INTEGER NOT NULL CHECK(generations>0),
    continuity TEXT NOT NULL CHECK(continuity IN ('continuing','fragile','ended')),
    PRIMARY KEY(branch,year)
);
"""


def _classify_continuity(total, youth, elder):
    if total == 0:
        return 'declining'
    youth_pct = (youth * 100) // total
    elder_pct = (elder * 100) // total
    if youth_pct >= 28 and elder_pct <= 22:
        return 'growing'
    if elder_pct >= 35 or youth_pct < 12:
        return 'declining'
    if elder_pct >= 26:
        return 'aging'
    return 'stable'


def _has_table(db, name):
    return bool(db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone())


def refresh_kinship(db, year):
    """Materialize close, evidenced kin links without inventing ancestry.

    The people table remains authoritative.  This table is a sparse read model:
    it contains only relationships provable from parent pointers, making it safe
    for household rules, inheritance, and NPC social reasoning.
    """
    db.execute(
        '''INSERT OR IGNORE INTO kinship_links
           (first_person,second_person,relation,degree,evidence_kind,recorded_year)
           SELECT parent,id,'parent',1,'recorded_parentage',?
           FROM (
             SELECT id,mother AS parent FROM people WHERE mother IS NOT NULL
             UNION ALL SELECT id,father FROM people WHERE father IS NOT NULL
           ) WHERE parent<>id''', (year,)
    )
    db.execute(
        '''INSERT OR IGNORE INTO kinship_links
           (first_person,second_person,relation,degree,evidence_kind,recorded_year)
           SELECT id,parent,'child',1,'recorded_parentage',?
           FROM (
             SELECT id,mother AS parent FROM people WHERE mother IS NOT NULL
             UNION ALL SELECT id,father FROM people WHERE father IS NOT NULL
           ) WHERE parent<>id''', (year,)
    )
    db.execute(
        '''INSERT OR IGNORE INTO kinship_links
           (first_person,second_person,relation,degree,evidence_kind,recorded_year)
           SELECT a.id,b.id,'sibling',2,'shared_parent',?
           FROM people a JOIN people b ON a.id<b.id
           WHERE (a.mother IS NOT NULL AND a.mother=b.mother)
              OR (a.father IS NOT NULL AND a.father=b.father)''', (year,)
    )
    db.execute(
        '''INSERT OR IGNORE INTO kinship_links
           (first_person,second_person,relation,degree,evidence_kind,recorded_year)
           SELECT b.id,a.id,'sibling',2,'shared_parent',?
           FROM people a JOIN people b ON a.id<b.id
           WHERE (a.mother IS NOT NULL AND a.mother=b.mother)
              OR (a.father IS NOT NULL AND a.father=b.father)''', (year,)
    )
    # Grandparents and avuncular ties are derived from two actual parent edges.
    db.execute(
        '''INSERT OR IGNORE INTO kinship_links
           (first_person,second_person,relation,degree,evidence_kind,recorded_year)
           SELECT gp.id,c.id,'grandparent',2,'ancestry_path',?
           FROM people c JOIN people p ON p.id IN (c.mother,c.father)
           JOIN people gp ON gp.id IN (p.mother,p.father) WHERE gp.id<>c.id''', (year,)
    )
    db.execute(
        '''INSERT OR IGNORE INTO kinship_links
           (first_person,second_person,relation,degree,evidence_kind,recorded_year)
           SELECT c.id,gp.id,'grandchild',2,'ancestry_path',?
           FROM people c JOIN people p ON p.id IN (c.mother,c.father)
           JOIN people gp ON gp.id IN (p.mother,p.father) WHERE gp.id<>c.id''', (year,)
    )
    db.execute(
        '''INSERT OR IGNORE INTO kinship_links
           (first_person,second_person,relation,degree,evidence_kind,recorded_year)
           SELECT sib.id,c.id,'aunt_uncle',3,'ancestry_path',?
           FROM people c JOIN people p ON p.id IN (c.mother,c.father)
           JOIN people sib ON (sib.mother=p.mother OR sib.father=p.father) AND sib.id<>p.id
           WHERE sib.id<>c.id''', (year,)
    )
    db.execute(
        '''INSERT OR IGNORE INTO kinship_links
           (first_person,second_person,relation,degree,evidence_kind,recorded_year)
           SELECT c.id,sib.id,'niece_nephew',3,'ancestry_path',?
           FROM people c JOIN people p ON p.id IN (c.mother,c.father)
           JOIN people sib ON (sib.mother=p.mother OR sib.father=p.father) AND sib.id<>p.id
           WHERE sib.id<>c.id''', (year,)
    )


def refresh_legal_families(db, year):
    """Mirror recorded care placements without ever rewriting biology."""
    if not _has_table(db, 'care_placements'):
        return
    placements = db.execute(
        '''SELECT id,person,guardian,household,began,ended,reason
           FROM care_placements ORDER BY id'''
    ).fetchall()
    kinds = {'kinship': 'kinship_care', 'foster': 'foster_care',
             'public': 'public_care', 'adoption': 'adoption'}
    for placement, child, guardian, household, began, ended, reason in placements:
        kind, status = kinds.get(reason, 'foster_care'), ('ended' if ended is not None else 'active')
        existing = db.execute(
            'SELECT id FROM legal_family_memberships WHERE placement=?', (placement,)
        ).fetchone()
        if existing:
            db.execute('''UPDATE legal_family_memberships
                          SET guardian=?,household=?,ended_year=?,kind=?,status=? WHERE id=?''',
                       (guardian, household, ended, kind, status, existing[0]))
            continue
        if status == 'active':
            # Enforce one live legal household without losing completed history.
            db.execute("UPDATE legal_family_memberships SET status='ended',ended_year=? "
                       "WHERE child=? AND status='active'", (began, child))
        db.execute('''INSERT INTO legal_family_memberships
                      (child,guardian,household,placement,began_year,ended_year,kind,status)
                      VALUES(?,?,?,?,?,?,?,?)''',
                   (child, guardian, household, placement, began, ended, kind, status))


def refresh_lineages(db, year):
    """Track real descendant branches rooted at recorded parents.

    A branch starts at someone with a recorded child.  Recursive traversal is
    bounded to prevent malformed historical data from creating an infinite
    lineage; no missing parent is inferred.
    """
    founders = db.execute(
        '''SELECT DISTINCT parent FROM (
             SELECT mother AS parent FROM people WHERE mother IS NOT NULL
             UNION SELECT father FROM people WHERE father IS NOT NULL
           ) ORDER BY parent'''
    ).fetchall()
    for (founder,) in founders:
        row = db.execute(
            '''WITH RECURSIVE descent(id,generation,path) AS (
                 SELECT ?,0,printf('/%d/',?)
                 UNION ALL
                 SELECT p.id,d.generation+1,d.path||p.id||'/'
                 FROM people p JOIN descent d ON p.mother=d.id OR p.father=d.id
                 WHERE d.generation<12 AND instr(d.path,printf('/%d/',p.id))=0
               )
               SELECT coalesce(sum(p.death IS NULL),0),max(descent.generation),
                      (SELECT home FROM people WHERE id=?)
               FROM descent JOIN people p ON p.id=descent.id''',
            (founder, founder, founder),
        ).fetchone()
        living, generations, home = row
        # The founder itself is present in descent; a lone living founder is not
        # a continuing descendant branch.
        descendants = max(0, living - (1 if db.execute(
            'SELECT death IS NULL FROM people WHERE id=?', (founder,)
        ).fetchone()[0] else 0))
        status = 'continuing' if descendants >= 2 else 'fragile' if descendants else 'ended'
        db.execute(
            '''INSERT INTO lineage_branches
               (founder,settlement,first_recorded_year,last_recorded_year,living_descendants,generations,continuity)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(founder) DO UPDATE SET settlement=excluded.settlement,
                 last_recorded_year=excluded.last_recorded_year,living_descendants=excluded.living_descendants,
                 generations=excluded.generations,continuity=excluded.continuity''',
            (founder, home, year, year, descendants, max(1, generations + 1), status),
        )
        branch = db.execute('SELECT id FROM lineage_branches WHERE founder=?', (founder,)).fetchone()[0]
        db.execute(
            '''INSERT INTO lineage_observations(branch,year,living_descendants,generations,continuity)
               VALUES(?,?,?,?,?) ON CONFLICT(branch,year) DO UPDATE SET
                 living_descendants=excluded.living_descendants,generations=excluded.generations,
                 continuity=excluded.continuity''',
            (branch, year, descendants, max(1, generations + 1), status),
        )


def step_demographics(db, year):
    """Record multi-cohort demographic snapshots every 2 years."""
    refresh_kinship(db, year)
    refresh_legal_families(db, year)
    refresh_lineages(db, year)
    if year % 2 != 0:
        return
    sites = db.execute('SELECT id FROM settlements ORDER BY id').fetchall()
    for (site,) in sites:
        row = db.execute(
            '''SELECT
                 count(*),
                 coalesce(sum(CASE WHEN (?-birth)<18 THEN 1 ELSE 0 END),0),
                 coalesce(sum(CASE WHEN (?-birth) BETWEEN 18 AND 54 THEN 1 ELSE 0 END),0),
                 coalesce(sum(CASE WHEN (?-birth)>=55 THEN 1 ELSE 0 END),0),
                 coalesce(sum(CASE WHEN realm>=1 THEN 1 ELSE 0 END),0),
                 coalesce(max(?-birth),0)
               FROM people WHERE home=? AND death IS NULL''',
            (year, year, year, year, site),
        ).fetchone()
        total, youth, adult, elder, cult, max_age = row
        continuity = _classify_continuity(total, youth, elder)
        db.execute(
            '''INSERT INTO demographic_snapshots
               (settlement,year,living_total,youth_count,adult_count,elder_count,
                cultivator_count,max_age,continuity)
               VALUES(?,?,?,?,?,?,?,?,?)
               ON CONFLICT(settlement,year) DO UPDATE SET
                 living_total=excluded.living_total,
                 youth_count=excluded.youth_count,
                 adult_count=excluded.adult_count,
                 elder_count=excluded.elder_count,
                 cultivator_count=excluded.cultivator_count,
                 max_age=excluded.max_age,
                 continuity=excluded.continuity''',
            (site, year, total, youth, adult, elder, cult, max_age, continuity),
        )


def step(world, year):
    if not rules.get(world.db, 'genealogy-graph-enabled'):
        return
    step_demographics(world.db, year)


def inspect(db, page=1):
    for site, yr, tot, yth, adt, eld, cult, max_a, cont in page_rows(
        db,
        '''SELECT settlement,year,living_total,youth_count,adult_count,elder_count,
                  cultivator_count,max_age,continuity
           FROM demographic_snapshots ORDER BY year DESC,living_total DESC,settlement''',
        (),
        page,
    ):
        print(
            f'Site #{site} yr {yr} [{cont}] | pop {tot} ({yth}/{adt}/{eld}) '
            f'| {cult} cult | max age {max_a}'
        )


def inspect_person(db, person, limit=30):
    """Display the evidential family graph around one person."""
    rows = db.execute(
        '''SELECT k.relation,k.degree,k.second_person,p.name,k.evidence_kind
           FROM kinship_links k JOIN people p ON p.id=k.second_person
           WHERE k.first_person=? ORDER BY k.degree,k.relation,k.second_person LIMIT ?''',
        (person, limit),
    ).fetchall()
    if not rows:
        print(f'No recorded kinship links for person #{person}.')
        return
    for relation, degree, other, name, evidence in rows:
        print(f'#{other} {name} | {relation} (degree {degree}; {evidence})')


def ancestry(db, person, direction='ancestors', max_depth=8, page=1, living=None):
    """Return a bounded, cycle-safe biological ancestry or descent traversal.

    ``people.mother`` and ``people.father`` remain the sole biological edges;
    guardianship deliberately never appears here.  Callers can page the stable
    breadth-first result and optionally select living/deceased people.
    """
    if direction not in ('ancestors', 'descendants'):
        raise ValueError('direction must be ancestors or descendants')
    if not 1 <= max_depth <= 24 or page < 1:
        raise ValueError('depth must be 1..24 and page must be positive')
    if not db.execute('SELECT 1 FROM people WHERE id=?', (person,)).fetchone():
        print(f'No person #{person}.')
        return
    frontier, seen, found = [(person, 0)], {person}, []
    while frontier:
        current, depth = frontier.pop(0)
        if depth >= max_depth:
            continue
        if direction == 'ancestors':
            neighbors = db.execute('SELECT mother,father FROM people WHERE id=?', (current,)).fetchone()
            next_ids = [p for p in neighbors if p is not None]
        else:
            next_ids = [r[0] for r in db.execute(
                'SELECT id FROM people WHERE mother=? OR father=? ORDER BY id', (current, current)
            )]
        for related in next_ids:
            if related in seen:
                continue
            seen.add(related)
            row = db.execute('SELECT name,death FROM people WHERE id=?', (related,)).fetchone()
            if row:
                found.append((depth + 1, related, row[0], row[1] is None))
                frontier.append((related, depth + 1))
    if living is not None:
        found = [r for r in found if r[3] == bool(living)]
    found.sort(key=lambda r: (r[0], r[1]))
    start, rows = (page - 1) * 30, found[(page - 1) * 30:page * 30]
    if not rows:
        print(f'No {direction} recorded for #{person} on page {page}.')
        return
    for depth, related, name, is_living in rows:
        print(f'#{related} {name} | generation {depth} | {"living" if is_living else "deceased"}')
    if start + len(rows) < len(found):
        print(f'More {direction}: page {page + 1}.')


def legal_family(db, person, page=1):
    """Display documented care/adoptive ties separately from biological kin."""
    if page < 1:
        raise ValueError('page must be positive')
    rows = db.execute(
        '''SELECT l.guardian,g.name,l.household,l.began_year,l.ended_year,l.kind,l.status
           FROM legal_family_memberships l LEFT JOIN people g ON g.id=l.guardian
           WHERE l.child=? ORDER BY l.began_year DESC,l.id DESC LIMIT 30 OFFSET ?''',
        (person, (page - 1) * 30),
    ).fetchall()
    if not rows:
        print(f'No documented legal family membership for #{person}.')
        return
    for guardian, name, household, began, ended, kind, status in rows:
        responsible = f'guardian #{guardian} {name}' if guardian is not None else 'settlement public care'
        print(f'{responsible} | household #{household} | {kind} {status} | {began}' +
              (f'–{ended}' if ended is not None else '–present'))
