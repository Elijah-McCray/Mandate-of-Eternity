"""Karma ledger, heavenly recognition signals and epistemic separation.

Implements Sections 019 and 091 of the Mandate of Eternity specification:
- Causal, event-linked karmic ledger entries (merit, debt, oath, protection, harm)
- Cumulative authoritative balance strictly separated from perceived local omens
- Natural resolution/repayment cycles and karmic settlement on death/ascension
- Read-only observer inspection for both authoritative karma and local signals
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE karma_ledger(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    counterpart INTEGER REFERENCES people(id),
    settlement INTEGER REFERENCES settlements(id),
    year INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN (
        'merit','stewardship','oath_kept','oath_broken','harm','debt','repayment','decay'
    )),
    delta INTEGER NOT NULL,
    event INTEGER REFERENCES events(id),
    detail TEXT NOT NULL
);
CREATE INDEX karma_by_person ON karma_ledger(person,year DESC,id DESC);
CREATE INDEX karma_by_site ON karma_ledger(settlement,year DESC,id DESC);
CREATE TABLE karma_balances(
    person INTEGER PRIMARY KEY REFERENCES people(id),
    merit INTEGER NOT NULL DEFAULT 0,
    burden INTEGER NOT NULL DEFAULT 0,
    net INTEGER NOT NULL DEFAULT 0,
    last_updated INTEGER NOT NULL
);
CREATE TABLE heavenly_omens(
    id INTEGER PRIMARY KEY,
    person INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    tone TEXT NOT NULL CHECK(tone IN ('auspicious','balanced','troubled','warning')),
    clarity INTEGER NOT NULL CHECK(clarity BETWEEN 10 AND 100),
    perceived_detail TEXT NOT NULL
);
CREATE INDEX omens_by_person ON heavenly_omens(person,year DESC,id DESC);
CREATE INDEX omens_by_site ON heavenly_omens(settlement,year DESC,id DESC);
"""


@dataclass(frozen=True)
class KarmaRule:
    """Karma rule data and behavior."""
    event_kind: str
    karma_kind: str
    delta: int
    label: str


EVENT_KARMA_RULES = (
    KarmaRule('habitat_restored', 'stewardship', 6, 'funded habitat recovery'),
    KarmaRule('civic_facility_opened', 'merit', 4, 'supported public works'),
    KarmaRule('local_technique_lesson_completed', 'merit', 3, 'passed on cultivation instruction'),
    KarmaRule('breakthrough', 'merit', 2, 'attained a higher cultivation realm'),
    KarmaRule('case_resolved', 'debt', 0, 'participated in civic adjudication'),
    KarmaRule('petition_accepted', 'merit', 3, 'championed a successful civic petition'),
    KarmaRule('spiritual_art_crafted', 'merit', 2, 'crafted a restorative spiritual art'),
    KarmaRule('puppet_fabricated', 'stewardship', 2, 'built a maintained civic construct'),
    KarmaRule('sect_dispute_compromise', 'merit', 4, 'mediated a sect compromise'),
    KarmaRule('sect_dispute_escalated', 'harm', -4, 'participated in an escalated sect dispute'),
)


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def post_entry(db, person, year, kind, delta, detail, *, counterpart=None, settlement=None, event=None):
    """Append an immutable karma ledger entry and update the authoritative balance."""
    if not delta:
        return None
    if event is not None and db.execute(
        'SELECT 1 FROM karma_ledger WHERE person=? AND event=? AND kind=?',
        (person, event, kind),
    ).fetchone():
        return None
    entry_id = db.execute(
        '''INSERT INTO karma_ledger
        (person,counterpart,settlement,year,kind,delta,event,detail)
        VALUES(?,?,?,?,?,?,?,?)''',
        (person, counterpart, settlement, year, kind, delta, event, detail),
    ).lastrowid
    merit_add = delta if delta > 0 else 0
    burden_add = -delta if delta < 0 else 0
    db.execute(
        '''INSERT INTO karma_balances(person,merit,burden,net,last_updated)
           VALUES(?,?,?,?,?)
           ON CONFLICT(person) DO UPDATE SET
               merit=merit+excluded.merit,
               burden=burden+excluded.burden,
               net=net+excluded.net,
               last_updated=excluded.last_updated''',
        (person, merit_add, burden_add, delta, year),
    )
    return entry_id


def harvest_events(db, year):
    """Scan current-year chronicle events and record causal karma movements."""
    rule_map = {r.event_kind: r for r in EVENT_KARMA_RULES if r.delta != 0}
    kinds = tuple(rule_map)
    placeholders = ','.join('?' for _ in kinds)
    rows = db.execute(
        f'''SELECT e.id,e.kind,e.person,p.home,e.detail FROM events e
            JOIN people p ON p.id=e.person
            WHERE e.year=? AND e.person IS NOT NULL AND e.kind IN ({placeholders})
            ORDER BY e.id LIMIT 120''',
        (year, *kinds),
    ).fetchall()
    posted = 0
    for ev_id, ekind, pid, site, detail in rows:
        rule = rule_map[ekind]
        if post_entry(db, pid, year, rule.karma_kind, rule.delta, f'{rule.label}: {detail}',
                      settlement=site, event=ev_id):
            posted += 1
    return posted


def harvest_bonds(db, year):
    """Translate newly recorded estrangements/betrayals or sworn bonds into karma."""
    if not _table_exists(db, 'bond_history'):
        return 0
    rows = db.execute(
        '''SELECT
            b.first,
            b.second,
            b.new_kind,
            b.reason,
            p.home
        FROM bond_history b JOIN people p ON p.id=b.first
           WHERE b.year=? AND b.new_kind IN ('sworn','estranged')
           ORDER BY b.id LIMIT 40''',
        (year,),
    ).fetchall()
    posted = 0
    for first_p, second_p, new_kind, reason, site in rows:
        if new_kind == 'sworn':
            if post_entry(db, first_p, year, 'oath_kept', 2, f'sworn bond with #{second_p}',
                          counterpart=second_p, settlement=site):
                posted += 1
            if post_entry(db, second_p, year, 'oath_kept', 2, f'sworn bond with #{first_p}',
                          counterpart=first_p, settlement=site):
                posted += 1
        elif new_kind == 'estranged':
            if post_entry(db, first_p, year, 'oath_broken', -3, f'estrangement: {reason}',
                          counterpart=second_p, settlement=site):
                posted += 1
    return posted


def emit_omens(db, year, seed):
    """Emit vague, non-omniscient local heavenly-recognition omens for notable cultivators."""
    rows = db.execute(
        '''SELECT
            b.person,
            b.net,
            b.burden,
            p.home,
            p.realm
        FROM karma_balances b
           JOIN people p ON p.id=b.person
           WHERE p.death IS NULL AND p.home IS NOT NULL AND p.realm>=1
           AND (abs(b.net)>=8 OR b.burden>=6)
           ORDER BY abs(b.net) DESC,b.person LIMIT 25'''
    ).fetchall()
    emitted = 0
    for pid, net, burden, site, realm in rows:
        rng = rng_for(seed, 'karma-omen', pid, year)
        if rng.randrange(100) >= 25:
            continue
        clarity = max(15, min(90, 25 + realm * 10 + rng.randrange(-10, 16)))
        if net >= 15:
            tone = 'auspicious'
            text = 'soft dawn haze lingers above the courtyard during meditation'
        elif burden >= 12 or net <= -8:
            tone = 'warning'
            text = 'unsettled wind breaks incense smoke before the altar'
        elif net <= -3:
            tone = 'troubled'
            text = 'a faint chill gathers around the eaves after dusk'
        else:
            tone = 'balanced'
            text = 'quiet sky and steady lantern flame mark the evening watch'
        db.execute(
            '''INSERT INTO heavenly_omens(person,settlement,year,tone,clarity,perceived_detail)
               VALUES(?,?,?,?,?,?)''',
            (pid, site, year, tone, clarity, text),
        )
        emitted += 1
    return emitted


def tribulation_modifier(db, person):
    """Return a bounded breakthrough chance adjustment (-6 to +6) from authoritative karma."""
    if not _table_exists(db, 'karma_balances'):
        return 0
    row = db.execute('SELECT net FROM karma_balances WHERE person=?', (person,)).fetchone()
    if not row:
        return 0
    net = row[0]
    return max(-6, min(6, net // 6))


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'karma-law'):
        return
    seed = int(world.meta('seed'))
    harvest_events(world.db, year)
    harvest_bonds(world.db, year)
    emit_omens(world.db, year, seed)


def inspect(db, person, page=1):
    """Inspect.

    Parameters: db, person, page.
    """
    bal = db.execute(
        'SELECT merit,burden,net,last_updated FROM karma_balances WHERE person=?', (person,)
    ).fetchone()
    if bal and page == 1:
        print(
            f'Authoritative karma for person #{person}: '
            f'merit +{bal[0]} | burden -{bal[1]} | net {bal[2]:+d} (updated yr {bal[3]})'
        )
    for yr, kind, delta, cp, detail in page_rows(
        db,
        '''SELECT year,kind,delta,counterpart,detail FROM karma_ledger
           WHERE person=? ORDER BY year DESC,id DESC''',
        (person,),
        page,
    ):
        cp_note = f' (with #{cp})' if cp is not None else ''
        print(f'  Year {yr} [{kind}] {delta:+d}{cp_note} | {detail}')


def inspect_omens(db, site, page=1):
    """Inspect omens.

    Parameters: db, site, page.
    """
    for oid, yr, pid, tone, clarity, detail in page_rows(
        db,
        '''SELECT id,year,person,tone,clarity,perceived_detail FROM heavenly_omens
           WHERE settlement=? ORDER BY year DESC,id DESC''',
        (site,),
        page,
    ):
        print(
            f'Omen #{oid} yr {yr} | person #{pid} [{tone}] (clarity {clarity}%) | {detail}'
        )
