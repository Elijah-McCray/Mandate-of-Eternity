"""Institutional charters, monotonic versioned amendments, and branch schism records.

Implements Sections 025 and 075 of the Mandate of Eternity specification:
- Records authoritative founding charters per active organization with explicit
  dues rate, access policy, and doctrine tag.
- Tracks charter amendments as append-only versioned entries without erasing
  prior governance terms.
- Logs branch schisms with explicit member/asset split ratios when institutional
  treasury stress or doctrine drift fractures an organization.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE institution_charters(
    id INTEGER PRIMARY KEY,
    organization INTEGER NOT NULL UNIQUE REFERENCES organizations(id),
    version INTEGER NOT NULL DEFAULT 1 CHECK(version>=1),
    doctrine_code TEXT NOT NULL CHECK(doctrine_code IN ('orthodoxy','open_study','ascetic','mercantile','martial')),
    dues_rate_pct INTEGER NOT NULL CHECK(dues_rate_pct BETWEEN 0 AND 40),
    access_policy TEXT NOT NULL CHECK(access_policy IN ('open','sponsored','closed')),
    charter_digest TEXT NOT NULL,
    ratified_year INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('active','contested','dissolved'))
);
CREATE TABLE charter_amendments(
    id INTEGER PRIMARY KEY,
    charter INTEGER NOT NULL REFERENCES institution_charters(id),
    version_after INTEGER NOT NULL CHECK(version_after>=2),
    year INTEGER NOT NULL,
    field_changed TEXT NOT NULL CHECK(field_changed IN ('doctrine_code','dues_rate_pct','access_policy')),
    old_value TEXT NOT NULL,
    new_value TEXT NOT NULL,
    reason TEXT NOT NULL
);
CREATE TABLE branch_schisms(
    id INTEGER PRIMARY KEY,
    parent_org INTEGER NOT NULL REFERENCES organizations(id),
    year INTEGER NOT NULL,
    faction_label TEXT NOT NULL,
    member_share_pct INTEGER NOT NULL CHECK(member_share_pct BETWEEN 5 AND 49),
    asset_share_pct INTEGER NOT NULL CHECK(asset_share_pct BETWEEN 0 AND 49),
    status TEXT NOT NULL CHECK(status IN ('open','reconciled','separated'))
);
CREATE INDEX ic_by_status ON institution_charters(status,organization);
CREATE INDEX ca_by_charter ON charter_amendments(charter,version_after DESC);
CREATE INDEX bs_by_org ON branch_schisms(parent_org,year DESC,id DESC);
"""

DOCTRINES = ('orthodoxy', 'open_study', 'ascetic', 'mercantile', 'martial')
POLICIES = ('open', 'sponsored', 'closed')
FACTION_LABELS = ('Outer Hall Reformers', 'Scripture Traditionalists', 'Frontier Stewards', 'Inner Sanctum Purists')


@dataclass(frozen=True)
class CharterScore:
    """Compact institutional stability adjustment from charters and schisms."""
    open_schisms: int
    contested: int


def _digest(org_id, version, doctrine, dues, policy):
    return hashlib.sha256(
        json.dumps(
            {'o': org_id, 'v': version, 'd': doctrine, 'r': dues, 'p': policy},
            sort_keys=True,
            separators=(',', ':'),
        ).encode('utf-8')
    ).hexdigest()[:24]


def _seed_charters(db, year, seed):
    orgs = db.execute(
        '''SELECT id FROM organizations WHERE dissolved IS NULL
             AND NOT EXISTS (SELECT 1 FROM institution_charters ic WHERE ic.organization=organizations.id)
           ORDER BY id LIMIT 24'''
    ).fetchall()
    for (org_id,) in orgs:
        rng = rng_for(seed, 'charter-seed', org_id, year)
        doctrine = DOCTRINES[rng.randrange(len(DOCTRINES))]
        dues = 4 + rng.randrange(13)
        policy = POLICIES[rng.randrange(len(POLICIES))]
        digest = _digest(org_id, 1, doctrine, dues, policy)
        db.execute(
            '''INSERT OR IGNORE INTO institution_charters
               (organization,version,doctrine_code,dues_rate_pct,access_policy,charter_digest,ratified_year,status)
               VALUES(?,1,?,?,?,?,?,'active')''',
            (org_id, doctrine, dues, policy, digest, year),
        )


def _amend_and_check_schisms(db, year, seed):
    rows = db.execute(
        '''SELECT ic.id,ic.organization,ic.version,ic.doctrine_code,ic.dues_rate_pct,
                  ic.access_policy,ic.status,o.home
           FROM institution_charters ic
           JOIN organizations o ON o.id=ic.organization
           WHERE o.dissolved IS NULL
           ORDER BY ic.id LIMIT 24'''
    ).fetchall()
    for cid, org_id, ver, doctrine, dues, policy, status, home in rows:
        rng = rng_for(seed, 'charter-step', org_id, year)
        roll = rng.randrange(100)
        if roll < 8:
            new_dues = max(0, min(40, dues + (2 if rng.randrange(2) else -2)))
            if new_dues != dues:
                new_ver = ver + 1
                digest = _digest(org_id, new_ver, doctrine, new_dues, policy)
                db.execute(
                    '''UPDATE institution_charters
                       SET version=?,dues_rate_pct=?,charter_digest=? WHERE id=?''',
                    (new_ver, new_dues, digest, cid),
                )
                db.execute(
                    '''INSERT INTO charter_amendments
                       (charter,version_after,year,field_changed,old_value,new_value,reason)
                       VALUES(?,?,?,'dues_rate_pct',?,?,?)''',
                    (cid, new_ver, year, str(dues), str(new_dues), 'Annual council dues adjustment.'),
                )
                ver = new_ver
        elif roll < 12:
            new_policy = POLICIES[rng.randrange(len(POLICIES))]
            if new_policy != policy:
                new_ver = ver + 1
                digest = _digest(org_id, new_ver, doctrine, dues, new_policy)
                db.execute(
                    '''UPDATE institution_charters
                       SET version=?,access_policy=?,charter_digest=? WHERE id=?''',
                    (new_ver, new_policy, digest, cid),
                )
                db.execute(
                    '''INSERT INTO charter_amendments
                       (charter,version_after,year,field_changed,old_value,new_value,reason)
                       VALUES(?,?,?,'access_policy',?,?,?)''',
                    (cid, new_ver, year, policy, new_policy, 'Charter access gate revision.'),
                )
        if roll == 97 and status == 'active':
            open_cnt = db.execute(
                "SELECT count(*) FROM branch_schisms WHERE parent_org=? AND status='open'",
                (org_id,),
            ).fetchone()[0]
            if open_cnt == 0:
                label = FACTION_LABELS[rng.randrange(len(FACTION_LABELS))]
                m_pct = 10 + rng.randrange(25)
                a_pct = max(0, m_pct - 5)
                db.execute(
                    '''INSERT INTO branch_schisms
                       (parent_org,year,faction_label,member_share_pct,asset_share_pct,status)
                       VALUES(?,?,?,?,?,'open')''',
                    (org_id, year, label, m_pct, a_pct),
                )
                db.execute(
                    "UPDATE institution_charters SET status='contested' WHERE id=?",
                    (cid,),
                )
        elif status == 'contested' and roll < 22:
            db.execute(
                "UPDATE branch_schisms SET status='reconciled' WHERE parent_org=? AND status='open'",
                (org_id,),
            )
            db.execute(
                "UPDATE institution_charters SET status='active' WHERE id=?",
                (cid,),
            )


def governance_snapshot(db, org_id):
    """Return charter contestation and open schism counts for downstream scoring."""
    open_s = db.execute(
        "SELECT count(*) FROM branch_schisms WHERE parent_org=? AND status='open'",
        (org_id,),
    ).fetchone()[0]
    contested = db.execute(
        "SELECT count(*) FROM institution_charters WHERE organization=? AND status='contested'",
        (org_id,),
    ).fetchone()[0]
    return CharterScore(open_schisms=open_s, contested=contested)


def step(world, year):
    if not rules.get(world.db, 'institution-charters-enabled'):
        return
    _seed_charters(world.db, year, world.seed)
    _amend_and_check_schisms(world.db, year, world.seed)


def inspect(db, page=1):
    """Display active institutional charters, versions, and open schisms."""
    for cid, org_id, ver, doctrine, dues, policy, status in page_rows(
        db,
        '''SELECT id,organization,version,doctrine_code,dues_rate_pct,access_policy,status
           FROM institution_charters ORDER BY status='contested' DESC,id DESC''',
        (),
        page,
    ):
        schisms = db.execute(
            "SELECT count(*) FROM branch_schisms WHERE parent_org=? AND status='open'",
            (org_id,),
        ).fetchone()[0]
        print(
            f'Charter #{cid} | org #{org_id} v{ver} | {doctrine} | dues {dues}% | '
            f'access {policy} | {status} | open schisms {schisms}'
        )
