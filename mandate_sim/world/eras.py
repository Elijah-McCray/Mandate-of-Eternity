"""World eras inferred from sustained demographic and institutional changes."""

from dataclasses import dataclass

from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE world_eras(
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, pattern TEXT NOT NULL,
    began INTEGER NOT NULL UNIQUE, ended INTEGER, first_population INTEGER NOT NULL,
    final_population INTEGER, catalyst TEXT NOT NULL
);
CREATE UNIQUE INDEX one_current_era ON world_eras((1)) WHERE ended IS NULL;
CREATE TABLE era_indicators(
    year INTEGER PRIMARY KEY, population INTEGER NOT NULL, cultivators INTEGER NOT NULL,
    settlements INTEGER NOT NULL, active_leagues INTEGER NOT NULL, knowledge INTEGER NOT NULL,
    residents_under_shortage INTEGER NOT NULL, institutions INTEGER NOT NULL,
    suspected_pattern TEXT NOT NULL
);
CREATE TABLE era_milestones(
    era INTEGER NOT NULL REFERENCES world_eras(id), kind TEXT NOT NULL, year INTEGER NOT NULL,
    value INTEGER NOT NULL, PRIMARY KEY(era,kind)
);
"""


@dataclass(frozen=True)
class Season:
    """Season data and behavior."""
    title: str
    catalyst: str
    duration: int


SEASONS = {
    'founding': Season('Age of Foundations', 'The earliest recorded settlements and inhabitants', 5),
    'scarcity': Season('Years of Want', 'Persistent shortfalls across several settlements', 4),
    'expansion': Season('Age of Carpentered Roads', 'New settlements and regional institutions spread', 6),
    'cultivation': Season('Era of Brilliant Meridians', 'Cultivation and named techniques became common', 7),
    'exchange': Season('Age of Common Markets', 'Regional leagues and established workshops connected towns', 6),
    'renewal': Season('Era of Renewal', 'The world emerged from sustained scarcity', 5),
    'steady': Season('Years of the Hearth', 'Communities settled into a sustained pace of life', 8),
}


def baseline(db, year):
    """Baseline.

    Parameters: db, year.
    """
    population = db.execute('SELECT population FROM yearly WHERE year=?', (year,)).fetchone()[0]
    db.execute('''INSERT INTO world_eras(title,pattern,began,first_population,catalyst)
        VALUES(?,?,?,?,?)''', (SEASONS['founding'].title, 'founding', year, population, SEASONS['founding'].catalyst))


def signals(db, year):
    """Signals.

    Parameters: db, year.
    """
    population, cultivators = db.execute(
        'SELECT population,cultivators FROM yearly WHERE year=?', (year,)).fetchone()
    settlements, shortage = db.execute('''SELECT count(*),coalesce(sum(CASE WHEN shortage>0 THEN population ELSE 0 END),0)
        FROM settlements''').fetchone()
    leagues = db.execute('SELECT count(*) FROM federations WHERE dissolved IS NULL').fetchone()[0]
    knowledge = db.execute('SELECT count(*) FROM techniques WHERE lost_year IS NULL').fetchone()[0]
    institutions = db.execute(
        'SELECT count(*) FROM organizations WHERE dissolved IS NULL').fetchone()[0]
    return population, cultivators, settlements, leagues, knowledge, shortage, institutions


def pattern(db, year, current, current_counts):
    """Pattern.

    Parameters: db, year, current, current_counts.
    """
    population, cultivators, settlements, leagues, knowledge, shortage, institutions = current_counts
    old = db.execute('SELECT settlements FROM era_indicators WHERE year<=? ORDER BY year DESC LIMIT 1',
                     (year - 10,)).fetchone()
    if population and shortage * 100 >= population * 29:
        return 'scarcity'
    if current == 'scarcity':
        return 'renewal'
    if leagues and settlements >= 3:
        return 'exchange'
    if old and settlements >= old[0] + max(1, old[0] // 8) and institutions >= 2:
        return 'expansion'
    if population and cultivators * 100 >= population * 12 and knowledge >= 4:
        return 'cultivation'
    if year < 18:
        return 'founding'
    return 'steady'


def transition(db, year, era, old, candidate, population):
    """Transition.

    Parameters: db, year, era, old, candidate, population.
    """
    required = SEASONS[candidate].duration
    window = db.execute('''SELECT suspected_pattern FROM era_indicators WHERE year>=? AND year<=?
        ORDER BY year''', (year - required + 1, year)).fetchall()
    if len(window) != required or any(state != candidate for (state,) in window):
        return era
    event = SEASONS[candidate]
    db.execute('UPDATE world_eras SET ended=?,final_population=? WHERE id=?', (year, population, era))
    next_era = db.execute('''INSERT INTO world_eras(title,pattern,began,first_population,catalyst)
        VALUES(?,?,?,?,?)''', (event.title, candidate, year, population, event.catalyst)).lastrowid
    record(db, year, 'era_began', None,
           f'{event.title} began after {SEASONS[old].title}: {event.catalyst}')
    return next_era


def milestones(db, year, era, counts):
    """Milestones.

    Parameters: db, year, era, counts.
    """
    population, cultivators, towns, leagues, knowledge, _, institutions = counts
    thresholds = (
        ('hundred thousand living', population, 100000),
        ('million living', population, 1000000),
        ('ten settlements', towns, 10), ('one hundred settlements', towns, 100),
        ('first regional league', leagues, 1), ('thousand cultivators', cultivators, 1000),
        ('one dozen known methods', knowledge, 12), ('fifty active institutions', institutions, 50),
    )
    for kind, value, threshold in thresholds:
        if value >= threshold:
            db.execute('INSERT OR IGNORE INTO era_milestones VALUES(?,?,?,?)',
                       (era, kind, year, value))
    optional = (
        ('discovered_principles', 'first discovered principle',
         'SELECT count(*) FROM discovered_principles', 1),
        ('discovered_principles', 'ten discovered principles',
         'SELECT count(*) FROM discovered_principles', 10),
        ('personal_styles', 'first personal style', 'SELECT count(*) FROM personal_styles', 1),
        ('ascension_departures', 'first ascension departure',
         'SELECT count(*) FROM ascension_departures', 1),
        ('auctions', 'first settled auction', "SELECT count(*) FROM auctions WHERE status='settled'", 1),
        ('restoration_projects', 'first habitat restoration',
         'SELECT count(*) FROM restoration_projects', 1),
        ('inner_worlds', 'first inner world', 'SELECT count(*) FROM inner_worlds', 1),
        ('spiritual_puppets', 'first spiritual puppet', 'SELECT count(*) FROM spiritual_puppets', 1),
        ('spiritual_art_works', 'first spiritual art work',
         'SELECT count(*) FROM spiritual_art_works', 1),
        ('beast_bonds', 'first spirit-beast bond', 'SELECT count(*) FROM beast_bonds', 1),
        ('technical_standards', 'first technical standard',
         'SELECT count(*) FROM technical_standards', 1),
        ('secret_domains', 'first secret domain opened', 'SELECT count(*) FROM secret_domains', 1),
        ('oral_traditions', 'first preserved oral history',
         "SELECT count(*) FROM oral_traditions WHERE status='preserved'", 1),
        ('spatial_nodes', 'first spatial relay node', 'SELECT count(*) FROM spatial_nodes', 1),
        ('scripture_translations', 'first faithful translation',
         "SELECT count(*) FROM scripture_translations WHERE outcome='faithful'", 1),
        ('deep_seclusions', 'first deep seclusion completed',
         "SELECT count(*) FROM deep_seclusions WHERE outcome='completed'", 1),
        ('spirit_terraces', 'first spirit terrace opened', 'SELECT count(*) FROM spirit_terraces', 1),
        ('sect_alliances', 'first sect alliance signed', 'SELECT count(*) FROM sect_alliances', 1),
        ('guild_charters', 'first guild quality charter', 'SELECT count(*) FROM guild_charters', 1),
        ('alchemy_lineages', 'first alchemy lineage refined',
         'SELECT count(*) FROM alchemy_lineages WHERE revision>1', 1),
        ('talisman_schools', 'first talisman school founded', 'SELECT count(*) FROM talisman_schools', 1),
        ('meditation_halls', 'first shared meditation hall opened',
         "SELECT count(*) FROM meditation_halls WHERE status='open'", 1),
        ('sect_infirmaries', 'first sect infirmary founded', 'SELECT count(*) FROM sect_infirmaries', 1),
        ('dao_pavilions', 'first Dao pavilion erected', 'SELECT count(*) FROM dao_pavilions', 1),
        ('pill_furnaces', 'first alchemy pill furnace cast', 'SELECT count(*) FROM pill_furnaces', 1),
        ('sword_graves', 'first memorial sword grave consecrated', 'SELECT count(*) FROM sword_graves', 1),
        ('granary_ledgers', 'first public granary stocked',
         "SELECT count(*) FROM granary_ledgers WHERE status='stocked'", 1),
        ('watch_garrisons', 'first local watch garrison raised',
         'SELECT count(*) FROM watch_garrisons', 1),
        ('tribunal_benches', 'first local tribunal bench opened',
         'SELECT count(*) FROM tribunal_benches', 1),
        ('archive_catalogs', 'first indexed archive catalog opened',
         'SELECT count(*) FROM archive_catalogs', 1),
        ('land_surveys', 'first cadastral land survey completed', 'SELECT count(*) FROM land_surveys', 1),
        ('spirit_springs', 'first spirit spring discovered', 'SELECT count(*) FROM spirit_springs', 1),
        ('star_shower_records', 'first auspicious star shower observed',
         "SELECT count(*) FROM star_shower_records WHERE interpreted_as='auspicious'", 1),
        ('local_legends', 'first mythic local legend emerged',
         "SELECT count(*) FROM local_legends WHERE status='mythic'", 1),
    )
    for table, kind, sql, threshold in optional:
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            value = db.execute(sql).fetchone()[0]
            if value >= threshold:
                db.execute('INSERT OR IGNORE INTO era_milestones VALUES(?,?,?,?)',
                           (era, kind, year, value))


def step(db, year):
    """Step.

    Parameters: db, year.
    """
    era, old = db.execute('SELECT id,pattern FROM world_eras WHERE ended IS NULL').fetchone()
    counts = signals(db, year)
    candidate = pattern(db, year, old, counts)
    db.execute('INSERT INTO era_indicators VALUES(?,?,?,?,?,?,?,?,?)', (year, *counts, candidate))
    if candidate != old:
        era = transition(db, year, era, old, candidate, counts[0])
    milestones(db, year, era, counts)


def inspect(db, identity=None):
    """Inspect.

    Parameters: db, identity.
    """
    for eid, title, began, ended, before, after, catalyst in db.execute('''SELECT
        id,
        title,
        began,
        ended,
        first_population,
        final_population,
        catalyst
    FROM world_eras WHERE (? IS NULL OR id=?)
        ORDER BY began DESC LIMIT 25''', (identity, identity)):
        print(f'Era #{eid} {title} | year {began}' +
              (f' to {ended}' if ended is not None else ' to present'))
        print(f'  {catalyst} | living at opening {before:,}' +
              (f' | at transition {after:,}' if after is not None else ''))
        for year, kind, value in db.execute('SELECT year,kind,value FROM era_milestones WHERE era=? ORDER BY year,kind', (eid,)):
            print(f'  Year {year} | {kind} | observed {value:,}')
