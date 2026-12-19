"""Executive world digest combining quality, tide, integrity, and civic health.

Implements Section 062 of the Mandate of Eternity specification:
- Single read-only observer overview pulling the latest readings from
  `quality_scorecards`, `spiritual_tide_cycles`, `schema_contract_receipts`,
  `annual_replay_digests`, `archive_bundle_manifests`, and `civic_summary`.
- Gracefully skips any table not yet installed on older save files.
"""

from mandate_sim.world import civic_summary


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def build_digest(db):
    """Collect a structured dict of top-level world diagnostics."""
    year_row = db.execute("SELECT value FROM meta WHERE key='year'").fetchone()
    year = int(year_row[0]) if year_row else 0
    living = db.execute('SELECT count(*) FROM people WHERE death IS NULL').fetchone()[0]
    sites = db.execute('SELECT count(*) FROM settlements').fetchone()[0]
    orgs = db.execute('SELECT count(*) FROM organizations WHERE dissolved IS NULL').fetchone()[0]
    data = {
        'year': year,
        'living': living,
        'sites': sites,
        'orgs': orgs,
    }
    if _has_table(db, 'quality_scorecards'):
        row = db.execute(
            '''SELECT composite_score,cultivation_score,civic_score,science_score,integrity_score
               FROM quality_scorecards ORDER BY year DESC LIMIT 1'''
        ).fetchone()
        if row:
            data['quality'] = row
    if _has_table(db, 'spiritual_tide_cycles'):
        row = db.execute(
            'SELECT phase,effective_tide FROM spiritual_tide_cycles ORDER BY year DESC LIMIT 1'
        ).fetchone()
        if row:
            data['tide'] = row
    if _has_table(db, 'schema_contract_receipts'):
        row = db.execute(
            'SELECT status,fk_violations,table_count FROM schema_contract_receipts ORDER BY year DESC LIMIT 1'
        ).fetchone()
        if row:
            data['contract'] = row
    if _has_table(db, 'annual_replay_digests'):
        row = db.execute(
            'SELECT state_digest,monotonic FROM annual_replay_digests ORDER BY year DESC LIMIT 1'
        ).fetchone()
        if row:
            data['replay'] = row
    if _has_table(db, 'archive_bundle_manifests'):
        data['bundles'] = db.execute('SELECT count(*) FROM archive_bundle_manifests').fetchone()[0]
    civic_rows = civic_summary.summarize(db)
    data['civic_active'] = sum(v for _, v in civic_rows)
    data['civic_registries'] = len(civic_rows)
    return data


def inspect(db, page=1):
    d = build_digest(db)
    print(
        f"World Digest — Year {d['year']:,} | living {d['living']:,} "
        f"| sites {d['sites']:,} | orgs {d['orgs']:,}"
    )
    print(
        f"  Civic installations: {d['civic_active']:,} active across {d['civic_registries']} registries"
    )
    if 'quality' in d:
        comp, cult, civ, sci, integ = d['quality']
        print(f'  Quality scorecard: composite {comp}% (cult {cult}% civic {civ}% sci {sci}% integ {integ}%)')
    if 'tide' in d:
        phase, eff = d['tide']
        print(f'  Spiritual tide: {phase} ({eff}%)')
    if 'contract' in d:
        status, fk_v, tbls = d['contract']
        print(f'  Schema contract: {status} ({tbls} tables, {fk_v} FK violations)')
    if 'replay' in d:
        digest, mono = d['replay']
        print(f"  Replay digest: {digest[:16]} ({'monotonic' if mono else 'NON-MONOTONIC'})")
    if 'bundles' in d:
        print(f"  Archive bundles sealed: {d['bundles']}")
