"""Typed, recorded world settings for simulation tuning."""

from dataclasses import dataclass


SCHEMA = """
CREATE TABLE world_settings(
    key TEXT PRIMARY KEY, value INTEGER NOT NULL, changed INTEGER NOT NULL
);
CREATE TABLE setting_changes(
    id INTEGER PRIMARY KEY, key TEXT NOT NULL, year INTEGER NOT NULL,
    before_value INTEGER NOT NULL, after_value INTEGER NOT NULL
);
CREATE INDEX setting_history ON setting_changes(key,year,id);
"""


@dataclass(frozen=True)
class Setting:
    default: int
    minimum: int
    maximum: int
    description: str


SETTINGS={
    'decision-broker':Setting(0,0,2,'0 local scoring, 1 replay recorded advice, 2 allow registered bounded advice'),
    'dao-assimilation':Setting(0,0,1,'enable identity drift from sustained Dao integration'),
    'karma-law':Setting(0,0,1,'enable temporary metaphysical ties from personal commitments'),
    'heavenly-signals':Setting(0,0,1,'enable local resonance after high-realm stabilization'),
    'public-commissions':Setting(3,0,12,'public production slots per settlement'),
    'research-season-cost':Setting(2,0,40,'public coins spent per funded mentor-apprentice research season'),
    'field-recovery':Setting(2,0,10,'annual dissipation of field pollution'),
    'ambient-renewal':Setting(100,0,500,'percent of the local ambient qi renewal rate'),
    'practice-days':Setting(45,0,150,'target days per year for ordinary personal cultivation'),
    'seclusion-places':Setting(3,0,100,'seclusion places at a fully maintained site'),
    'group-practice-seats':Setting(5,0,24,'learner places in each guided sect practice session'),
    'long-retreat-years':Setting(12,4,500,'planned years for exceptional long contemplation'),
    'imprint-chance':Setting(35,0,100,'percent chance of a trace at a compatible high-realm trial'),
    'qi-support-limit':Setting(12,0,35,'largest local qi transfer, zero disables new support'),
    'qi-repayment-years':Setting(3,1,20,'years before the first reserve repayment attempt'),
    'birth-rate':Setting(100,0,180,'percentage of the local household birth quota'),
    'realm-lifespan':Setting(35,0,150,'lifespan years added per realm level at breakthrough'),
    'trial-perfection':Setting(82,65,100,'minimum quality for a perfect high-realm transformation'),
    'trial-severity':Setting(100,25,200,'percentage scale for the consequences of high-realm setbacks'),
    'visitor-rate':Setting(100,0,400,'percentage of the base upper-realm visitor frequency'),
    'expedition-rate':Setting(100,0,200,'percentage of normal sect expedition participation'),
    'frontier-enabled':Setting(1,0,1,'whether surveyed sites may become settlements'),
    'social-cohort-years':Setting(20,5,120,'interval between routine adult social evaluations'),
    'planning-slots':Setting(20,0,120,'number of concurrent personal plans selected per settlement'),
    'foundation-research':Setting(1,0,1,'allow new foundation studies, lessons and adoptions'),
    'documentary-colloquia':Setting(1,0,1,'allow new funded curriculum discussions'),
    'municipal-credit':Setting(1,0,1,'allow new municipal household advances'),
    'household-civic-supply':Setting(1,0,1,'allow new civic purchases from household joineries'),
    'craft-mentoring':Setting(1,0,1,'allow new lessons from documented ordinary craft work'),
    'school-tutoring':Setting(1,0,1,'allow new short scheduled school tutoring sessions'),
    'scheduled-civic-repairs':Setting(1,0,1,'allow scheduled preventive civic building repairs'),
    'advisor-year-budget':Setting(20,0,500,'maximum new local advisor requests per world year'),
    'household-repairs':Setting(1,0,1,'allow new paid household object repairs'),
    'god-mode':Setting(0,0,1,'enable optional audited god-mode interventions'),
    'ascension-enabled':Setting(1,0,1,'allow lawful high-realm ascension departures'),
    'encounters-enabled':Setting(1,0,1,'enable abstract spiritual encounters and duels'),
    'auctions-enabled':Setting(1,0,1,'enable periodic settlement and sect auctions'),
}


def get(db, key):
    row=db.execute('SELECT value FROM world_settings WHERE key=?',(key,)).fetchone()
    return row[0] if row else SETTINGS[key].default


def set_value(world, key, value):
    descriptor=SETTINGS.get(key)
    if descriptor is None:
        raise ValueError('Unknown world setting. Use settings to list supported values.')
    if not descriptor.minimum<=value<=descriptor.maximum:
        raise ValueError(f'{key} accepts {descriptor.minimum} to {descriptor.maximum}.')
    with world.db:
        world.db.execute('BEGIN IMMEDIATE')
        previous=get(world.db,key)
        if previous==value:
            print(f'{key} is already {value}.')
            return
        year=world.year
        world.db.execute('''INSERT INTO world_settings VALUES(?,?,?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value,changed=excluded.changed''',(key,value,year))
        world.db.execute('''INSERT INTO setting_changes(key,year,before_value,after_value)
            VALUES(?,?,?,?)''',(key,year,previous,value))
        print(f'{key} changed from {previous} to {value}. Effective next annual step.')


def inspect(db, key=None):
    if key is not None and key not in SETTINGS:
        raise ValueError('Unknown world setting.')
    for name,rule in SETTINGS.items():
        if key is None or key==name:
            print(f'{name}: {get(db,name)} ({rule.minimum}–{rule.maximum}) | {rule.description}')
    if key is not None:
        for year,before,after in db.execute('''SELECT year,before_value,after_value FROM setting_changes
            WHERE key=? ORDER BY id DESC LIMIT 15''',(key,)):
            print(f'  Year {year} | {before} -> {after}')
