"""Paged biological and household histories without repeatedly querying each individual."""


def prepare(db):
    """Prepare.

    Parameters: db.
    """
    db.execute('''CREATE TEMP TABLE IF NOT EXISTS pedigree_seen(
        person INTEGER PRIMARY KEY, generation INTEGER NOT NULL
    )''')
    db.execute('CREATE TEMP TABLE IF NOT EXISTS pedigree_frontier(person INTEGER PRIMARY KEY)')
    db.execute('CREATE TEMP TABLE IF NOT EXISTS pedigree_next(person INTEGER PRIMARY KEY)')


def expand(db, direction):
    """Expand.

    Parameters: db, direction.
    """
    db.execute('DELETE FROM pedigree_next')
    if direction == 'ancestors':
        db.execute('''INSERT OR IGNORE INTO pedigree_next
            SELECT p.mother FROM pedigree_frontier f JOIN people p ON p.id=f.person WHERE p.mother IS NOT NULL
            UNION SELECT p.father FROM pedigree_frontier f JOIN people p ON p.id=f.person WHERE p.father IS NOT NULL''')
    else:
        # CROSS JOIN holds the frontier first so the indexed parent lookups
        # continue to scale as unrelated residents accumulate.
        db.execute('''INSERT OR IGNORE INTO pedigree_next
            SELECT c.id FROM pedigree_frontier f CROSS JOIN people c ON c.mother=f.person
            UNION SELECT c.id FROM pedigree_frontier f CROSS JOIN people c ON c.father=f.person''')
    db.execute('DELETE FROM pedigree_next WHERE person IN (SELECT person FROM pedigree_seen)')
    return db.execute('SELECT count(*) FROM pedigree_next').fetchone()[0]


def tree(db, root, depth, direction):
    """Tree.

    Parameters: db, root, depth, direction.
    """
    if not 1 <= depth <= 50 or direction not in ('ancestors', 'descendants'):
        raise ValueError('Use a direction of ancestors or descendants and a depth from 1 to 50.')
    if not db.execute('SELECT 1 FROM people WHERE id=?', (root,)).fetchone():
        raise ValueError(f'No person #{root}.')
    prepare(db)
    db.execute('DELETE FROM pedigree_seen')
    db.execute('DELETE FROM pedigree_frontier')
    db.execute('INSERT INTO pedigree_seen VALUES(?,0)', (root,))
    db.execute('INSERT INTO pedigree_frontier VALUES(?)', (root,))
    totals = []
    for generation in range(1, depth + 1):
        reached = expand(db, direction)
        if not reached:
            break
        totals.append((generation, reached))
        db.execute('INSERT INTO pedigree_seen SELECT person,? FROM pedigree_next', (generation,))
        db.execute('DELETE FROM pedigree_frontier')
        db.execute('INSERT INTO pedigree_frontier SELECT person FROM pedigree_next')
    return totals


def selected(db, generation, limit, offset):
    """Selected.

    Parameters: db, generation, limit, offset.
    """
    return db.execute('''SELECT
        p.id,
        p.name,
        p.birth,
        p.death,
        p.mother,
        p.father
    FROM pedigree_seen a
        JOIN people p ON p.id=a.person WHERE a.generation=? ORDER BY p.id LIMIT ? OFFSET ?''',
                      (generation, limit, offset)).fetchall()


def render(db, root, direction, depth, generation=None, page=1):
    """Render.

    Parameters: db, root, direction, depth, generation, page.
    """
    if page < 1:
        raise ValueError('Page must be positive.')
    if generation is not None and not 1 <= generation <= depth:
        raise ValueError('Generation must be within the requested tree depth.')
    with db:
        db.execute('BEGIN')
        totals = tree(db, root, depth, direction)
        if not totals:
            print(f'No recorded {direction} for person #{root}.')
            return
        for level, found in totals:
            if generation is not None and level != generation:
                continue
            print(f'Generation {level} | {found:,} unique {direction}')
            selected_rows = selected(db, level, 25, (page - 1) * 25)
            for pid, name, birth, death, mother, father in selected_rows:
                print(f'  #{pid} {name} | born {birth}' +
                      (f' | died {death}' if death is not None else ' | living') +
                      f' | mother {mother or "unknown"} | father {father or "unknown"}')
            remaining = found - page * 25
            if remaining > 0:
                print(f'  {remaining:,} more on later pages')


def kinship(db, first, second, depth=5):
    """Kinship.

    Parameters: db, first, second, depth.
    """
    if not 1 <= depth <= 20:
        raise ValueError('Use a kinship depth of 1 to 20.')
    with db:
        db.execute('BEGIN')
        db.execute('''CREATE TEMP TABLE IF NOT EXISTS pedigree_first(
            person INTEGER PRIMARY KEY,generation INTEGER NOT NULL
        )''')
        db.execute('DELETE FROM pedigree_first')
        tree(db, first, depth, 'ancestors')
        db.execute('INSERT INTO pedigree_first SELECT person,generation FROM pedigree_seen')
        tree(db, second, depth, 'ancestors')
        matches = db.execute('''SELECT
            p.id,
            p.name,
            f.generation,
            s.generation
        FROM pedigree_first f
            JOIN pedigree_seen s ON s.person=f.person JOIN people p ON p.id=s.person
            ORDER BY max(f.generation,s.generation),f.generation+s.generation,p.id LIMIT 15''').fetchall()
    if not matches:
        print(f'No shared recorded ancestor within {depth} generations.')
        return
    for pid, name, first_depth, second_depth in matches:
        print(f'#{pid} {name} | {first_depth} generations from #{first} | {second_depth} from #{second}')


def household_history(db, pid):
    """Household history.

    Parameters: db, pid.
    """
    person = db.execute('SELECT name,birth,mother,father FROM people WHERE id=?', (pid,)).fetchone()
    if not person:
        raise ValueError(f'No person #{pid}.')
    name, birth, mother, father = person
    print(f'#{pid} {name} | born {birth} | mother {mother or "unknown"} | father {father or "unknown"}')
    for household, role, joined, departed, home in db.execute('''SELECT
        m.household,
        m.role,
        m.joined,
        m.departed,
        s.name
    FROM household_members m JOIN households h ON h.id=m.household JOIN settlements s ON s.id=h.home
        WHERE m.person=? ORDER BY m.joined,m.household''', (pid,)):
        print(f'  Household #{household} | {role} since {joined} | last home {home}' +
              (f' | left in {departed}' if departed is not None else ''))
    for guardian, home, began, ended, kind in db.execute('''SELECT
        c.guardian,
        s.name,
        c.began,
        c.ended,
        c.reason
    FROM care_placements c JOIN settlements s ON s.id=c.settlement WHERE c.person=?
        ORDER BY c.began,c.id''', (pid,)):
        print(f'  Care placement from {began} | {kind} at {home}' +
              (f' | guardian #{guardian}' if guardian is not None else '') +
              (f' | ended {ended}' if ended is not None else ''))
