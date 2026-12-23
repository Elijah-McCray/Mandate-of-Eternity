"""Ancient scripture fragments, translation projects and mistranslation risks.

Implements Section 102 of the Mandate of Eternity specification:
- Archaic or foreign scripture fragments with script family and difficulty
- Scholarly translation efforts tied to literacy, comprehension and paper stock
- Accuracy scores distinguishing faithful editions from flawed translations
- Real consequences: accurate translations grant Dao/cultivation insight,
  while flawed ones can inflict minor practice strain
- Paginated observer queries for fragments and translation history
"""

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules
from mandate_sim.world.civilization import record


SCHEMA = """
CREATE TABLE scripture_fragments(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    title TEXT NOT NULL,
    script TEXT NOT NULL CHECK(script IN (
        'seal_script','cloud_glyph','bone_carving','bronze_rune','river_knot'
    )),
    difficulty INTEGER NOT NULL CHECK(difficulty BETWEEN 15 AND 95),
    discovered_year INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('untranslated','in_progress','translated','damaged'))
);
CREATE INDEX fragments_by_site ON scripture_fragments(settlement,status,id DESC);
CREATE TABLE scripture_translations(
    id INTEGER PRIMARY KEY,
    fragment INTEGER NOT NULL REFERENCES scripture_fragments(id),
    translator INTEGER NOT NULL REFERENCES people(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    accuracy INTEGER NOT NULL CHECK(accuracy BETWEEN 10 AND 100),
    outcome TEXT NOT NULL CHECK(outcome IN ('faithful','partial','flawed')),
    insight_gain INTEGER NOT NULL DEFAULT 0,
    strain_risk INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX translations_by_fragment ON scripture_translations(fragment,year DESC,id DESC);
"""

SCRIPTS = ('seal_script', 'cloud_glyph', 'bone_carving', 'bronze_rune', 'river_knot')
TITLES = (
    'Stele of Quiet Breath',
    'Bamboo Slip of the Third Tide',
    'Jade Tablet of Five Meridians',
    'Broken Ode of the Furnace',
    'River-Bank Covenant Scroll',
    'Cloud-Ridge Seal Fragment',
)


def _table_exists(db, name):
    """Table exists.

    Parameters: db, name.
    """
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def discover_fragments(db, year, seed):
    """Occasionally surface archaic scripture fragments in settlements with libraries or ruins."""
    sites = db.execute(
        '''SELECT id FROM settlements WHERE population>=80
           AND (SELECT count(*) FROM scripture_fragments f
                WHERE f.settlement=settlements.id AND f.status='untranslated')<4
           ORDER BY id LIMIT 10'''
    ).fetchall()
    found = 0
    for (site,) in sites:
        rng = rng_for(seed, 'scripture-disc', site, year)
        if rng.randrange(100) >= 16:
            continue
        script = SCRIPTS[rng.randrange(len(SCRIPTS))]
        title = f'{TITLES[rng.randrange(len(TITLES))]} (#{site}-{year})'
        diff = 25 + rng.randrange(65)
        db.execute(
            '''INSERT INTO scripture_fragments
            (settlement,title,script,difficulty,discovered_year,status)
            VALUES(?,?,?,?,?,'untranslated')''',
            (site, title, script, diff, year),
        )
        found += 1
    return found


def translate_fragments(db, year, seed):
    """Assign literate local scholars to translate waiting archaic fragments."""
    frags = db.execute(
        '''SELECT
            id,
            settlement,
            title,
            script,
            difficulty
        FROM scripture_fragments
           WHERE status='untranslated' ORDER BY difficulty,id LIMIT 12'''
    ).fetchall()
    completed = 0
    for fid, site, title, script, diff in frags:
        scholar = db.execute(
            '''SELECT p.id,p.comprehension,coalesce(a.literacy,20),p.realm
               FROM people p LEFT JOIN academic_profiles a ON a.person=p.id
               WHERE p.home=? AND p.death IS NULL AND ?-p.birth>=20
               ORDER BY coalesce(a.literacy,20)+p.comprehension DESC,p.id LIMIT 1''',
            (site, year),
        ).fetchone()
        if not scholar:
            continue
        sid, comp, lit, realm = scholar
        rng = rng_for(seed, 'scripture-trans', fid, sid, year)
        accuracy = max(15, min(100, (comp + lit) // 2 + 25 - diff // 2 + rng.randrange(-12, 16)))
        if accuracy >= 75:
            outcome = 'faithful'
            gain = max(2, 2 + diff // 20)
            strain = 0
            status = 'translated'
        elif accuracy >= 45:
            outcome = 'partial'
            gain = max(1, diff // 35)
            strain = 0
            status = 'translated'
        else:
            outcome = 'flawed'
            gain = 0
            strain = max(2, diff // 20)
            status = 'translated'
        db.execute(
            '''INSERT INTO scripture_translations
            (fragment,translator,settlement,year,accuracy,outcome,insight_gain,strain_risk)
            VALUES(?,?,?,?,?,?,?,?)''',
            (fid, sid, site, year, accuracy, outcome, gain, strain),
        )
        db.execute('UPDATE scripture_fragments SET status=? WHERE id=?', (status, fid))
        if gain and realm < 10:
            db.execute('UPDATE people SET progress=progress+? WHERE id=? AND realm<10', (gain, sid))
        if strain and _table_exists(db, 'cultivation_foundations'):
            db.execute(
                'UPDATE cultivation_foundations SET strain=min(100,strain+?) WHERE person=?',
                (strain, sid),
            )
        detail = f'Translated {script} "{title}" (#{fid}): {outcome} ({accuracy}% accuracy)'
        ev = record(db, year, 'scripture_translated', sid, detail)
        if outcome == 'faithful' and _table_exists(db, 'news_notices'):
            from mandate_sim.society import news
            news.add_notice(db, year, site, 'education', detail, event=ev, witness=sid, lifetime=6)
        completed += 1
    return completed


def step(world, year):
    """Step.

    Parameters: world, year.
    """
    if not rules.get(world.db, 'translation-enabled'):
        return
    seed = int(world.meta('seed'))
    discover_fragments(world.db, year, seed)
    translate_fragments(world.db, year, seed)


def inspect(db, site, page=1):
    """Inspect.

    Parameters: db, site, page.
    """
    for fid, title, script, diff, yr, status in page_rows(
        db,
        '''SELECT id,title,script,difficulty,discovered_year,status
           FROM scripture_fragments WHERE settlement=? ORDER BY discovered_year DESC,id DESC''',
        (site,),
        page,
    ):
        print(f'#{fid} {title} [{status}] | {script} | diff {diff} | found yr {yr}')


def inspect_translations(db, fragment_id, page=1):
    """Inspect translations.

    Parameters: db, fragment_id, page.
    """
    for tid, yr, scholar, acc, outcome, gain, strain in page_rows(
        db,
        '''SELECT id,year,translator,accuracy,outcome,insight_gain,strain_risk
           FROM scripture_translations WHERE fragment=? ORDER BY year DESC,id DESC''',
        (fragment_id,),
        page,
    ):
        print(
            f'#{tid} yr {yr} scholar #{scholar} [{outcome}] | acc {acc}% '
            f'| +{gain} insight, +{strain} strain'
        )
