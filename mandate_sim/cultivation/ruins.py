"""Persistent ruin clues and recovery of historically lost implements."""

from mandate_sim.world.civilization import record
from mandate_sim.society.society import rng_for
from mandate_sim.economy.workshops import adjust
from mandate_sim.world import geomancy
from mandate_sim.society import news
from mandate_sim.cultivation import stratigraphy
from mandate_sim.cultivation import archaeology


SCHEMA = """
CREATE TABLE ruins(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id),
    site INTEGER NOT NULL UNIQUE REFERENCES spirit_sites(id), name TEXT NOT NULL, discovered INTEGER NOT NULL,
    integrity INTEGER NOT NULL CHECK(integrity BETWEEN 0 AND 100), surveyed INTEGER,
    opened INTEGER, exhausted INTEGER
);
CREATE TABLE ruin_clues(
    ruin INTEGER NOT NULL REFERENCES ruins(id), kind TEXT NOT NULL, discovered INTEGER NOT NULL,
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100), narrative TEXT NOT NULL,
    PRIMARY KEY(ruin,kind)
);
CREATE TABLE ruin_findings(
    id INTEGER PRIMARY KEY, ruin INTEGER NOT NULL REFERENCES ruins(id),
    expedition INTEGER NOT NULL UNIQUE REFERENCES expeditions(id), found INTEGER NOT NULL,
    kind TEXT NOT NULL, artifact INTEGER REFERENCES artifacts(id), quantity INTEGER NOT NULL DEFAULT 0,
    recovered INTEGER, person INTEGER REFERENCES people(id)
);
CREATE UNIQUE INDEX reserved_ruin_artifact ON ruin_findings(artifact) WHERE artifact IS NOT NULL;
"""

DISCOVERY_EVIDENCE_SCHEMA = """
CREATE TABLE ruin_discovery_evidence(
    ruin INTEGER NOT NULL REFERENCES ruins(id),
    source_type TEXT NOT NULL CHECK(source_type IN ('spirit site','settlement qi','geomantic survey',
        'terrain imprint','celestial observation','delivered news lead','legacy unknown')),
    source_id INTEGER NOT NULL,
    site INTEGER NOT NULL REFERENCES settlements(id),
    year INTEGER NOT NULL,
    strength INTEGER NOT NULL CHECK(strength BETWEEN 0 AND 100),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    chance INTEGER NOT NULL CHECK(chance BETWEEN 0 AND 100),
    roll INTEGER NOT NULL CHECK(roll BETWEEN 0 AND 99),
    certainty TEXT NOT NULL CHECK(certainty IN ('recorded','reconstructed','unknown')),
    detail TEXT NOT NULL,
    PRIMARY KEY(ruin,source_type,source_id)
);
CREATE INDEX ruin_basis_by_site ON ruin_discovery_evidence(site,year DESC,ruin);
"""


def upgrade_evidence_types(db):
    """Upgrade evidence types.

    Parameters: db.
    """
    row = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='ruin_discovery_evidence'"
    ).fetchone()
    if not row or "'delivered news lead'" in (row[0] or ''):
        return
    db.execute('PRAGMA legacy_alter_table=ON')
    db.execute('PRAGMA foreign_keys=OFF')
    try:
        db.execute("""CREATE TABLE ruin_discovery_evidence_new(
            ruin INTEGER NOT NULL REFERENCES ruins(id),
            source_type TEXT NOT NULL CHECK(source_type IN ('spirit site','settlement qi','geomantic survey',
                'terrain imprint','celestial observation','delivered news lead','legacy unknown')),
            source_id INTEGER NOT NULL,
            site INTEGER NOT NULL REFERENCES settlements(id),
            year INTEGER NOT NULL,
            strength INTEGER NOT NULL CHECK(strength BETWEEN 0 AND 100),
            confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
            chance INTEGER NOT NULL CHECK(chance BETWEEN 0 AND 100),
            roll INTEGER NOT NULL CHECK(roll BETWEEN 0 AND 99),
            certainty TEXT NOT NULL CHECK(certainty IN ('recorded','reconstructed','unknown')),
            detail TEXT NOT NULL,
            PRIMARY KEY(ruin,source_type,source_id)
        )""")
        db.execute('INSERT INTO ruin_discovery_evidence_new SELECT * FROM ruin_discovery_evidence')
        db.execute('DROP TABLE ruin_discovery_evidence')
        db.execute('ALTER TABLE ruin_discovery_evidence_new RENAME TO ruin_discovery_evidence')
        db.execute('CREATE INDEX ruin_basis_by_site ON ruin_discovery_evidence(site,year DESC,ruin)')
    finally:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA legacy_alter_table=OFF')


def install_discovery_evidence(db):
    """Install discovery evidence.

    Parameters: db.
    """
    db.execute('''INSERT OR IGNORE INTO ruin_discovery_evidence
        (ruin,source_type,source_id,site,year,strength,confidence,chance,roll,certainty,detail)
        SELECT r.id,'legacy unknown',r.id,r.settlement,r.discovered,0,0,0,0,'unknown',
            'No discovery-basis evidence was retained by this save version'
        FROM ruins r WHERE NOT EXISTS(
            SELECT 1 FROM ruin_discovery_evidence e WHERE e.ruin=r.id)''')


def locate(world, year):
    """Locate.

    Parameters: world, year.
    """
    if year < 12:
        return
    db = world.db
    seed = int(world.meta('seed'))
    candidates = db.execute('''SELECT
        s.id,
        s.home,
        s.name,
        s.richness,
        t.qi
    FROM spirit_sites s
        JOIN settlements t ON t.id=s.home
        WHERE s.discovered<? AND s.richness>=30
          AND NOT EXISTS (SELECT 1 FROM ruins r WHERE r.site=s.id)
          AND (s.id+?)%5=0 ORDER BY s.id''', (year, year)).fetchall()
    for sid, home, title, site_richness, qi in candidates:
        survey = geomancy.current(db, home, year, 5)
        traces = db.execute('''SELECT
            attempt,
            intensity,
            principle
        FROM terrain_imprints
            WHERE site=? AND faded IS NULL AND intensity>=4
            ORDER BY intensity DESC,attempt LIMIT 3''', (home,)).fetchall()
        sky = db.execute('''SELECT
            year,
            clarity,
            conjunction
        FROM sky_observations
            WHERE settlement=? AND year BETWEEN ? AND ? ORDER BY year DESC LIMIT 1''',
                         (home, year - 3, year)).fetchone()
        signals = []
        chance = 25
        if survey and survey[4] >= 55 and survey[2] >= 55:
            signals.append(('geomantic survey', survey[0], survey[2], survey[4],
                            f'Focus fit {survey[2]}, confidence {survey[4]}'))
            chance += 2 + survey[2] // 30
        trace_strength = sum(intensity for _, intensity, _ in traces)
        if trace_strength:
            chance += min(8, trace_strength // 5)
            signals.extend(('terrain imprint', attempt, intensity, 100,
                            f'{principle} intensity {intensity}')
                           for attempt, intensity, principle in traces)
        if sky and sky[1] >= 55 and sky[2] >= 65:
            signals.append(('celestial observation', sky[0], sky[2], sky[1],
                            f'Conjunction {sky[2]}, clarity {sky[1]}'))
            chance += 4
        if qi >= 75:
            signals.append(('settlement qi', home, min(
                100, max(0, qi)), 100, f'Settlement qi {qi}'))
            chance += 2
        remote_leads = [lead for lead in news.opportunity_leads(db, home, year, min_confidence=50)
                        if lead[3] != home]
        if remote_leads:
            upgrade_evidence_types(db)
            lead_id, lead_subject, _, lead_origin, _, lead_conf, lead_hops = remote_leads[0]
            signals.append(('delivered news lead', lead_id, lead_conf, lead_conf,
                            f'{lead_subject} rumor from settlement #{lead_origin} ({lead_hops} hops)'))
            chance += 2
        chance = min(65, chance + 3 * max(0, len(signals) - 1))
        rng = rng_for(seed, 'ruin convergence', sid, year)
        roll = rng.randrange(100)
        if roll >= chance:
            continue
        state = min(97, max(18, site_richness + rng.randrange(-18, 16)))
        name = 'Remains beneath ' + title
        identity = db.execute('INSERT INTO ruins(settlement,site,name,discovered,integrity) VALUES(?,?,?,?,?)',
                              (home, sid, name, year, state)).lastrowid
        basis = [('spirit site', sid, min(100, max(0, site_richness)), 100,
                  f'Site richness {site_richness}')]
        basis.extend(signals)
        db.execute('INSERT INTO ruin_clues VALUES(?,?,?,?,?)',
                   (identity, 'location', year, min(100, 55 + state // 3),
                    f'A chamber was charted after {len(signals)} local signals converged '
                    f'(chance {chance}% in an eligible year, roll {roll}).'))
        db.executemany('''INSERT INTO ruin_discovery_evidence
            (ruin,source_type,source_id,site,year,strength,confidence,chance,roll,certainty,detail)
            VALUES(?,?,?,?,?,?,?,?,?,'recorded',?)''',
                       ((identity, kind, source_id, home, year, strength, confidence, chance, roll, detail)
                        for kind, source_id, strength, confidence, detail in basis))
        detail = (f'Ruin #{identity} recorded near settlement #{home}; {len(signals)} local signals converged '
                  f'(chance {chance}% in an eligible year, roll {roll})')
        event = record(db, year, 'ruin_discovered', None, detail)
        news.add_notice(db, year, home, 'discovery', detail, event=event, lifetime=9)


def survey(db, year, expedition, team, result):
    """Survey.

    Parameters: db, year, expedition, team, result.
    """
    row = db.execute('''SELECT
        r.id,
        r.integrity,
        r.surveyed,
        r.exhausted
    FROM ruins r
        JOIN expeditions e ON e.site=r.site WHERE e.id=?''', (expedition,)).fetchone()
    if row is None or row[3] is not None or result < 19:
        return False
    identity, integrity, surveyed, _ = row
    if surveyed is None:
        db.execute('UPDATE ruins SET surveyed=? WHERE id=?', (year, identity))
        confidence = min(95, 40 + result // 2)
        db.execute('INSERT INTO ruin_clues VALUES(?,?,?,?,?)',
                   (identity, 'access', year, confidence, 'The party found a passage behind the outer chambers.'))
        record(db, year, 'ruin_surveyed', team[0][0],
               f'Expedition #{expedition} surveyed ruin #{identity}')
        return False
    result += archaeology.consult(db, year, expedition, identity, team)
    stratigraphy.prepare(db, identity, integrity)
    layer = stratigraphy.next_layer(db, identity)
    if not layer:
        return False
    depth, preservation = layer
    if result + preservation // 5 < 49 + depth * 2:
        db.execute('UPDATE ruins SET integrity=max(1,integrity-7) WHERE id=?', (identity,))
        return False
    found = choose_find(db, year, expedition, identity, preservation)
    if found:
        stratigraphy.claim(db, identity, depth, expedition, year)
    return found


def choose_find(db, year, expedition, identity, integrity):
    """Choose find.

    Parameters: db, year, expedition, identity, integrity.
    """
    candidate = db.execute('''SELECT a.id FROM artifacts a JOIN organizations o ON o.id=a.patron
        JOIN ruins r ON r.settlement=o.home WHERE r.id=? AND a.lost IS NOT NULL AND a.lost<?
          AND NOT EXISTS (SELECT 1 FROM ruin_findings f WHERE f.artifact=a.id)
        ORDER BY a.lost DESC,a.quality DESC,a.id LIMIT 1''', (identity, year)).fetchone()
    if candidate:
        db.execute('''INSERT INTO ruin_findings(ruin,expedition,found,kind,artifact) VALUES(?,?,?,'implement',?)''',
                   (identity, expedition, year, candidate[0]))
    else:
        quantity = max(2, integrity // 12)
        db.execute('''INSERT INTO ruin_findings(ruin,expedition,found,kind,quantity)
            VALUES(?,?,?,'fittings',?)''', (identity, expedition, year, quantity))
    db.execute('UPDATE ruins SET opened=coalesce(opened,?) WHERE id=?', (year, identity))
    return True


def deliver(db, year, eid, person, home):
    """Deliver.

    Parameters: db, year, eid, person, home.
    """
    finding = db.execute('''SELECT
        id,
        ruin,
        kind,
        artifact,
        quantity
    FROM ruin_findings
        WHERE expedition=? AND recovered IS NULL''', (eid,)).fetchone()
    if not finding:
        return
    identity, ruin, kind, artifact, quantity = finding
    if kind == 'implement':
        db.execute('UPDATE artifacts SET owner=?,lost=NULL,durability=max(durability,22) WHERE id=? AND lost IS NOT NULL',
                   (person, artifact))
        db.execute('''INSERT INTO artifact_provenance(artifact,year,action,person,settlement)
            VALUES(?,?,\'recovered\',?,?)''', (artifact, year, person, home))
        record(db, year, 'artifact_recovered', person,
               f'Recovered artifact #{artifact} from ruin #{ruin}')
    elif adjust(db, home, 'fittings', quantity):
        record(db, year, 'ruin_materials_recovered', person,
               f'Recovered {quantity} fittings from ruin #{ruin}')
    else:
        return
    db.execute('UPDATE ruin_findings SET recovered=?,person=? WHERE id=?', (year, person, identity))


def inspect(db, requested=None):
    """Inspect.

    Parameters: db, requested.
    """
    for rid, home, site, name, discovered, integrity, viewed, opened in db.execute('''SELECT
        id,
        settlement,
        site,
        name,
        discovered,
        integrity,
        surveyed,
        opened
    FROM ruins WHERE (? IS NULL OR id=?)
        ORDER BY discovered DESC,id DESC LIMIT 30''', (requested, requested)):
        print(f'Ruin #{rid} {name} | near #{home} at spirit site #{site} | discovered {discovered} '
              f'| integrity {integrity}' + (f' | surveyed {viewed}' if viewed is not None else '') +
              (f' | opened {opened}' if opened is not None else ''))
        if requested is not None:
            notice = db.execute('''SELECT
                id,
                expires
            FROM news_notices
                WHERE origin=? AND subject='discovery' AND published=? AND headline LIKE ?
                ORDER BY id DESC LIMIT 1''', (home, discovered, f'%Ruin #{rid} recorded%')).fetchone()
            if notice:
                print(f'  Local notice #{notice[0]} | courier circulation through {notice[1]}')
            for source_type, source_id, source_year, strength, confidence, chance, roll, certainty, detail in db.execute('''SELECT
                source_type,
                source_id,
                year,
                strength,
                confidence,
                chance,
                roll,
                certainty,
                detail
            FROM ruin_discovery_evidence WHERE ruin=? ORDER BY source_type,source_id''', (rid,)):
                roll_text = (f'roll {roll}, threshold {chance}%' if certainty != 'unknown'
                             else 'roll not retained')
                print(f'  Discovery basis: {source_type} #{source_id} | year {source_year} | '
                      f'strength {strength}, confidence {confidence}% | {roll_text} '
                      f'({certainty}) | {detail}')
            for kind, year, confidence, description in db.execute('''SELECT
                kind,
                discovered,
                confidence,
                narrative
            FROM ruin_clues WHERE ruin=? ORDER BY discovered,kind''', (rid,)):
                print(f'  {kind} | year {year} | confidence {confidence} | {description}')
            for eid, kind, artifact, quantity, year in db.execute('''SELECT
                expedition,
                kind,
                artifact,
                quantity,
                recovered
            FROM ruin_findings WHERE ruin=? ORDER BY found,id''', (rid,)):
                print(f'  Expedition #{eid} found {kind}' +
                      (f' #{artifact}' if artifact is not None else f' x{quantity}') +
                      (f' | recovered {year}' if year is not None else ' | unrecovered'))
