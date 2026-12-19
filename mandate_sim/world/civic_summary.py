"""Read-only civic infrastructure summary across incremental settlement modules.

Implements Section 109 of the Mandate of Eternity specification:
- Aggregates active facilities, workshops, institutions, cultural circles,
  and hazard logs for a single settlement or globally without requiring
  every optional table to exist on legacy saves.
"""


CHECKS = (
    ('meditation halls', 'meditation_halls', "status='open'"),
    ('sect infirmaries', 'sect_infirmaries', "status='active'"),
    ('dao pavilions', 'dao_pavilions', "status='open'"),
    ('pill furnaces', 'pill_furnaces', "status='ready'"),
    ('sword graves', 'sword_graves', "status='resonant'"),
    ('beast pens', 'beast_pens', "status<>'empty'"),
    ('incense shrines', 'incense_shrines', "status='tended'"),
    ('paper mills', 'paper_mills', "status='active'"),
    ('herb gardens', 'herb_gardens', "status IN ('thriving','active')"),
    ('timber yards', 'timber_yards', "status='active'"),
    ('kiln works', 'kiln_works', "status='firing'"),
    ('granaries', 'granary_ledgers', "status='stocked'"),
    ('dye works', 'dye_works', "status='active'"),
    ('silk looms', 'silk_looms', "status='active'"),
    ('quarry sites', 'quarry_sites', "status='active'"),
    ('fish ponds', 'fish_ponds', "status IN ('abundant','steady')"),
    ('ice houses', 'ice_houses', "status='full'"),
    ('watch garrisons', 'watch_garrisons', "status<>'disbanded'"),
    ('tribunals', 'tribunal_benches', "status='active'"),
    ('archive catalogs', 'archive_catalogs', "status='curated'"),
    ('signal beacons', 'signal_beacons', "status='ready'"),
    ('post houses', 'post_houses', "status='active'"),
    ('night watches', 'night_watches', "status='alert'"),
    ('water courts', 'water_courts', "status='active'"),
    ('midwife posts', 'midwife_posts', "status='active'"),
    ('elder councils', 'elder_councils', "status='respected'"),
    ('orphan wards', 'orphan_wards', "status IN ('open','crowded')"),
    ('graveyards', 'graveyard_registers', "status='tended'"),
    ('chess circles', 'chess_circles', "status='lively'"),
    ('lantern guilds', 'lantern_guilds', "status<>'dormant'"),
    ('reading circles', 'reading_circles', "status='active'"),
    ('spirit springs', 'spirit_springs', "status='flowing'"),
)


def _has_table(db, name):
    """
     * Has table.
     *
     * Parameters: db, name.
    """
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def summarize(db, settlement=None):
    """Return list of (label, count) for all installed civic tables."""
    results = []
    for label, table, where in CHECKS:
        if not _has_table(db, table):
            continue
        if settlement is not None:
            val = db.execute(
                f'SELECT count(*) FROM {table} WHERE settlement=? AND {where}',
                (settlement,),
            ).fetchone()[0]
        else:
            val = db.execute(f'SELECT count(*) FROM {table} WHERE {where}').fetchone()[0]
        results.append((label, val))
    return results


def inspect(db, settlement=None):
    """
     * Inspect.
     *
     * Parameters: db, settlement.
    """
    scope = f'settlement #{settlement}' if settlement is not None else 'worldwide'
    rows = summarize(db, settlement)
    total = sum(v for _, v in rows)
    print(f'Civic summary ({scope}) | {total} active installations across {len(rows)} registries')
    for label, val in rows:
        if val:
            print(f'  {label}: {val}')
