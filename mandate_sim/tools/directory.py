"""Filter the people and town directories by operational world attributes."""

import argparse


def arguments(kind):
    """Arguments.

    Parameters: kind.
    """
    parser = argparse.ArgumentParser(prog=kind, add_help=False, exit_on_error=False)
    parser.add_argument('name', nargs='*')
    parser.add_argument('--page', type=int, default=1)
    return parser


def parse(app, args):
    """Parse.

    Parameters: app, args.
    """
    values, unknown = app.parse_known_args(args)
    if unknown or not 1 <= values.page <= 1000000:
        raise ValueError(f'Invalid search options for {app.prog}. Choose a page from 1 to 1000000.')
    return values


def people(db, year, args):
    """People.

    Parameters: db, year, args.
    """
    parser = arguments('people')
    parser.add_argument('--town', type=int)
    parser.add_argument('--from-age', type=int)
    parser.add_argument('--to-age', type=int)
    parser.add_argument('--realm', type=int, choices=range(12))
    parser.add_argument('--root', type=int, choices=range(10))
    parser.add_argument('--status', choices=('alive', 'deceased', 'all'), default='all')
    parser.add_argument('--profession', choices=('farmer', 'miner',
                        'artisan', 'merchant', 'healer', 'scribe'))
    parser.add_argument('--organization', type=int)
    parser.add_argument('--technique', type=int)
    parser.add_argument('--style', type=int)
    parser.add_argument('--min-mastery', type=int)
    parser.add_argument('--busy', action='store_true')
    parser.add_argument('--ill', action='store_true')
    parser.add_argument('--ascended', action='store_true')
    parser.add_argument('--sort', choices=('id', 'age', 'realm',
                        'aptitude', 'mastery', 'name'), default='id')
    filters = parse(parser, args)
    if filters.from_age is not None and filters.to_age is not None and filters.from_age > filters.to_age:
        raise ValueError('Minimum age must not exceed maximum age.')
    if filters.min_mastery is not None and not 0 <= filters.min_mastery <= 100:
        raise ValueError('Minimum mastery must be between 0 and 100.')
    if filters.technique is not None and filters.technique < 1:
        raise ValueError('Technique id must be positive.')
    where = []
    values = [year]
    joined = 'JOIN professions f ON f.person=p.id' if filters.profession else ''
    if filters.status == 'alive':
        where.append('p.death IS NULL')
    elif filters.status == 'deceased':
        where.append('p.death IS NOT NULL')
    for column, value in (('p.home', filters.town), ('p.realm', filters.realm), ('p.root', filters.root),
                          ('f.profession', filters.profession)):
        if value is not None:
            where.append(column + '=?')
            values.append(value)
    if filters.from_age is not None:
        where.append('(coalesce(p.death,clock.year)-p.birth)>=?')
        values.append(filters.from_age)
    if filters.to_age is not None:
        where.append('(coalesce(p.death,clock.year)-p.birth)<=?')
        values.append(filters.to_age)
    if filters.organization is not None:
        where.append('EXISTS (SELECT 1 FROM memberships m WHERE m.person=p.id AND m.organization=?)')
        values.append(filters.organization)
    if filters.technique is not None and filters.min_mastery is not None:
        where.append(
            'EXISTS (SELECT 1 FROM knowledge k WHERE k.person=p.id AND k.technique=? AND k.mastery>=?)')
        values.extend((filters.technique, filters.min_mastery))
    elif filters.technique is not None:
        where.append('EXISTS (SELECT 1 FROM knowledge k WHERE k.person=p.id AND k.technique=?)')
        values.append(filters.technique)
    elif filters.min_mastery is not None:
        where.append('EXISTS (SELECT 1 FROM knowledge k WHERE k.person=p.id AND k.mastery>=?)')
        values.append(filters.min_mastery)
    if filters.style is not None:
        if filters.style < 1:
            raise ValueError('Style id must be positive.')
        where.append('EXISTS (SELECT 1 FROM style_practitioners sp WHERE sp.person=p.id AND sp.style=?)')
        values.append(filters.style)
    if filters.ascended:
        where.append('EXISTS (SELECT 1 FROM ascension_departures ad WHERE ad.person=p.id)')
    if filters.busy:
        where.append(
            'EXISTS (SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL)')
    if filters.ill:
        where.append(
            'EXISTS (SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)')
    if filters.name:
        where.append('''(instr(lower(p.name),lower(?))>0 OR EXISTS(SELECT 1 FROM personal_names n
            WHERE n.person=p.id AND instr(lower(n.name),lower(?))>0))''')
        values.extend((' '.join(filters.name), ' '.join(filters.name)))
    tail = ' WHERE ' + ' AND '.join(where) if where else ''
    mastery_select = 'NULL'
    select_values = []
    if filters.technique is not None:
        mastery_select = '(SELECT k.mastery FROM knowledge k WHERE k.person=p.id AND k.technique=?)'
        select_values.append(filters.technique)
    sort = {'id': 'p.id', 'age': 'age DESC,p.id', 'realm': 'p.realm DESC,p.id',
            'aptitude': 'p.aptitude DESC,p.id', 'name': 'p.name,p.id'}
    order = sort.get(filters.sort)
    order_values = []
    if filters.sort == 'mastery':
        order = 'coalesce((SELECT max(k.mastery) FROM knowledge k WHERE k.person=p.id'
        if filters.technique is not None:
            order += ' AND k.technique=?'
            order_values.append(filters.technique)
        order += '),0) DESC,p.id'
    rows = db.execute('''WITH clock(year) AS (VALUES(?))
        SELECT p.id,p.name,coalesce(p.death,clock.year)-p.birth AS age,
        p.root,p.realm,p.aptitude,p.home,p.death,
        ''' + mastery_select + ''',
        EXISTS(SELECT 1 FROM practice_reservations r WHERE r.person=p.id AND r.released IS NULL),
        coalesce((SELECT group_concat(r.slot,', ') FROM practice_reservations r
            WHERE r.person=p.id AND r.released IS NULL),''),
        EXISTS(SELECT 1 FROM illness_episodes i WHERE i.person=p.id AND i.resolved IS NULL)
        FROM people p CROSS JOIN clock ''' +
                      joined + tail + ' ORDER BY ' + order + ' LIMIT 31 OFFSET ?',
                      (values[0], *select_values, *values[1:], *order_values, (filters.page - 1) * 30)).fetchall()
    if not rows:
        print('No people matched on this page.')
    for pid, name, age, root, realm, aptitude, home, death, mastery, busy, commitments, ill in rows[:30]:
        print(f'#{pid} {name} | age {age} | realm {realm} | root {root} | aptitude {aptitude}' +
              (f' | mastery {mastery}' if mastery is not None else '') +
              (f' | town #{home}' if home else '') + (f' | died {death}' if death is not None else '') +
              (f' | time: {commitments}' if busy else '') + (' | ill' if ill else ''))
    if len(rows) > 30:
        print(f'More people on page {filters.page+1}.')


def towns(db, args):
    """Towns.

    Parameters: db, args.
    """
    parser = arguments('towns')
    parser.add_argument('--terrain')
    parser.add_argument('--population', type=int)
    parser.add_argument('--shortage', action='store_true')
    parser.add_argument('--policy', choices=('granaries', 'roads', 'clinics', 'workshops'))
    parser.add_argument('--league', type=int)
    parser.add_argument('--sort', choices=('id', 'people', 'food',
                        'qi', 'treasury'), default='people')
    filters = parse(parser, args)
    where = []
    values = []
    for field, value in (('s.terrain', filters.terrain), ('c.policy', filters.policy), ('m.federation', filters.league)):
        if value is not None:
            where.append(field + '=?')
            values.append(value)
    if filters.population is not None:
        where.append('s.population>=?')
        values.append(filters.population)
    if filters.shortage:
        where.append('s.shortage>0')
    if filters.name:
        where.append('instr(lower(s.name),lower(?))>0')
        values.append(' '.join(filters.name))
    tail = ' WHERE ' + ' AND '.join(where) if where else ''
    sort = {'id': 's.id', 'people': 's.population DESC,s.id', 'food': 's.food DESC,s.id',
            'qi': 's.qi DESC,s.id', 'treasury': 'e.treasury DESC,s.id'}[filters.sort]
    rows = db.execute('''SELECT s.id,s.name,s.terrain,s.population,s.capacity,s.qi,s.food,
        s.shortage,e.treasury,c.policy,m.federation FROM settlements s
        JOIN settlement_economy e ON e.settlement=s.id JOIN councils c ON c.settlement=s.id
        LEFT JOIN federation_members m ON m.settlement=s.id AND m.left IS NULL''' +
                      tail + ' ORDER BY ' + sort + ' LIMIT 31 OFFSET ?', (*values, (filters.page - 1) * 30)).fetchall()
    if not rows:
        print('No settlements matched on this page.')
    for sid, name, terrain, pop, capacity, qi, food, shortage, money, policy, league in rows[:30]:
        print(f'#{sid} {name} | {terrain} | {pop:,}/{capacity:,} people | qi {qi} | food {food:,} '
              f'| shortage {shortage:,} | treasury {money:,} | {policy}' +
              (f' | league #{league}' if league else ''))
    if len(rows) > 30:
        print(f'More settlements on page {filters.page+1}.')
