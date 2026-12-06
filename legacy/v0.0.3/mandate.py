"""Mandate of Eternity v0.0.3: headless SQLite simulation prototype."""
import argparse
import random
import sqlite3
import time
import society
import civilization
import cultivation
import shlex
from pathlib import Path

REALMS = ('Mortal', 'Qi Refining', 'Foundation Establishment', 'Golden Core', 'Nascent Soul')
SURNAMES = ('Lin','Shen','Zhao','Li','Chen','Wang','Luo','Xiao','Gu','Ye','Su','Bai')
GIVEN = ('Tian','Feng','Yuan','Mei','Xue','Ming','Yue','Hao','Qing','Lan','Jing','An')
ROOTS = ('None','Metal','Wood','Water','Fire','Earth','Lightning','Ice','Wind','Space')
SCHEMA = '''
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE people(id INTEGER PRIMARY KEY, name TEXT NOT NULL, sex INTEGER NOT NULL,
 birth INTEGER NOT NULL, death INTEGER, lifespan INTEGER NOT NULL,
 mother INTEGER REFERENCES people(id), father INTEGER REFERENCES people(id),
 root INTEGER NOT NULL, aptitude INTEGER NOT NULL, strength INTEGER NOT NULL,
 comprehension INTEGER NOT NULL, ambition INTEGER NOT NULL, loyalty INTEGER NOT NULL,
 bone INTEGER NOT NULL, physique INTEGER NOT NULL, realm INTEGER NOT NULL, progress INTEGER NOT NULL);
CREATE INDEX mother_idx ON people(mother);
CREATE INDEX father_idx ON people(father);
CREATE TABLE events(id INTEGER PRIMARY KEY, year INTEGER NOT NULL, kind TEXT NOT NULL,
 person INTEGER REFERENCES people(id), detail TEXT NOT NULL);
CREATE INDEX event_person ON events(person,year);
CREATE TABLE yearly(year INTEGER PRIMARY KEY, population INTEGER NOT NULL, births INTEGER NOT NULL,
 deaths INTEGER NOT NULL, breakthroughs INTEGER NOT NULL, cultivators INTEGER NOT NULL);
'''

class World:
    def __init__(self, filename):
        self.db = sqlite3.connect(filename)
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=NORMAL')
        if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone():
            self.migrate()
    def migrate(self):
        version=int(self.meta('version'))
        if version==3:
            return
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            version=int(self.meta('version'))
            if version==3:
                return
            if version not in (1,2):
                raise ValueError('Unsupported save version.')
            schemas = [civilization.SCHEMA,cultivation.SCHEMA]
            if version==1:
                schemas.insert(0,society.SCHEMA)
                self.db.execute("INSERT OR IGNORE INTO meta VALUES('full_logging','0')")
            for schema in schemas:
                for statement in schema.split(';'):
                    if statement.strip():
                        self.db.execute(statement)
            civilization.install(self)
            self.db.execute("UPDATE meta SET value='3' WHERE key='version'")
    def close(self):
        self.db.close()
    def meta(self, key):
        return self.db.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()[0]
    @property
    def year(self): return int(self.meta('year'))
    def initialize(self, population=1_000_000, seed=42, preset='mortals'):
        if population < 1: raise ValueError('Population must be positive.')
        if preset not in ('dawn','mortals','cultivation'): raise ValueError('Unknown preset.')
        rng=random.Random(seed)
        def rows():
            for i in range(1,population+1):
                age=rng.randrange(1,71); sex=rng.randrange(2)
                root=rng.randrange(1,6) if rng.random()<.12 else 0
                if root and rng.random()<.015: root=rng.randrange(6,len(ROOTS))
                realm=1 if preset=='cultivation' and root and age>=16 and rng.random()<.35 else 0
                yield (i,rng.choice(SURNAMES)+' '+rng.choice(GIVEN),sex,-age,None,rng.randrange(72,101)+realm*35,None,None,root,rng.randrange(101),rng.randrange(101),rng.randrange(101),rng.randrange(101),rng.randrange(101),int(rng.random()<.0001),int(rng.random()<.001),realm,0)
        self.db.executescript(SCHEMA)
        with self.db:
            self.db.executemany('INSERT INTO meta VALUES(?,?)',[('year','0'),('seed',str(seed)),('preset',preset),('version','1')])
            self.db.executemany('INSERT INTO people VALUES('+','.join('?'*18)+')',rows())
            self.db.execute("INSERT INTO events(year,kind,detail) VALUES(0,'world_created',?)",(f'{population} founders; earlier ancestry unknown',))
            self.snapshot(0,0,0,0)
        self.migrate()
    def snapshot(self,year,births,deaths,breakthroughs):
        population,cultivators=self.db.execute('SELECT count(*),coalesce(sum(realm>0),0) FROM people WHERE death IS NULL').fetchone()
        self.db.execute('INSERT INTO yearly VALUES(?,?,?,?,?,?)',(year,population,births,deaths,breakthroughs,cultivators))
    def step(self):
        y=self.year+1
        # Integer pseudo-random hashes are stable by entity, seed, and year.
        salt=(int(self.meta('seed'))%1000003+y*7919)%1000003
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            if self.year != y-1:
                raise ValueError('Another process advanced this world. Retry from the current year.')
            civilization.food_cycle(self.db,y,salt)
            dead=self.db.execute('INSERT INTO events(year,kind,person,detail) SELECT ?,\'death\',id,\'natural lifespan\' FROM people WHERE death IS NULL AND ?-birth>=lifespan',(y,y)).rowcount
            self.db.execute('UPDATE people SET death=? WHERE death IS NULL AND ?-birth>=lifespan',(y,y))
            dead += civilization.famine(self.db,y,salt)
            cultivation.train(self.db,y,self.meta('preset'))
            threshold='death IS NULL AND realm<4 AND progress>=100*(realm+1)'
            breaks=self.db.execute(f"INSERT INTO events(year,kind,person,detail) SELECT ?,'breakthrough',id,'realm '||(realm+1) FROM people WHERE {threshold}",(y,)).rowcount
            self.db.execute(f'UPDATE people SET realm=realm+1,progress=0,lifespan=lifespan+35*(realm+1) WHERE {threshold}')
            civilization.pair_parents(self.db,y,salt)
            last=self.db.execute('SELECT coalesce(max(id),0) FROM people').fetchone()[0]
            # Inherited aptitude and root, with bounded variation and a rare mutation.
            births=self.db.execute('''INSERT INTO people(name,sex,birth,death,lifespan,mother,father,root,aptitude,strength,comprehension,ambition,loyalty,bone,physique,realm,progress,home)
            SELECT substr(m.name,1,instr(m.name,' ')-1)||' Child-'||p.mother||'-'||?, ((p.mother*31+p.father*17+?)%2),?,NULL,
            72+((p.mother*37+p.father*19+?)%29),m.id,f.id,
            CASE WHEN ((p.mother*101+p.father*59+?)%1000)<8 THEN 1+((p.mother+?)%9) WHEN ((p.mother*73+?)%2)=0 THEN m.root ELSE f.root END,
            max(0,min(100,(m.aptitude+f.aptitude)/2+((p.mother*53+p.father*29+?)%31)-15)),
            (m.strength+f.strength)/2,(m.comprehension+f.comprehension)/2,
            ((p.mother*61+p.father*17+?)%101),((p.mother*41+p.father*23+?)%101),
            CASE WHEN ((p.mother*137+p.father*97+?)%10000)<1 OR ((m.bone+f.bone)>0 AND (p.mother+?)%4=0) THEN 1 ELSE 0 END,
            CASE WHEN ((p.mother*113+p.father*43+?)%1000)<1 OR ((m.physique+f.physique)>0 AND (p.father+?)%4=0) THEN 1 ELSE 0 END,0,0,m.home
            FROM parents p JOIN people m ON m.id=p.mother JOIN people f ON f.id=p.father ORDER BY p.mother''',(y,salt,y,salt,salt,salt,salt,salt,salt,salt,salt,salt,salt,salt)).rowcount
            self.db.execute("INSERT INTO events(year,kind,person,detail) SELECT ?,'birth',id,'recorded parents' FROM people WHERE id>?",(y,last))
            civilization.migrate_residents(self.db,y,salt)
            civilization.snapshot(self.db,y)
            cultivation.step(self,y,last)
            society.step(self,y)
            self.db.execute("UPDATE meta SET value=? WHERE key='year'",(str(y),))
            self.snapshot(y,births,dead,breaks)
        return births,dead,breaks
    def stats(self):
        row=self.db.execute('SELECT * FROM yearly ORDER BY year DESC LIMIT 1').fetchone()
        total=self.db.execute('SELECT count(*) FROM people').fetchone()[0]
        print(f'Year {row[0]:,} | Living: {row[1]:,} | Cultivators: {row[5]:,} | Archived deceased: {total-row[1]:,}')
        print(f'Last year: {row[2]:,} births | {row[3]:,} deaths | {row[4]:,} breakthroughs')
        lifetime=self.db.execute('SELECT sum(births),sum(deaths),sum(breakthroughs) FROM yearly').fetchone()
        print(f'Lifetime: {lifetime[0]:,} births | {lifetime[1]:,} deaths | {lifetime[2]:,} breakthroughs')
        social=self.db.execute('SELECT coalesce(sum(decisions),0),coalesce(sum(agreements),0),coalesce(sum(cooperation),0),coalesce(sum(betrayals),0),coalesce(sum(reconciliations),0) FROM social_yearly').fetchone()
        print(f'Social lifetime: {social[0]:,} decisions | {social[1]:,} agreements | {social[2]:,} cooperative actions | {social[3]:,} betrayals | {social[4]:,} reconciliations')
        for realm,n in self.db.execute('SELECT realm,count(*) FROM people WHERE death IS NULL GROUP BY realm'):
            print(f'  {REALMS[realm]}: {n:,}')
        towns, capacity, shortage = self.db.execute('''SELECT count(*),sum(capacity),
            sum(shortage>0) FROM settlements''').fetchone()
        print(f'Settlements: {towns:,} | carrying capacity: {capacity:,} | with food shortages: {shortage:,}')
    def person(self,pid):
        cur=self.db.execute('SELECT * FROM people WHERE id=?',(pid,)); r=cur.fetchone()
        if not r: print('No such person.'); return
        for col,v in zip(cur.description,r):
            if col[0]=='realm': v=REALMS[v]
            elif col[0]=='root': v=ROOTS[v]
            elif col[0]=='sex': v=('female','male')[v]
            elif col[0]=='home' and v is not None:
                v=f'#{v} '+self.db.execute('SELECT name FROM settlements WHERE id=?',(v,)).fetchone()[0]
            print(f'{col[0]:15} {v if v is not None else "unknown / none"}')
        print('Age:',(r[4] if r[4] is not None else self.year)-r[3])
        cultivation.inspect_person(self.db,pid)
    def descendants(self,pid,depth=3):
        # Generation-bounded traversal; deduplicated IDs, indexed parent edges.
        if not 1<=depth<=50: raise ValueError('Depth must be 1–50.')
        seen={pid}; frontier={pid}
        for generation in range(1,depth+1):
            following=set()
            for parent in sorted(frontier):
                following.update(x[0] for x in self.db.execute('SELECT id FROM people WHERE mother=? UNION SELECT id FROM people WHERE father=?',(parent,parent)))
            following-=seen
            if not following: break
            print(f'Generation {generation}: {len(following):,} unique descendants')
            for child in sorted(following)[:20]:
                print(' ',*self.db.execute('SELECT id,name FROM people WHERE id=?',(child,)).fetchone())
            if len(following)>20: print('  ... (20 displayed)')
            seen.update(following); frontier=following
    def ancestors(self,pid,depth=3):
        if not 1<=depth<=50: raise ValueError('Depth must be 1–50.')
        seen={pid}; frontier={pid}
        for generation in range(1,depth+1):
            following=set()
            for person in frontier:
                row=self.db.execute('SELECT mother,father FROM people WHERE id=?',(person,)).fetchone()
                if row: following.update(x for x in row if x is not None)
            following-=seen
            if not following: break
            print(f'Generation {generation}: {len(following):,} unique ancestors')
            for ancestor in sorted(following)[:20]:
                print(' ',*self.db.execute('SELECT id,name FROM people WHERE id=?',(ancestor,)).fetchone())
            if len(following)>20: print('  ... (20 displayed)')
            seen.update(following); frontier=following
    def history(self,pid,limit=100):
        for r in self.db.execute('''SELECT e.id,e.year,e.kind,e.detail FROM events e WHERE e.person=? OR e.id IN
        (SELECT event FROM decisions WHERE target=? AND event IS NOT NULL) ORDER BY e.year DESC,e.id DESC LIMIT ?''',(pid,pid,limit)):
            print(*r)
    def event(self,eid):
        row=self.db.execute('SELECT id,year,kind,person,detail FROM events WHERE id=?',(eid,)).fetchone()
        if not row: print('No such event.'); return
        print(f'Event #{row[0]} | Year {row[1]} | {row[2]} | Person #{row[3]} | {row[4]}')
        decision=self.db.execute('SELECT id,actor,target,goal,action,scores,factors FROM decisions WHERE event=?',(eid,)).fetchone()
        if decision:
            print(f'Decision #{decision[0]}: #{decision[1]} -> #{decision[2]} | {decision[3]} | {decision[4]}')
            print('Scores:',decision[5]); print('Factors:',decision[6])
    def search(self,term,limit=30,offset=0):
        for row in self.db.execute('SELECT id,name,birth,death,realm FROM people WHERE name LIKE ? ORDER BY id LIMIT ? OFFSET ?',(f'%{term}%',limit,offset)):
            print(f'#{row[0]} {row[1]} | born {row[2]} | {"alive" if row[3] is None else "died "+str(row[3])} | {REALMS[row[4]]}')
    def social_stats(self):
        for r in self.db.execute('SELECT * FROM social_yearly ORDER BY year DESC LIMIT 20'):
            print(f'Year {r[0]}: {r[1]:,} decisions, {r[2]:,} agreements, {r[3]:,} cooperative actions, {r[4]:,} betrayals, {r[5]:,} reconciliations')
    def social_events(self,kind,limit=30):
        for r in self.db.execute('SELECT id,year,person,detail FROM events WHERE kind=? ORDER BY year DESC,id DESC LIMIT ?',(kind,limit)): print(*r)

    def chronicle(self,args):
        parser=argparse.ArgumentParser(prog='chronicle',add_help=False,exit_on_error=False)
        parser.add_argument('text',nargs='?',default='')
        parser.add_argument('--kind')
        parser.add_argument('--from',dest='start',type=int,default=0)
        parser.add_argument('--to',dest='end',type=int,default=self.year)
        parser.add_argument('--person',type=int)
        parser.add_argument('--page',type=int,default=1)
        filters, extra=parser.parse_known_args(args)
        if extra or filters.page<1 or filters.start>filters.end:
            raise ValueError('Use chronicle [TEXT] [--kind KIND] [--from YEAR] [--to YEAR] [--person ID] [--page N]')
        clauses=['e.year BETWEEN ? AND ?']
        values=[filters.start,filters.end]
        if filters.kind:
            clauses.append('e.kind=?')
            values.append(filters.kind)
        if filters.text:
            clauses.append('instr(lower(e.detail),lower(?))>0')
            values.append(filters.text)
        if filters.person is not None:
            clauses.append('''(e.person=? OR e.id IN
                (SELECT event FROM decisions WHERE target=? AND event IS NOT NULL))''')
            values.extend((filters.person,filters.person))
        values.append((filters.page-1)*30)
        query='SELECT e.id,e.year,e.kind,e.person,e.detail FROM events e WHERE '
        for row in self.db.execute(query+' AND '.join(clauses)+' ORDER BY e.year DESC,e.id DESC LIMIT 30 OFFSET ?',values):
            print(f'#{row[0]} | year {row[1]} | {row[2]} | person {row[3] or "-"} | {row[4]}')

EXPLORATION_COMMANDS = (
    'map | settlement ID | knowledge ID | plan ID | techniques [PAGE] | technique ID\n'
    'organizations [PAGE] | organization ID | chronicle [TEXT] [--kind KIND] '
    '[--from YEAR] [--to YEAR] [--person ID] [--page N]'
)

def interactive(w):
    print('MANDATE OF ETERNITY — v0.0.3 | world automatically saved')
    menu='1 Stats | 2 Advance years | 3 Person | 4 Descendants | 5 Ancestors | 6 History | 7 Personality | 8 Relationships | 9 Decisions | 10 Social stats | 11 Search | 0 Quit'
    print(menu)
    print('Direct commands: stats | advance YEARS | person ID | descendants ID [DEPTH] | ancestors ID [DEPTH] | history ID | personality ID | relationships ID | decisions ID | social | events betrayal | event ID | search NAME [--page N] | logging on/off | quit')
    print(EXPLORATION_COMMANDS)
    w.stats()
    while True:
        try:
            parts=shlex.split(input('> '))
            if not parts: continue
            cmd=parts[0].lower()
            if cmd=='help': print(menu); print(EXPLORATION_COMMANDS); continue
            if cmd in ('0','1','2','3','4','5','6','7','8','9','10','11'):
                cmd={'0':'quit','1':'stats','2':'advance','3':'person','4':'descendants','5':'ancestors','6':'history','7':'personality','8':'relationships','9':'decisions','10':'social','11':'search'}[cmd]
                parts=[cmd]+([input('Name: ')] if cmd=='search' else input('Years: ' if cmd=='advance' else 'Person ID: ').split() if cmd not in ('quit','stats','social') else [])
            if cmd in ('quit','exit'): break
            if cmd=='stats': w.stats()
            elif cmd=='advance':
                years=int(parts[1])
                if not 0<years<=100000: raise ValueError('Use 1–100000 years.')
                for i in range(years):
                    w.step()
                    if i%10==0 or i==years-1: print(f'Year {w.year:,}',flush=True)
                w.stats()
            elif cmd=='person': w.person(int(parts[1]))
            elif cmd=='descendants': w.descendants(int(parts[1]),int(parts[2]) if len(parts)>2 else 3)
            elif cmd=='ancestors': w.ancestors(int(parts[1]),int(parts[2]) if len(parts)>2 else 3)
            elif cmd=='history': w.history(int(parts[1]),int(parts[2]) if len(parts)>2 else 100)
            elif cmd=='personality': society.profile(w,int(parts[1]))
            elif cmd=='relationships': society.relationships(w,int(parts[1]),int(parts[2]) if len(parts)>2 else 30)
            elif cmd=='decisions': society.decisions(w,int(parts[1]),int(parts[2]) if len(parts)>2 else 20)
            elif cmd=='social': w.social_stats()
            elif cmd=='events': w.social_events(parts[1],int(parts[2]) if len(parts)>2 else 30)
            elif cmd=='event': w.event(int(parts[1]))
            elif cmd=='map': civilization.show_map(w.db)
            elif cmd=='settlement': civilization.overview(w.db,int(parts[1]))
            elif cmd=='knowledge': cultivation.inspect_knowledge(w.db,int(parts[1]))
            elif cmd=='plan': cultivation.inspect_person(w.db,int(parts[1]))
            elif cmd=='technique': cultivation.print_techniques(w.db,int(parts[1]))
            elif cmd=='organization': cultivation.print_organizations(w.db,int(parts[1]))
            elif cmd in ('techniques','organizations'):
                page=int(parts[1]) if len(parts)>1 else 1
                if page<1: raise ValueError('Page must be positive.')
                if cmd=='techniques': cultivation.print_techniques(w.db,page=page)
                else: cultivation.print_organizations(w.db,page=page)
            elif cmd=='chronicle': w.chronicle(parts[1:])
            elif cmd=='search':
                page=1
                if '--page' in parts:
                    j=parts.index('--page'); page=int(parts[j+1]); parts=parts[:j]
                if page<1 or len(parts)<2: raise ValueError('Use search NAME [--page N]')
                w.search(' '.join(parts[1:]),offset=(page-1)*30)
            elif cmd=='logging':
                if parts[1] not in ('on','off'): raise ValueError('Use logging on or logging off')
                with w.db: w.db.execute("UPDATE meta SET value=? WHERE key='full_logging'",('1' if parts[1]=='on' else '0',))
                print('Full decision logging:',parts[1])
            else: print('Unknown command. Use help.')
        except KeyboardInterrupt: print('\nInterrupted. Last committed year:',w.year)
        except EOFError: break
        except (ValueError,IndexError,AssertionError,argparse.ArgumentError) as e: print('Invalid command:',e)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('file')
    start=p.add_mutually_exclusive_group()
    start.add_argument('--new',action='store_true')
    start.add_argument('--from-save',type=Path,help='Copy an existing save into FILE before opening it')
    p.add_argument('--population',type=int,default=1_000_000)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--preset',choices=['dawn','mortals','cultivation'],default='mortals')
    p.add_argument('--advance',type=int,default=0)
    p.add_argument('--batch',action='store_true')
    a=p.parse_args()
    creating=a.new or a.from_save is not None
    if not creating and not Path(a.file).is_file(): p.error('World not found. Use --new or --from-save.')
    if a.advance<0: p.error('Advance must be nonnegative.')
    if a.new and a.population<1: p.error('Population must be positive.')
    if a.from_save is not None and not a.from_save.is_file(): p.error('Source save not found.')
    if creating:
        try:
            with Path(a.file).open('xb'):
                pass
        except FileExistsError:
            p.error('Refusing to overwrite existing file.')
    if a.from_save is not None:
        source=sqlite3.connect(a.from_save.resolve().as_uri()+'?mode=ro',uri=True)
        destination=sqlite3.connect(a.file)
        try:
            source.backup(destination)
        finally:
            destination.close()
            source.close()
    w=World(a.file)
    try:
        if a.new:
            t=time.perf_counter(); w.initialize(a.population,a.seed,a.preset); print(f'Created world in {time.perf_counter()-t:.2f}s')
        for _ in range(a.advance):
            t=time.perf_counter(); b,d,r=w.step(); print(f'Year {w.year}: {b:,} births, {d:,} deaths, {r:,} breakthroughs ({time.perf_counter()-t:.2f}s)',flush=True)
        if a.batch: w.stats()
        else: interactive(w)
    finally: w.close()
if __name__=='__main__': main()
