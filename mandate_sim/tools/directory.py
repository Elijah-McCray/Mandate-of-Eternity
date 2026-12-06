"""Filter the people and town directories by operational world attributes."""

import argparse


def arguments(kind):
    parser=argparse.ArgumentParser(prog=kind,add_help=False,exit_on_error=False)
    parser.add_argument('name',nargs='*')
    parser.add_argument('--page',type=int,default=1)
    return parser


def parse(app, args):
    values,unknown=app.parse_known_args(args)
    if unknown or values.page<1:
        raise ValueError(f'Invalid search options for {app.prog}. Use a positive page.')
    return values


def people(db, year, args):
    parser=arguments('people')
    parser.add_argument('--town',type=int)
    parser.add_argument('--from-age',type=int)
    parser.add_argument('--to-age',type=int)
    parser.add_argument('--realm',type=int,choices=range(5))
    parser.add_argument('--root',type=int,choices=range(10))
    parser.add_argument('--status',choices=('alive','deceased','all'),default='all')
    parser.add_argument('--profession',choices=('farmer','miner','artisan','merchant','healer','scribe'))
    parser.add_argument('--organization',type=int)
    parser.add_argument('--sort',choices=('id','age','realm','aptitude','name'),default='id')
    filters=parse(parser,args)
    if filters.from_age is not None and filters.to_age is not None and filters.from_age>filters.to_age:
        raise ValueError('Minimum age must not exceed maximum age.')
    where=[]
    values=[year]
    joined='JOIN professions f ON f.person=p.id' if filters.profession else ''
    if filters.status=='alive':
        where.append('p.death IS NULL')
    elif filters.status=='deceased':
        where.append('p.death IS NOT NULL')
    for column,value in (('p.home',filters.town),('p.realm',filters.realm),('p.root',filters.root),
                         ('f.profession',filters.profession)):
        if value is not None:
            where.append(column+'=?')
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
    if filters.name:
        where.append('instr(lower(p.name),lower(?))>0')
        values.append(' '.join(filters.name))
    tail=' WHERE '+' AND '.join(where) if where else ''
    sort={'id':'p.id','age':'age DESC,p.id','realm':'p.realm DESC,p.id',
          'aptitude':'p.aptitude DESC,p.id','name':'p.name,p.id'}[filters.sort]
    rows=db.execute('''WITH clock(year) AS (VALUES(?))
        SELECT p.id,p.name,coalesce(p.death,clock.year)-p.birth AS age,
        p.root,p.realm,p.aptitude,p.home,p.death FROM people p CROSS JOIN clock '''
        +joined+tail+' ORDER BY '+sort+' LIMIT 30 OFFSET ?',(*values,(filters.page-1)*30)).fetchall()
    if not rows:
        print('No people matched.')
    for pid,name,age,root,realm,aptitude,home,death in rows:
        print(f'#{pid} {name} | age {age} | realm {realm} | root {root} | aptitude {aptitude}'
              + (f' | town #{home}' if home else '') + (f' | died {death}' if death is not None else ''))


def towns(db, args):
    parser=arguments('towns')
    parser.add_argument('--terrain')
    parser.add_argument('--population',type=int)
    parser.add_argument('--shortage',action='store_true')
    parser.add_argument('--policy',choices=('granaries','roads','clinics','workshops'))
    parser.add_argument('--league',type=int)
    parser.add_argument('--sort',choices=('id','people','food','qi','treasury'),default='people')
    filters=parse(parser,args)
    where=[]
    values=[]
    for field,value in (('s.terrain',filters.terrain),('c.policy',filters.policy),('m.federation',filters.league)):
        if value is not None:
            where.append(field+'=?')
            values.append(value)
    if filters.population is not None:
        where.append('s.population>=?')
        values.append(filters.population)
    if filters.shortage:
        where.append('s.shortage>0')
    if filters.name:
        where.append('instr(lower(s.name),lower(?))>0')
        values.append(' '.join(filters.name))
    tail=' WHERE '+' AND '.join(where) if where else ''
    sort={'id':'s.id','people':'s.population DESC,s.id','food':'s.food DESC,s.id',
          'qi':'s.qi DESC,s.id','treasury':'e.treasury DESC,s.id'}[filters.sort]
    rows=db.execute('''SELECT s.id,s.name,s.terrain,s.population,s.capacity,s.qi,s.food,
        s.shortage,e.treasury,c.policy,m.federation FROM settlements s
        JOIN settlement_economy e ON e.settlement=s.id JOIN councils c ON c.settlement=s.id
        LEFT JOIN federation_members m ON m.settlement=s.id AND m.left IS NULL'''
        +tail+' ORDER BY '+sort+' LIMIT 30 OFFSET ?',(*values,(filters.page-1)*30)).fetchall()
    if not rows:
        print('No settlements matched.')
    for sid,name,terrain,pop,capacity,qi,food,shortage,money,policy,league in rows:
        print(f'#{sid} {name} | {terrain} | {pop:,}/{capacity:,} people | qi {qi} | food {food:,} '
              f'| shortage {shortage:,} | treasury {money:,} | {policy}'
              + (f' | league #{league}' if league else ''))
