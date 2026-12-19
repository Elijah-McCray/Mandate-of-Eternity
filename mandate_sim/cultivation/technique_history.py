"""Search techniques and trace their lineage, circulation, and surviving copies."""

from dataclasses import dataclass
from mandate_sim.institutions.sect_vaults import READABLE


SCHEMA = """
CREATE INDEX technique_revision_tree ON techniques(parent,id);
CREATE INDEX knowledge_technique_timeline ON knowledge(technique,learned,person);
CREATE INDEX technique_founder_history ON techniques(founder,year,id);
CREATE INDEX vault_copy_history ON sect_vault_copies(technique,copied,id);
"""


PAGE_SIZE = 20
MAX_DEPTH = 12


@dataclass(frozen=True)
class Filters:
    """Filters data and behavior."""
    name: str = ''
    founder: int | None = None
    affinity: int | None = None
    state: str = 'all'
    page: int = 1


def parse(parts):
    """Parse.

    Parameters: parts.
    """
    values = {}
    words = []
    for part in parts:
        if '=' not in part:
            words.append(part)
            continue
        key, value = part.split('=', 1)
        if key not in ('founder', 'affinity', 'state', 'page') or key in values:
            raise ValueError(f'Unknown or repeated technique search option {key}')
        values[key] = value if key == 'state' else int(value)
    filters = Filters(name=' '.join(words), **values)
    if filters.state not in ('all', 'lost', 'known', 'archived'):
        raise ValueError('State must be all, lost, known, or archived')
    if filters.page < 1 or filters.page > 1000000:
        raise ValueError('Page must be between 1 and 1000000')
    return filters


def search(db, filters):
    """Search.

    Parameters: db, filters.
    """
    text = filters.name.replace('!', '!!').replace('%', '!%').replace('_', '!_')
    # Conditions are selected from fixed fragments. User values stay bound as parameters.
    conditions = []
    args = []
    if text:
        conditions.append("t.name LIKE ? ESCAPE '!'")
        args.append(f'%{text}%')
    for field, value in (('founder', filters.founder), ('affinity', filters.affinity)):
        if value is not None:
            conditions.append(f't.{field}=?')
            args.append(value)
    live = 'EXISTS (SELECT 1 FROM knowledge k JOIN people p ON p.id=k.person WHERE k.technique=t.id AND p.death IS NULL)'
    if filters.state == 'known':
        conditions.extend(('t.lost_year IS NULL', live))
    elif filters.state == 'archived':
        conditions.extend(('t.lost_year IS NULL', f'NOT {live}'))
    elif filters.state == 'lost':
        conditions.append('t.lost_year IS NOT NULL')
    where = ' AND '.join(conditions) or '1'
    offset = (filters.page - 1) * PAGE_SIZE
    return db.execute(f'''SELECT t.id,t.name,t.year,t.founder,t.affinity,t.lost_year,{live}
        FROM techniques t WHERE {where} ORDER BY t.year DESC,t.id DESC LIMIT ? OFFSET ?''',
                      (*args, PAGE_SIZE + 1, offset)).fetchall()


def print_search(db, parts):
    """Print search.

    Parameters: db, parts.
    """
    filters = parse(parts)
    rows = search(db, filters)
    if not rows:
        print('No techniques on this page.')
    for identity, name, year, founder, affinity, lost, known in rows[:PAGE_SIZE]:
        state = f'lost in {lost}' if lost is not None else 'living holders' if known else 'archived'
        author = f'founder #{founder}' if founder is not None else 'founder unrecorded'
        print(f'#{identity} {name} | year {year} | {author} | affinity {affinity} | {state}')
    if len(rows) > PAGE_SIZE:
        print(f'More results on page {filters.page+1}.')


def lineage(db, technique, ancestors):
    """Lineage.

    Parameters: db, technique, ancestors.
    """
    join = 't.id=b.parent' if ancestors else 't.parent=b.id'
    return db.execute(f'''WITH RECURSIVE branch(id,parent,name,year,depth,path) AS (
        SELECT id,parent,name,year,0,printf('/%d/',id) FROM techniques WHERE id=?
        UNION ALL
        SELECT t.id,t.parent,t.name,t.year,b.depth+1,b.path||printf('%d/',t.id)
        FROM branch b JOIN techniques t ON {join}
        WHERE b.depth<? AND instr(b.path,printf('/%d/',t.id))=0
        LIMIT 201
    )
    SELECT id,name,year,depth FROM branch WHERE depth>0 ORDER BY depth,year,id LIMIT 21''',
                      (technique, MAX_DEPTH)).fetchall()


def records(db, technique, page):
    """Records.

    Parameters: db, technique, page.
    """
    args = {'technique': technique, 'size': PAGE_SIZE + 1, 'offset': (page - 1) * PAGE_SIZE}
    return db.execute('''WITH timeline(year,kind,identity,actor,source,ending) AS (
        SELECT learned,'study',person,person,source,manuscript FROM knowledge WHERE technique=:technique
        UNION ALL SELECT learned,'acquisition citation',technique,person,source_type,source_id
            FROM knowledge_provenance WHERE technique=:technique
        UNION ALL SELECT written,'manuscript',id,author,organization,expires FROM manuscripts WHERE technique=:technique
        UNION ALL SELECT copied,'public folio',id,library,parent_folio,expires FROM folios WHERE technique=:technique
        UNION ALL SELECT copied,'sect vault',id,sect,source,retired FROM sect_vault_copies WHERE technique=:technique
        UNION ALL SELECT opened,'sect research',id,scholar,parent,ended FROM sect_research_projects WHERE result=:technique
        UNION ALL SELECT lost_year,'lost',id,NULL,NULL,NULL FROM techniques WHERE id=:technique AND lost_year IS NOT NULL
    )
    SELECT * FROM timeline ORDER BY year DESC,kind,identity LIMIT :size OFFSET :offset''', args).fetchall()


def accessible_copies(db, technique, year):
    """Accessible copies.

    Parameters: db, technique, year.
    """
    args = {'technique': technique, 'year': year, 'readable': READABLE}
    return db.execute('''SELECT
        (SELECT count(*) FROM manuscripts m JOIN organizations o ON o.id=m.organization
            WHERE m.technique=:technique AND m.expires>=:year AND o.dissolved IS NULL),
        (SELECT count(*) FROM folios f JOIN libraries l ON l.id=f.library
            WHERE f.technique=:technique AND f.expires>=:year AND f.condition>=15 AND l.closed IS NULL),
        (SELECT count(*) FROM sect_vault_copies v JOIN organizations o ON o.id=v.sect
            WHERE v.technique=:technique AND v.retired IS NULL AND v.condition>=:readable AND o.dissolved IS NULL)
    ''', args).fetchone()


def describe_record(kind, identity, actor, source, ending):
    """Describe record.

    Parameters: kind, identity, actor, source, ending.
    """
    if kind == 'acquisition citation':
        cited = f' record #{ending}' if ending is not None else ''
        return f'Person #{actor} acquired technique #{identity}; cited source: {source}{cited}'
    if kind == 'study':
        origin = f' via manuscript #{ending}' if ending is not None else f' from person #{source}' if source is not None else ''
        return f'Person #{actor} learned the technique{origin}'
    if kind == 'manuscript':
        return f'Manuscript #{identity} written by person #{actor} for organization #{source}, expires after {ending}'
    if kind == 'public folio':
        return f'Folio #{identity} copied at library #{actor}, expires after {ending}'
    if kind == 'sect vault':
        status = f', retired in {ending}' if ending is not None else ''
        return f'Sect #{actor} deposited copy #{identity} from manuscript #{source}{status}'
    if kind == 'sect research':
        return f'Scholar #{actor} started project #{identity} on technique #{source}, completed in {ending}'
    return 'Technique lost'


def inspect(db, technique, year, page=1):
    """Inspect.

    Parameters: db, technique, year, page.
    """
    if page < 1 or page > 1000000:
        raise ValueError('Page must be between 1 and 1000000')
    art = db.execute('SELECT name,year FROM techniques WHERE id=?', (technique,)).fetchone()
    if art is None:
        print(f'Technique #{technique} was not found.')
        return
    name, created = art
    manuscripts, folios, vaults = accessible_copies(db, technique, year)
    print(f'#{technique} {name} | invented in {created}')
    print(
        f'Accessible copies | {manuscripts} manuscripts, {folios} public folios, {vaults} vault copies')
    if page == 1:
        for ordinal, source, title in db.execute("""SELECT
            l.ordinal,
            l.precursor,
            t.name
        FROM composite_lineage l
            JOIN techniques t ON t.id=l.precursor WHERE l.technique=? ORDER BY l.ordinal
        """, (technique,)):
            print(f'  Component {ordinal} | #{source} {title}')
        for child, title in db.execute("""SELECT
            l.technique,
            t.name
        FROM composite_lineage l
            JOIN techniques t ON t.id=l.technique WHERE l.precursor=? ORDER BY l.technique LIMIT 20
        """, (technique,)):
            print(f'  Used in composite #{child} {title}')
        for label, ancestors in (('Ancestor', True), ('Revision', False)):
            rows = lineage(db, technique, ancestors)
            for identity, title, began, depth in rows[:20]:
                print(f'  {label} at distance {depth} | #{identity} {title} | year {began}')
            if len(rows) > 20:
                print(f'  More {label.lower()} records exist.')
    rows = records(db, technique, page)
    for happened, kind, identity, actor, source, ending in rows[:PAGE_SIZE]:
        print(f'Year {happened} | {describe_record(kind,identity,actor,source,ending)}')
    if not rows:
        print('No timeline entries on this page.')
    elif len(rows) > PAGE_SIZE:
        print(f'More timeline entries on page {page+1}.')
