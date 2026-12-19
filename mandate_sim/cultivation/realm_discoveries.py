"""Discovered alternative cultivation realms and validated path-graph registry.

Implements Sections 44 and 66 of the Mandate of Eternity specification:
- Records newly discovered alternate/hybrid cultivation paths anchored to a
  discoverer, settlement, and supporting compiled `technique_manifests`.
- Validates that each discovered path has a non-empty structural basis and
  distinct SHA-256 fingerprint before advancing from hypothesis to verified.
"""

import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE discovered_realm_paths(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    discoverer INTEGER REFERENCES people(id),
    discovered_year INTEGER NOT NULL,
    path_family TEXT NOT NULL CHECK(path_family IN ('body_resonance','spirit_vessel','sword_intent','beast_symbio','rootless_mind')),
    base_realm INTEGER NOT NULL CHECK(base_realm>=1),
    target_rank INTEGER NOT NULL CHECK(target_rank>base_realm),
    supporting_manifest INTEGER REFERENCES technique_manifests(id),
    stability_index INTEGER NOT NULL CHECK(stability_index BETWEEN 0 AND 100),
    path_digest TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK(status IN ('hypothesis','trialed','verified','abandoned'))
);
CREATE INDEX disc_realms_by_status ON discovered_realm_paths(status,discovered_year DESC,id DESC);
"""

FAMILIES = ('body_resonance', 'spirit_vessel', 'sword_intent', 'beast_symbio', 'rootless_mind')


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def step_discoveries(db, year, seed):
    """Propose alternate cultivation paths from high-realm scholars and verify trials."""
    scholars = db.execute(
        '''SELECT id,home,realm FROM people
           WHERE death IS NULL AND realm>=2 ORDER BY realm DESC,id LIMIT 8'''
    ).fetchall()
    for pid, site, realm in scholars:
        rng = rng_for(seed, 'realm-disc', pid, year)
        if rng.randrange(100) >= 12:
            continue
        fam = FAMILIES[rng.randrange(len(FAMILIES))]
        manifest_id = None
        stab = 44 + rng.randrange(30)
        if _has_table(db, 'technique_manifests'):
            mrow = db.execute(
                'SELECT id,stability_score FROM technique_manifests ORDER BY stability_score DESC,id DESC LIMIT 1'
            ).fetchone()
            if mrow:
                manifest_id = mrow[0]
                stab = max(stab, min(95, (stab + mrow[1]) // 2))
        digest = hashlib.sha256(
            json.dumps({'fam': fam, 'r': realm, 'site': site},
                       sort_keys=True, separators=(',', ':')).encode('utf-8')
        ).hexdigest()[:24]
        db.execute(
            '''INSERT OR IGNORE INTO discovered_realm_paths
               (settlement,discoverer,discovered_year,path_family,base_realm,
                target_rank,supporting_manifest,stability_index,path_digest,status)
               VALUES(?,?,?,?,?,?,?,?,?,'hypothesis')''',
            (site, pid, year, fam, realm, realm + 1, manifest_id, stab, digest),
        )

    pending = db.execute(
        '''SELECT id,stability_index,supporting_manifest,status
           FROM discovered_realm_paths WHERE status IN ('hypothesis','trialed') ORDER BY id LIMIT 16'''
    ).fetchall()
    for rid, stab, mid, status in pending:
        rng = rng_for(seed, 'realm-verify', rid, year)
        if rng.randrange(100) >= 32:
            continue
        if status == 'hypothesis':
            new_status = 'trialed' if (mid is not None or stab >= 50) else 'abandoned'
        else:
            new_status = 'verified' if stab >= 62 else 'abandoned'
        db.execute('UPDATE discovered_realm_paths SET status=? WHERE id=?', (new_status, rid))


def step(world, year):
    if not rules.get(world.db, 'realm-discoveries-enabled'):
        return
    step_discoveries(world.db, year, int(world.meta('seed')))


def inspect(db, page=1):
    for rid, site, disc, yr, fam, r0, r1, mid, stab, status in page_rows(
        db,
        '''SELECT id,settlement,discoverer,discovered_year,path_family,base_realm,
                  target_rank,supporting_manifest,stability_index,status
           FROM discovered_realm_paths ORDER BY discovered_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Path #{rid} {fam} R{r0}->R{r1} [{status}] site #{site} disc #{disc or "-"} '
            f'| man #{mid or "-"} | stab {stab}% | yr {yr}'
        )
