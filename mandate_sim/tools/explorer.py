"""Navigable, dependency-free terminal observer for a committed world.

The explorer never generates missing simulation data. Its record browser uses
the actual SQLite catalog and foreign keys, so newly installed domains remain
inspectable even before a bespoke presentation has been written for them.
"""

from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
import sqlite3
from types import ModuleType


PAGE_SIZE = 20
MAX_PAGE = 1_000_000


def quote(identifier):
    """Quote an identifier obtained from the SQLite catalog, not user SQL."""
    return '"' + identifier.replace('"', '""') + '"'


def text_value(value, limit=100):
    if value is None:
        return 'Unknown / none'
    if isinstance(value, bytes):
        value = value.hex()
    value = str(value).replace('\r', '\\r').replace('\n', '\\n').replace('\t', '\\t')
    return value if len(value) <= limit else value[:limit - 3] + '...'


@dataclass(frozen=True)
class Relation:
    source: str
    target: str
    pairs: tuple  # (source column, target column)


class Catalog:
    """Actual rows, columns, stable keys and declared relationships."""

    def __init__(self, db):
        self.db = db
        self.objects = dict(db.execute("""SELECT name,type FROM sqlite_master
            WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name"""))
        self.columns = {}
        self.keys = {}
        self.outbound = defaultdict(list)
        self.inbound = defaultdict(list)
        for name in self.objects:
            info = db.execute(f'PRAGMA table_info({quote(name)})').fetchall()
            self.columns[name] = tuple(row[1] for row in info)
            self.keys[name] = tuple(row[1] for row in sorted(info, key=lambda r: r[5]) if row[5])
        for name, kind in self.objects.items():
            if kind != 'table':
                continue
            groups = defaultdict(list)
            for row in db.execute(f'PRAGMA foreign_key_list({quote(name)})'):
                groups[row[0]].append(row)
            for group in groups.values():
                group.sort(key=lambda r: r[1])
                target = group[0][2]
                if target not in self.objects:
                    continue
                pairs = []
                for row in group:
                    other = row[4] or (self.keys[target][row[1]] if row[1] < len(self.keys[target]) else None)
                    if other not in self.columns[target]:
                        break
                    pairs.append((row[3], other))
                if len(pairs) == len(group):
                    relation = Relation(name, target, tuple(pairs))
                    self.outbound[name].append(relation)
                    self.inbound[target].append(relation)

    def page(self, table, *, filters=(), search=None, sort=None, descending=False, page=1,
             member_of=None):
        """Fetch a bounded page. Filters originate from selected entity links."""
        if table not in self.objects or not 1 <= page <= MAX_PAGE:
            raise ValueError('Unknown record type or invalid page.')
        columns = self.columns[table]
        clauses, arguments = [], []
        if member_of is not None:
            if table != 'people':
                raise ValueError('Membership scope is only valid for people.')
            clauses.append('id IN (SELECT person FROM memberships WHERE organization=?)')
            arguments.append(member_of)
        for field, op, value in filters:
            if field not in columns or op not in ('=', 'is', 'is not', '>=', '<='):
                raise ValueError('Invalid record filter.')
            if op in ('is', 'is not') and value is not None:
                raise ValueError('Null filters require a null value.')
            clauses.append(f'{quote(field)} {op} ?')
            arguments.append(value)
        if search:
            field, term = search
            if field not in columns:
                raise ValueError('Unknown search field.')
            clauses.append(f'instr(lower(CAST({quote(field)} AS TEXT)),lower(?))>0')
            arguments.append(term)
        if sort is not None and sort not in columns:
            raise ValueError('Unknown sort field.')
        order = []
        if sort:
            order.append(quote(sort) + (' DESC' if descending else ' ASC'))
        # Use primary keys as deterministic tie-breakers; views have no keys.
        order.extend(quote(field) for field in (self.keys[table] or columns) if field != sort)
        sql = f'SELECT {", ".join(quote(field) for field in columns)} FROM {quote(table)}'
        if clauses:
            sql += ' WHERE ' + ' AND '.join(clauses)
        if order:
            sql += ' ORDER BY ' + ','.join(order)
        sql += ' LIMIT ? OFFSET ?'
        result = self.db.execute(sql, (*arguments, PAGE_SIZE + 1, (page - 1) * PAGE_SIZE))
        return [dict(zip(columns, row)) for row in result.fetchall()]

    def related_exists(self, table, filters):
        if table not in self.objects or not filters:
            return False
        clauses, values = [], []
        for field, operator, value in filters:
            if field not in self.columns[table] or operator != '=':
                raise ValueError('Invalid relationship filter.')
            clauses.append(f'{quote(field)}=?')
            values.append(value)
        return self.db.execute(f'SELECT 1 FROM {quote(table)} WHERE ' + ' AND '.join(clauses) + ' LIMIT 1', values).fetchone() is not None


class GoHome(Exception):
    pass


class LeaveExplorer(Exception):
    pass


@contextmanager
def read_only(db):
    previous = db.execute('PRAGMA query_only').fetchone()[0]
    db.execute('PRAGMA query_only=ON')
    try:
        yield
    finally:
        db.execute(f'PRAGMA query_only={int(previous)}')


# Subject labels from the existing typed query registry. Ambiguous generic ID
# queries are deliberately not attached to an arbitrary record type.
SUBJECT_TABLES = {
    'PERSON': 'people', 'SITE': 'settlements', 'SETTLEMENT': 'settlements',
    'ORGANIZATION': 'organizations', 'SECT': 'organizations', 'CLAN': 'organizations',
    'TECHNIQUE': 'techniques', 'PROJECT': 'research_projects', 'HOUSEHOLD': 'households',
    'ARTIFACT': 'artifacts', 'EVENT': 'events', 'FACILITY': 'civic_facilities',
    'WORKSHOP': 'guild_workshops', 'BEAST': 'spirit_beasts', 'RUIN': 'ruins',
}


class Explorer:
    def __init__(self, world, registry, realms, classic, *, roots=(), readers=None, actions=None):
        self.world, self.db, self.registry = world, world.db, registry
        self.realms, self.classic = tuple(realms), classic
        self.roots = tuple(roots)
        self.catalog = Catalog(self.db)
        self.readers, self.actions = readers or {}, actions or {}
        self.trail = []
        self.bookmarks = {}

    @contextmanager
    def location(self, name):
        self.trail.append(name)
        try:
            yield
        finally:
            self.trail.pop()

    def heading(self, suffix=''):
        print(f'\nYear {self.world.year:,} | Day {self.world.day_tick % 365 + 1} | Paused')
        print(' > '.join(self.trail) + (f' | {suffix}' if suffix else ''))
        print('-' * 72)

    def ask(self, prompt='Select: ', *, root=False):
        value = input(prompt).strip()
        command = value.lower()
        if command in ('q', 'quit', 'exit'):
            raise LeaveExplorer
        if command in ('h', 'home') and not root:
            raise GoHome
        return value

    def safe(self, action):
        try:
            action()
        except (ValueError, IndexError, OverflowError, OSError, sqlite3.DatabaseError, KeyError, TypeError) as error:
            print('Unable to complete selection:', error)
        except KeyboardInterrupt:
            print(f'Interrupted. Last committed year: {self.world.year:,}')

    def choose(self, items, *, root=False):
        """Searchable, paginated menu; callbacks return to the same menu."""
        page, search = 1, ''
        while True:
            matched = [(label, action) for label, action in items if search.casefold() in label.casefold()]
            pages = max(1, (len(matched) + PAGE_SIZE - 1) // PAGE_SIZE)
            page = min(page, pages)
            subset = matched[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]
            self.heading(f'{len(matched):,} choices | Page {page}/{pages}')
            for index, (label, _) in enumerate(subset, 1):
                print(f' {index:2}. {label}')
            if not subset:
                print(' No matching entries.')
            print(' n Next | p Previous | /text Filter | / Clear | b Back | h Home | q Quit')
            value = self.ask(root=root)
            if value.lower() in ('b', 'back', '0'):
                return
            if value.lower() in ('n', 'next'):
                page = min(pages, page + 1)
            elif value.lower() in ('p', 'prev'):
                page = max(1, page - 1)
            elif value.startswith('/'):
                search, page = value[1:].strip(), 1
            elif value.isdigit() and 1 <= int(value) <= len(subset):
                self.safe(subset[int(value) - 1][1])
            else:
                print('Choose a listed number or navigation option.')

    def show(self, title, fn):
        """Run existing observational views without write permission."""
        with self.location(title):
            self.heading()
            with read_only(self.db):
                fn()
            self.ask('Enter to return (h Home, q Quit): ')

    def menu(self, title, items):
        with self.location(title):
            self.choose(items)

    def realm_name(self, value):
        return self.realms[value] if isinstance(value, int) and 0 <= value < len(self.realms) else f'Realm {value}'

    def preview(self, table, row):
        if table == 'people':
            age = (row['death'] if row['death'] is not None else self.world.year) - row['birth']
            status = 'living' if row['death'] is None else f'died {row["death"]}'
            return (f'#{row["id"]} {row["name"]} | {self.realm_name(row["realm"])} | '
                    f'age {age} | {status} | site #{row["home"]}')
        if table == 'organizations':
            members = self.db.execute('''SELECT count(*) FROM memberships m JOIN people p ON p.id=m.person
                WHERE m.organization=? AND p.death IS NULL''', (row['id'],)).fetchone()[0]
            return (f'#{row["id"]} {row["name"]} | {row["kind"]} | site #{row["home"]} | '
                    f'leader #{row["leader"]} | {members:,} living members | ' + ('active' if row['dissolved'] is None else f'dissolved {row["dissolved"]}'))
        if table == 'settlements':
            return f'#{row["id"]} {row["name"]} | {row["terrain"]} | {row["population"]:,} residents | qi {row["qi"]}'
        preferred = list(self.catalog.keys[table]) + ['id', 'name', 'kind', 'year', 'status', 'state', 'person', 'organization', 'settlement', 'technique', 'detail']
        fields = list(dict.fromkeys(field for field in preferred + list(row) if field in row))[:5]
        return ' | '.join(f'{field}: {text_value(row[field], 48)}' for field in fields)

    def browse(self, table, filters=(), title=None, *, member_of=None, initial_search=None,
               initial_sort=None, initial_descending=False, on_select=None):
        if table not in self.catalog.objects:
            print(f'{table}: no installed record type in this save.')
            return
        page, search, sort, descending = 1, initial_search, initial_sort, initial_descending
        additional = []
        with self.location(title or table.replace('_', ' ').title()):
            while True:
                with read_only(self.db):
                    rows = self.catalog.page(table, filters=(*filters, *additional), search=search, sort=sort,
                                             descending=descending, page=page, member_of=member_of)
                self.heading(f'Page {page:,}' + (f' | {search[0]} contains {search[1]!r}' if search else ''))
                if additional:
                    print('Extra filters: ' + ', '.join(f'{field} {op} {value}' for field, op, value in additional))
                if not rows:
                    print('No recorded matching rows. The system may not have produced records yet.')
                for index, row in enumerate(rows[:PAGE_SIZE], 1):
                    print(f' {index:2}. {self.preview(table, row)}')
                print(' n Next | p Previous | g Go to page | /text Search | f Search field | e Exact filter')
                print(' i Open ID | s Sort | c Clear filters | b Back | h Home | q Quit')
                value = self.ask()
                if value.lower() in ('b', 'back', '0'):
                    return
                if value.lower() in ('n', 'next') and len(rows) > PAGE_SIZE:
                    page = min(MAX_PAGE, page + 1)
                elif value.lower() in ('p', 'prev'):
                    page = max(1, page - 1)
                elif value.lower() == 'g':
                    requested = self.ask('Page number: ')
                    if requested.isdigit() and 1 <= int(requested) <= MAX_PAGE:
                        page = int(requested)
                    else:
                        print('Invalid page number.')
                elif value.lower() == 'i':
                    if 'id' not in self.catalog.columns[table]:
                        print('This record type has no single id field; use filters instead.')
                        continue
                    requested = self.ask('Exact ID: ')
                    if requested.isdigit() and 0 < int(requested) <= 2**63-1:
                        with read_only(self.db):
                            matches = self.catalog.page(table, filters=(*filters, *additional, ('id', '=', int(requested))),
                                                        search=search, member_of=member_of)
                        if len(matches) == 1:
                            self.safe(lambda: on_select(matches[0]) if on_select else self.record(table, matches[0]))
                        else:
                            print('No unique matching ID within the current filters.')
                    else:
                        print('Invalid ID.')
                elif value.startswith('/'):
                    field = 'name' if 'name' in self.catalog.columns[table] else ('id' if 'id' in self.catalog.columns[table] else self.catalog.columns[table][0])
                    search, page = ((field, value[1:].strip()) if value[1:].strip() else None), 1
                elif value.lower() == 'f':
                    print('Fields:', ', '.join(self.catalog.columns[table]))
                    field = self.ask('Search field: ')
                    if field in self.catalog.columns[table]:
                        search, page = (field, self.ask('Contains: ')), 1
                    else:
                        print('Unknown field.')
                elif value.lower() == 'e':
                    print('Fields:', ', '.join(self.catalog.columns[table]))
                    field = self.ask('Exact filter field: ')
                    if field in self.catalog.columns[table]:
                        expected = self.ask('Exact value (type NULL for no value): ')
                        additional.append((field, 'is', None) if expected == 'NULL' else (field, '=', expected))
                        page = 1
                    else:
                        print('Unknown field.')
                elif value.lower() == 's':
                    print('Sort fields:', ', '.join(self.catalog.columns[table]))
                    field = self.ask('Field: ')
                    if field in self.catalog.columns[table]:
                        sort, descending, page = field, self.ask('Descending? (y/N): ').lower() == 'y', 1
                    else:
                        print('Unknown field.')
                elif value.lower() == 'c':
                    page, search, sort, descending = 1, None, None, False
                    additional.clear()
                elif value.isdigit() and 1 <= int(value) <= min(len(rows), PAGE_SIZE):
                    self.safe(lambda: on_select(rows[int(value) - 1]) if on_select else self.record(table, rows[int(value) - 1]))
                elif value.lower() not in ('n', 'next'):
                    print('Choose a listed row or navigation option.')

    def links(self, table, row, incoming, populated_only=False):
        items = []
        if populated_only:
            print('Checking linked record types for actual retained rows...', flush=True)
        for relation in (self.catalog.inbound[table] if incoming else self.catalog.outbound[table]):
            other = relation.source if incoming else relation.target
            fields = [(left, right) if incoming else (right, left) for left, right in relation.pairs]
            filters = tuple((target, '=', row[source]) for target, source in fields if source in row and row[source] is not None)
            if len(filters) != len(fields):
                continue
            if populated_only:
                with read_only(self.db):
                    if not self.catalog.related_exists(other, filters):
                        continue
            label = f'{other.replace("_", " ")} ({", ".join(target for target, _ in fields)})'
            if incoming:
                items.append((label, lambda other=other, filters=filters: self.browse(other, filters)))
            else:
                items.append((label, lambda other=other, filters=filters: self.open_link(other, filters)))
        self.menu('Related records' if incoming else 'Linked entities', sorted(items, key=lambda x: x[0]))

    def inspector_groups(self, table, row):
        items = []
        groups = [('Cultivation and spiritual state', ('cultivation',)),
                  ('Personality, society and relationships', ('society',)),
                  ('Family, health, education and demographics', ('population',)),
                  ('Economy, labor and possessions', ('economy',)),
                  ('Organizations, research and governance', ('institutions',)),
                  ('World, environment, events and records', ('world','emergencies','tools','runtime'))]
        for label, category in groups:
            queries = self.query_items(category=category, table=table, row=row)
            if queries:
                items.append((f'{label} ({len(queries)})', lambda label=label, queries=queries: self.menu(label, queries)))
        all_items = self.query_items(table=table, row=row)
        items.append((f'All record inspectors ({len(all_items)})', lambda: self.menu('All inspectors', all_items)))
        self.menu('Detailed domain inspectors', items)

    def open_link(self, table, filters):
        with read_only(self.db):
            rows = self.catalog.page(table, filters=filters)
        if len(rows) == 1:
            self.record(table, rows[0])
        else:
            self.browse(table, filters)

    def query_items(self, *, category=None, table=None, row=None):
        items = []
        for name, query in sorted(self.registry.queries.items()):
            modules = [getattr(query.display, '__module__', '')]
            # Existing registrations frequently wrap a domain inspector in a
            # lambda. Recover the referenced domain module without executing it.
            code = getattr(query.display, '__code__', None)
            globals_ = getattr(query.display, '__globals__', {})
            if code:
                for symbol in code.co_names:
                    obj = globals_.get(symbol)
                    if isinstance(obj, ModuleType):
                        modules.append(obj.__name__)
            if category and not any(f'.{part}.' in module for module in modules for part in category):
                continue
            subject = query.subject.split()[0] if query.subject else ''
            if table:
                if query.global_query or SUBJECT_TABLES.get(subject) != table:
                    continue
                if subject == 'PROJECT' and not any('research' in module for module in modules):
                    continue
                if subject in ('SECT', 'CLAN') and row.get('kind') != subject.lower():
                    continue
            identity = row.get('id') if row is not None else None
            items.append((query.usage, lambda query=query, identity=identity: self.query(query, identity)))
        return items

    def query(self, descriptor, identity=None):
        if not descriptor.global_query and identity is None:
            subject = descriptor.subject.split()[0] if descriptor.subject else ''
            table = SUBJECT_TABLES.get(subject)
            # PROJECT is an overloaded label; do not assume every project ID
            # refers to a research project. The raw directory remains available.
            can_browse = subject != 'PROJECT' and table in self.catalog.objects and 'id' in self.catalog.columns[table]
            value = self.ask(f'{descriptor.subject} ID' + (' (l to browse)' if can_browse else '') + ': ')
            if value.lower() in ('b', 'back'):
                return
            if value.lower() == 'l' and can_browse:
                filters = (('kind', '=', subject.lower()),) if subject in ('SECT', 'CLAN') else ()
                self.browse(table, filters, 'Select inspector subject', on_select=lambda row: self.query(descriptor, row['id']))
                return
            identity = int(value)
        page = 1
        with self.location(descriptor.command):
            while True:
                self.heading(f'Page {page}' if descriptor.paginated else '')
                arguments = [] if descriptor.global_query else [str(identity)]
                if descriptor.paginated:
                    arguments.append(str(page))
                self.registry.dispatch(self.db, descriptor.command, arguments)
                value = self.ask('n Next | p Previous | Enter/b Back: ' if descriptor.paginated else 'Enter/b Back: ')
                if descriptor.paginated and value.lower() == 'n':
                    page = min(MAX_PAGE, page + 1)
                elif descriptor.paginated and value.lower() == 'p':
                    page = max(1, page - 1)
                else:
                    return

    def record(self, table, row):
        identity = row.get('id')
        name = row.get('name') or (f'#{identity}' if identity is not None else 'Record')
        with self.location(str(name)):
            self.heading(table.replace('_', ' '))
            for field, value in row.items():
                display = value
                if table == 'people':
                    if field == 'realm':
                        display = f'{self.realm_name(value)} ({value})'
                    elif field == 'root' and isinstance(value, int) and 0 <= value < len(self.roots):
                        display = f'{self.roots[value]} ({value})'
                    elif field == 'sex' and value in (0, 1):
                        display = ('Female', 'Male')[value]
                    elif field == 'death' and value is None:
                        display = 'Living (no recorded death)'
                if table in ('people', 'organizations') and field in ('home', 'mother', 'father', 'founder', 'leader') and value is not None:
                    target = 'settlements' if field == 'home' else 'people'
                    found = self.db.execute(f'SELECT name FROM {quote(target)} WHERE id=?', (value,)).fetchone()
                    if found:
                        display = f'#{value} {found[0]}'
                print(f' {field.replace("_", " "):25} {text_value(display, 180)}')
            if table == 'people':
                print(f' Realm: {self.realm_name(row["realm"])}')
                print(f' Age: {(row["death"] if row["death"] is not None else self.world.year) - row["birth"]}')
            if table == 'organizations':
                count = self.db.execute('''SELECT count(*) FROM memberships m JOIN people p ON p.id=m.person
                    WHERE m.organization=? AND p.death IS NULL''', (identity,)).fetchone()[0]
                print(f' Living members: {count:,}')
            items = []
            for label, reader in self.readers.get(table, ()):
                items.append((label, lambda label=label, reader=reader: self.show(label, lambda: reader(identity))))
            if table == 'organizations':
                kind = row.get('kind')
                reader = self.actions.get(f'{kind}-details')
                if reader:
                    items.insert(0, (f'{kind.title()} detailed overview', lambda: self.show(f'{kind.title()} details', lambda: reader(identity))))
                items.append(('Living members (open any individual)', lambda: self.browse('people', (('death', 'is', None),), 'Living members', member_of=identity)))
                items.append(('Current membership records (joined dates and roles)', lambda: self.browse('memberships', (('organization', '=', identity),), 'Membership records')))
                items.append(('Member realm distribution', lambda: self.member_realms(identity)))
                specialized = self.readers.get('organization:' + str(kind), ())
                if specialized:
                    items.append((f'{kind.title()} treasury, leadership, education and other details',
                                  lambda: self.menu(f'{kind.title()} detailed records', [(label, lambda label=label, reader=reader: self.show(label, lambda: reader(identity))) for label, reader in specialized])))
            elif table == 'settlements':
                items.append(('Living residents', lambda: self.browse('people', (('home', '=', identity), ('death', 'is', None)), 'Residents')))
                items.append(('Sects, clans and other organizations', lambda: self.browse('organizations', (('home', '=', identity),), 'Local organizations')))
            elif table == 'memberships':
                items.insert(0, ('Open member profile', lambda: self.browse('people', (('id', '=', row['person']),), 'Member')))
            if table == 'people' and row.get('death') is None:
                if 'watch-person-realm' in self.actions:
                    items.append(('Watch for next conventional realm', lambda: self.actions['watch-person-realm'](identity, row['realm'])))
                if 'watch-person-life' in self.actions:
                    items.append(('Watch for recorded death', lambda: self.actions['watch-person-life'](identity)))
            queries = self.query_items(table=table, row=row) if identity is not None else []
            if queries:
                items.append((f'Detailed domain inspectors ({len(queries)})', lambda: self.inspector_groups(table, row)))
            if self.catalog.outbound[table]:
                items.append(('Follow linked entities (people, places, organizations, etc.)', lambda: self.links(table, row, False)))
            if self.catalog.inbound[table]:
                items.append(('Find populated related records (may take time in large worlds)', lambda: self.links(table, row, True, populated_only=True)))
                items.append(('Explore all related records (history, memberships, work, etc.)', lambda: self.links(table, row, True)))
            if identity is not None:
                items.append(('Bookmark this record for this explorer session', lambda: self.bookmark(table, row)))
            items.append(('Read full field contents', lambda: self.full_field(row)))
            self.choose(items)

    def bookmark(self, table, row):
        self.bookmarks[(table, row['id'])] = self.preview(table, row)
        print('Bookmarked for this session.')

    def bookmarked(self):
        self.menu('Bookmarked records', [(f'{table}: {label}', lambda table=table, identity=identity: self.open_link(table, (('id', '=', identity),)))
                                        for (table, identity), label in self.bookmarks.items()])

    def full_field(self, row):
        self.menu('Fields', [(field, lambda field=field: self.show(field, lambda: print(row[field]))) for field in row])

    def realm_directory(self):
        counts = self.db.execute('''SELECT realm,sum(death IS NULL),count(*) FROM people GROUP BY realm ORDER BY realm''').fetchall()
        by_realm = {realm: (living, total) for realm, living, total in counts}
        items = []
        for realm in sorted(set(range(len(self.realms))) | set(by_realm)):
            living, total = by_realm.get(realm, (0, 0))
            label = f'{self.realm_name(realm):27} {living:12,} living | {total:12,} current stored realm records'
            items.append((label, lambda realm=realm: self.realm_people(realm)))
        self.menu('Population by conventional realm', items)

    def realm_people(self, realm):
        self.menu(self.realm_name(realm), [
            ('Living individuals', lambda: self.browse('people', (('realm', '=', realm), ('death', 'is', None)))),
            ('Deceased individuals with this stored realm', lambda: self.browse('people', (('realm', '=', realm), ('death', 'is not', None)))),
            ('All individuals with this stored realm', lambda: self.browse('people', (('realm', '=', realm),))),
        ])

    def member_realms(self, organization):
        rows = self.db.execute('''SELECT p.realm,count(*) FROM memberships m JOIN people p ON p.id=m.person
            WHERE m.organization=? AND p.death IS NULL GROUP BY p.realm ORDER BY p.realm''', (organization,)).fetchall()
        self.menu('Living member realms', [(f'{self.realm_name(realm)} | {count:,}',
            lambda realm=realm: self.browse('people', (('realm', '=', realm), ('death', 'is', None)),
                                            self.realm_name(realm) + ' members', member_of=organization)) for realm, count in rows])

    def search_entities(self):
        term = self.ask('Name to find across recorded entities: ')
        if not term:
            return
        items = []
        # The catalog, rather than an invented list of supported entity kinds,
        # determines which existing record types have an actual name field.
        with read_only(self.db):
            for table, columns in self.catalog.columns.items():
                if 'name' not in columns:
                    continue
                rows = self.catalog.page(table, search=('name', term))
                if rows:
                    items.append((f'{table.replace("_", " ")} | {len(rows[:PAGE_SIZE])}{"+" if len(rows) > PAGE_SIZE else ""} matches shown',
                                  lambda table=table: self.browse(table, title=f'Search {term!r}', initial_search=('name', term))))
        self.menu('Search results by record type', items)

    def records_menu(self, title, tables):
        self.menu(title, [(name.replace('_', ' '), lambda name=name: self.browse(name)) for name in tables if name in self.catalog.objects])

    def category(self, title, tables, modules, extra=()):
        items = list(extra)
        items.extend((name.replace('_', ' ').title(), lambda name=name: self.browse(name)) for name in tables if name in self.catalog.objects)
        queries = self.query_items(category=modules)
        if queries:
            items.append((f'All registered domain inspectors ({len(queries)})', lambda: self.menu('Domain inspectors', queries)))
        self.menu(title, items)

    def organizations(self):
        types = self.db.execute('SELECT kind,count(*),sum(dissolved IS NULL) FROM organizations GROUP BY kind ORDER BY kind').fetchall()
        items = [(f'{kind.title()} | {active:,} active / {count:,} recorded', lambda kind=kind: self.organization_type(kind)) for kind, count, active in types]
        for kind in ('sect', 'clan'):
            if not any(rec[0] == kind for rec in types):
                items.append((f'{kind.title()} | 0 recorded', lambda kind=kind: self.organization_type(kind)))
        items.extend([('All organizations', lambda: self.browse('organizations')), ('Dissolved organizations', lambda: self.browse('organizations', (('dissolved', 'is not', None),))),
                      ('Institutional inspector directory', lambda: self.menu('Institutional inspectors', self.query_items(category=('institutions',))))])
        self.menu('Sects, clans and institutions', items)

    def organization_type(self, kind):
        scope = (('kind', '=', kind),)
        self.menu(kind.title(), [
            ('Active organizations', lambda: self.browse('organizations', (*scope, ('dissolved', 'is', None)))),
            ('Historical dissolved organizations', lambda: self.browse('organizations', (*scope, ('dissolved', 'is not', None)))),
            ('All recorded organizations', lambda: self.browse('organizations', scope)),
        ])

    def rankings(self):
        living = (('death', 'is', None),)
        self.menu('Current rankings (select any record)', [
            ('Highest conventional cultivation realm', lambda: self.browse('people', living, initial_sort='realm', initial_descending=True)),
            ('Highest aptitude', lambda: self.browse('people', living, initial_sort='aptitude', initial_descending=True)),
            ('Oldest living individuals (earliest birth)', lambda: self.browse('people', living, initial_sort='birth')),
            ('Largest settlements by recorded population', lambda: self.browse('settlements', initial_sort='population', initial_descending=True)),
            ('Compare two individuals side by side', lambda: self.compare_records('people')),
            ('Compare two sects, clans or organizations', lambda: self.compare_records('organizations')),
            ('Compare two settlements', lambda: self.compare_records('settlements')),
            ('Compare two techniques', lambda: self.compare_records('techniques')),
        ])

    def compare_records(self, table):
        first, second = int(self.ask('First record ID: ')), int(self.ask('Second record ID: '))
        with read_only(self.db):
            left = self.catalog.page(table, filters=(('id', '=', first),))
            right = self.catalog.page(table, filters=(('id', '=', second),))
        if len(left) != 1 or len(right) != 1:
            raise ValueError('Both IDs must identify an existing record.')
        a, b = left[0], right[0]
        with self.location('Comparison'):
            self.heading(f'{table}: #{first} / #{second}')
            print(f' {"Field":24} {"First":24} {"Second":24}')
            for field in a:
                print(f' {field:24} {text_value(a[field], 24):24} {text_value(b[field], 24):24}')
            self.choose([('Open first record', lambda: self.record(table, a)), ('Open second record', lambda: self.record(table, b))])

    def management(self):
        items = [('Classic command prompt (quit returns here)', lambda: self.classic(self.world))]
        entries = [('World settings', 'settings'), ('Modify a world setting', 'setting'),
                   ('Integrity audit', 'audit'), ('Save a new backup', 'backup'),
                   ('Compare another saved world', 'compare-save'), ('Export a dataset', 'export'),
                   ('God mode (separate, audited intervention)', 'god')]
        for label, key in entries:
            if key in self.actions:
                items.append((label, self.actions[key]))
        self.menu('World management', items)

    def overview(self):
        with self.location('World overview'):
            self.heading()
            with read_only(self.db):
                self.world.stats()
            self.choose([
                ('Cultivation realm census and individuals', self.realm_directory),
                ('All living people', lambda: self.browse('people', (('death', 'is', None),))),
                ('Settlements and residents', lambda: self.browse('settlements')),
                ('Sects, clans and organizations', self.organizations),
                ('Annual historical population records', lambda: self.browse('yearly', initial_sort='year', initial_descending=True)),
                ('Recorded events', lambda: self.browse('events', initial_sort='id', initial_descending=True)),
                ('Research projects', lambda: self.browse('research_projects')),
                ('Wild spirit-beast habitats', lambda: self.browse('spirit_habitats')),
            ])

    def advance(self, days=False):
        amount = int(self.ask('Number of days: ' if days else 'Number of years: '))
        if days:
            self.world.advance_days(amount)
            return
        if not 1 <= amount <= 100_000:
            raise ValueError('Advance between 1 and 100000 years.')
        print(f'Advancing from year {self.world.year:,} to {self.world.year + amount:,}...', flush=True)
        for i in range(amount):
            births, deaths, breakthroughs = self.world.step()
            print(f' Year {self.world.year:,} | {births:,} births | {deaths:,} deaths | {breakthroughs:,} breakthroughs', flush=True)

    def time_menu(self):
        items = [('Advance one year', lambda: self.advance_year()), ('Advance multiple years', self.advance), ('Advance days within current year', lambda: self.advance(days=True))]
        for label, key in [('Watchlist', 'watches'), ('Watchable conditions', 'watch-metrics'), ('Triggered alerts', 'watch-signals'), ('Add a watch', 'watch-add'), ('Advance until a watch matches', 'watch-advance')]:
            if key in self.actions:
                items.append((label, self.actions[key]))
        self.menu('Time and watchlists', items)

    def advance_year(self):
        births, deaths, breakthroughs = self.world.step()
        print(f'Year {self.world.year:,} | {births:,} births | {deaths:,} deaths | {breakthroughs:,} breakthroughs')

    def run(self):
        while True:
            try:
                with self.location('Mandate of Eternity'):
                    self.choose([
                        ('World overview and population totals', self.overview),
                        ('Population, families and individuals', lambda: self.category('Population', ('households', 'memberships', 'yearly'), ('population', 'society'), [('All people', lambda: self.browse('people')), ('Living people', lambda: self.browse('people', (('death', 'is', None),))), ('Deceased people', lambda: self.browse('people', (('death', 'is not', None),))), ('Population by realm', self.realm_directory)])),
                        ('Cultivation and spiritual life', lambda: self.category('Cultivation', ('techniques', 'artifacts', 'realm_definitions', 'discovered_realm_paths', 'public_assessments', 'bloodline_marks'), ('cultivation',), [('Population by realm', self.realm_directory), ('All living cultivators', lambda: self.browse('people', (('realm', '>=', 1), ('death', 'is', None))))])),
                        ('Sects, clans and institutions', self.organizations),
                        ('Geography, settlements and environment', lambda: self.category('World and settlement records', ('settlements', 'settlement_years', 'roads', 'climate_years', 'ruins', 'spirit_habitats'), ('world', 'emergencies'), [('Settlement directory', lambda: self.browse('settlements'))])),
                        ('Economy, trade, labor and production', lambda: self.category('Economy', ('settlement_economy', 'material_lots', 'economic_labor_periods', 'market_orders', 'household_budgets', 'production_orders'), ('economy',))),
                        ('Government and diplomacy', lambda: self.category('Government and diplomacy', ('councils', 'council_terms', 'federations', 'federation_members', 'treaty_instruments', 'league_accords'), ('institutions',))),
                        ('Wildlife and ecology', lambda: self.category('Wildlife and ecology', ('spirit_habitats', 'spirit_beasts', 'fauna_ecology_observations', 'fauna_ecology_studies'), ('world', 'cultivation'))),
                        ('History, events and research', lambda: self.category('History and research', ('events', 'yearly', 'research_projects', 'research_experiments', 'history_archive_members'), ('institutions', 'tools'))),
                        ('Rankings and comparisons', self.rankings),
                        ('Universal name search across stored entities', self.search_entities),
                        ('Bookmarked records (current session)', self.bookmarked),
                        ('All observer commands (search by name)', lambda: self.menu('Observer command directory', self.query_items())),
                        ('All stored simulation records (search by table name)', lambda: self.records_menu('Record catalog', sorted(self.catalog.objects))),
                        ('Time advancement and watchlists', self.time_menu),
                        ('World settings, export, backups and advanced commands', self.management),
                        ('Classic command prompt (quit returns here)', lambda: self.classic(self.world)),
                    ], root=True)
                return
            except GoHome:
                continue
            except (LeaveExplorer, EOFError):
                return
            except KeyboardInterrupt:
                print(f'Interrupted. Last committed year: {self.world.year:,}')
