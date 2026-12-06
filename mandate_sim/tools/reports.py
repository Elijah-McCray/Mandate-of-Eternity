"""Streaming CSV and JSON Lines exports for observable simulation records."""

import csv
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Dataset:
    description: str
    select: str
    reviewed_year: str
    order: str


DATASETS={
    'census':Dataset('annual world population and cultivation',
        'SELECT year,population,births,deaths,breakthroughs,cultivators FROM yearly', 'year','year'),
    'people':Dataset('individual residents and archived people',
        '''SELECT p.id,p.name,p.birth,p.death,p.sex,p.mother,p.father,p.root,p.aptitude,p.realm,p.progress,
            p.home,s.name AS settlement FROM people p LEFT JOIN settlements s ON s.id=p.home''',
        'p.birth','p.id'),
    'events':Dataset('world chronicle',
        'SELECT id,year,kind,person,detail FROM events','year','year,id'),
    'settlements':Dataset('settlement population and food',
        '''SELECT y.settlement,s.name,s.terrain,y.year,y.population,y.food,y.harvest,y.shortage
            FROM settlement_years y JOIN settlements s ON s.id=y.settlement''',
        'y.year','y.year,y.settlement'),
    'economy':Dataset('labor, materials, and public accounts',
        '''SELECT y.settlement,s.name,y.year,y.farmers,y.miners,y.artisans,y.merchants,y.healers,y.scribes,
            y.ore,y.tools,y.infrastructure,y.treasury,y.taxes FROM economy_years y
            JOIN settlements s ON s.id=y.settlement''',
        'y.year','y.year,y.settlement'),
    'births':Dataset('recorded births and biological parent IDs',
        '''SELECT p.id,p.name,p.birth,p.mother,p.father,p.root,p.aptitude,p.home
            FROM people p WHERE p.mother IS NOT NULL OR p.father IS NOT NULL''',
        'p.birth','p.birth,p.id'),
    'cultivators':Dataset('individual residents with attained realms',
        'SELECT id,name,birth,death,realm,progress,root,home FROM people WHERE realm>0',
        'birth','realm DESC,id'),
    'arts':Dataset('technique lineage, invention, and loss',
        '''SELECT id,name,founder,parent,year,affinity,power,difficulty,lost_year FROM techniques''',
        'year','year,id'),
    'knowledge':Dataset('personal technique holdings including teachers or manuscripts',
        '''SELECT k.person,p.name AS holder,k.technique,t.name,k.learned,k.mastery,k.source,k.manuscript
            FROM knowledge k JOIN people p ON p.id=k.person JOIN techniques t ON t.id=k.technique''',
        'k.learned','k.learned,k.person,k.technique'),
    'schools':Dataset('school examinations and outcomes',
        '''SELECT e.person,p.name,e.school,e.year,e.score,e.distinction FROM school_exams e
            JOIN people p ON p.id=e.person''',
        'e.year','e.year,e.school,e.person'),
    'households':Dataset('household partnerships, homes, and savings',
        'SELECT id,home,founder,partner,steward,founded,dissolved,savings FROM households',
        'founded','founded,id'),
    'roads':Dataset('annual road condition and closures',
        'SELECT first,second,year,condition,blocked,wear FROM road_conditions',
        'year','year,first,second'),
    'water':Dataset('yearly downstream water, usage, and shortage',
        '''SELECT settlement,year,local_runoff,inflow,used,outflow,requirement,irrigation,shortage
            FROM water_years''',
        'year','year,settlement'),
    'goods':Dataset('quoted craft-market prices and quantities',
        'SELECT settlement,product,year,price,available,desired FROM goods_prices',
        'year','year,settlement,product'),
}


def query_specification(dataset, start, end):
    fields=[]
    args=[]
    if start is not None:
        fields.append(f'{dataset.reviewed_year}>=?')
        args.append(start)
    if end is not None:
        fields.append(f'{dataset.reviewed_year}<=?')
        args.append(end)
    # Base filters are part of the fixed catalog. Parenthesize them before
    # adding year predicates so OR-based filters keep their scope.
    base,separator,constraint=dataset.select.partition(' WHERE ')
    if separator:
        fields.insert(0,f'({constraint})')
    filtered=base+(' WHERE '+' AND '.join(fields) if fields else '')
    return filtered+' ORDER BY '+dataset.order,args


def csv_cell(value):
    if isinstance(value,str) and value[:1] in ('=','+','-','@','\t','\r'):
        return "'"+value
    return value


def write_csv(destination, columns, rows):
    writer=csv.writer(destination)
    writer.writerow(columns)
    count=0
    for values in rows:
        writer.writerow(map(csv_cell,values))
        count+=1
    return count


def write_json(destination, columns, rows):
    count=0
    for values in rows:
        destination.write(json.dumps(dict(zip(columns,values)),ensure_ascii=False)+'\n')
        count+=1
    return count


WRITERS={'.csv':write_csv,'.jsonl':write_json}


def output(world, name, destination, start=None, end=None):
    descriptor=DATASETS.get(name)
    target=Path(destination).expanduser()
    select=WRITERS.get(target.suffix.lower())
    if descriptor is None or select is None:
        raise ValueError('Choose a listed dataset and a .csv or .jsonl destination.')
    if start is not None and end is not None and start>end:
        raise ValueError('The start year must not follow the end year.')
    query,args=query_specification(descriptor,start,end)
    char_set='utf-8-sig' if target.suffix.lower()=='.csv' else 'utf-8'
    try:
        with target.open('x',encoding=char_set,newline='') as stream, world.db:
            world.db.execute('BEGIN')
            cursor=world.db.execute(query,args)
            columns=[column[0] for column in cursor.description]
            count=select(stream,columns,cursor)
    except FileExistsError as error:
        raise ValueError('Refusing to overwrite an existing report.') from error
    except OSError as error:
        raise ValueError(f'Unable to write report: {error}') from error
    print(f'Exported {count:,} rows to {target.resolve()}')


def command(world, args):
    if not args:
        for key,dataset in DATASETS.items():
            print(f'{key} | {dataset.description}')
        return
    if not 2<=len(args)<=4:
        raise ValueError('Use export DATASET PATH [FROM_YEAR] [TO_YEAR].')
    output(world,args[0],args[1],int(args[2]) if len(args)>2 else None,
           int(args[3]) if len(args)>3 else None)
