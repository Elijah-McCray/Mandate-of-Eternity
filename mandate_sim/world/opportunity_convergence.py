"""Multi-signal opportunity convergence engine for hidden-site and relic leads.

Implements Sections 057, 079, and 089 of the Mandate of Eternity specification:
- Correlates independent environmental and cultural evidence across settlements:
  `star_shower_records`, `spirit_springs`, `earthquake_records`, `sword_graves`,
  and `local_legends`.
- Produces scored, time-bounded opportunity leads with explicit evidence rows
  and SHA-256 deduplication fingerprints rather than ungrounded random drops.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE convergence_leads(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    discovered_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    lead_kind TEXT NOT NULL CHECK(lead_kind IN ('ruin_opening','spirit_vein','ancient_cache','omen_site')),
    signal_count INTEGER NOT NULL CHECK(signal_count>=1),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    evidence_digest TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('open','investigated','expired')),
    UNIQUE(settlement,evidence_digest)
);
CREATE TABLE convergence_evidence_items(
    id INTEGER PRIMARY KEY,
    lead INTEGER NOT NULL REFERENCES convergence_leads(id),
    source_table TEXT NOT NULL,
    weight INTEGER NOT NULL CHECK(weight>0),
    summary TEXT NOT NULL
);
CREATE INDEX conv_leads_by_site ON convergence_leads(settlement,status,discovered_year DESC);
CREATE INDEX conv_ev_by_lead ON convergence_evidence_items(lead,source_table);
"""


@dataclass(frozen=True)
class EvidenceSignal:
    source_table: str
    weight: int
    summary: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def gather_signals(db, settlement, year, lookback=8):
    """Collect recent independent environmental and cultural signals for a settlement."""
    since = year - lookback
    signals = []
    if _has_table(db, 'star_shower_records'):
        row = db.execute(
            '''SELECT max(brilliance),coalesce(sum(fragments_found),0)
               FROM star_shower_records WHERE settlement=? AND year>=?''',
            (settlement, since),
        ).fetchone()
        if row and row[0] is not None:
            weight = 18 + row[0] * 4 + min(12, row[1] * 6)
            signals.append(EvidenceSignal('star_shower_records', weight,
                                          f'Recent star shower brilliance {row[0]}/5 ({row[1]} frags).'))
    if _has_table(db, 'spirit_springs'):
        row = db.execute(
            '''SELECT max(purity) FROM spirit_springs
               WHERE settlement=? AND status='flowing' ''',
            (settlement,),
        ).fetchone()
        if row and row[0] is not None and row[0] >= 55:
            signals.append(EvidenceSignal('spirit_springs', 16 + row[0] // 8,
                                          f'Active spirit spring at purity {row[0]}%.'))
    if _has_table(db, 'earthquake_records'):
        row = db.execute(
            '''SELECT max(magnitude) FROM earthquake_records
               WHERE settlement=? AND year>=?''',
            (settlement, since),
        ).fetchone()
        if row and row[0] is not None and row[0] >= 2:
            signals.append(EvidenceSignal('earthquake_records', 14 + row[0] * 4,
                                          f'Recent tremor (mag {row[0]}/5) may expose sealed strata.'))
    if _has_table(db, 'sword_graves'):
        row = db.execute(
            '''SELECT max(resonance) FROM sword_graves
               WHERE settlement=? AND status='resonant' ''',
            (settlement,),
        ).fetchone()
        if row and row[0] is not None:
            signals.append(EvidenceSignal('sword_graves', 15 + row[0] // 10,
                                          f'Resonant sword grave ({row[0]}%).'))
    if _has_table(db, 'local_legends'):
        row = db.execute(
            '''SELECT max(renown) FROM local_legends
               WHERE settlement=? AND status IN ('living','mythic')''',
            (settlement,),
        ).fetchone()
        if row and row[0] is not None and row[0] >= 45:
            signals.append(EvidenceSignal('local_legends', 12 + row[0] // 12,
                                          f'Active folklore trail (renown {row[0]}%).'))
    return signals


def _classify_lead(signals):
    sources = {s.source_table for s in signals}
    if 'earthquake_records' in sources and 'local_legends' in sources:
        return 'ruin_opening'
    if 'spirit_springs' in sources and 'earthquake_records' in sources:
        return 'spirit_vein'
    if 'sword_graves' in sources:
        return 'ancient_cache'
    return 'omen_site'


def step_convergence(db, year):
    """Expire stale leads and synthesize new multi-signal convergence leads."""
    db.execute(
        "UPDATE convergence_leads SET status='expired' WHERE status='open' AND expires_year<?",
        (year,),
    )
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 20').fetchall()
    for (site,) in sites:
        signals = gather_signals(db, site, year)
        if len(signals) < 2:
            continue
        confidence = min(100, sum(s.weight for s in signals))
        if confidence < 38:
            continue
        lead_kind = _classify_lead(signals)
        digest_payload = {
            'site': site,
            'kind': lead_kind,
            'sources': sorted(s.source_table for s in signals),
            'bucket': year // 5,
        }
        digest = hashlib.sha256(
            json.dumps(digest_payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
        ).hexdigest()[:24]
        cur = db.execute(
            '''INSERT OR IGNORE INTO convergence_leads
               (settlement,discovered_year,expires_year,lead_kind,signal_count,
                confidence,evidence_digest,status)
               VALUES(?,?,?,?,?,?,?,'open')''',
            (site, year, year + 6, lead_kind, len(signals), confidence, digest),
        )
        if cur.rowcount:
            lid = cur.lastrowid
            for sig in signals:
                db.execute(
                    '''INSERT INTO convergence_evidence_items(lead,source_table,weight,summary)
                       VALUES(?,?,?,?)''',
                    (lid, sig.source_table, sig.weight, sig.summary),
                )


def step(world, year):
    if not rules.get(world.db, 'opportunity-convergence-enabled'):
        return
    step_convergence(world.db, year)


def inspect(db, page=1):
    for lid, site, y0, y1, kind, count, conf, status in page_rows(
        db,
        '''SELECT id,settlement,discovered_year,expires_year,lead_kind,signal_count,confidence,status
           FROM convergence_leads ORDER BY confidence DESC,discovered_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Lead #{lid} site #{site} {kind} [{status}] | {count} signals '
            f'| conf {conf}% | {y0}-{y1}'
        )
