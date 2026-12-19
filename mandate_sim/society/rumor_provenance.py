"""Origin-tracked rumors, claim forwarding chains, and echo deduplication.

Implements Sections 029, 061, and 074 of the Mandate of Eternity specification:
- Stores immutable claim propositions (`rumor_claims`) with a canonical root
  digest so relayed copies never masquerade as independent corroboration.
- Tracks per-recipient delivery (`rumor_deliveries`) with bounded confidence,
  hop count, and source reliability.
- Supports explicit retraction/discredit (`rumor_discredits`) without deleting
  historical claim records or authoritative world events.
"""

from dataclasses import dataclass
import hashlib
import json

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE rumor_claims(
    id INTEGER PRIMARY KEY,
    root_claim INTEGER REFERENCES rumor_claims(id),
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    origin_year INTEGER NOT NULL,
    topic TEXT NOT NULL CHECK(topic IN (
        'harvest_outlook','realm_breakthrough','sect_dispute','ruin_sighting','market_shortage'
    )),
    polarity TEXT NOT NULL CHECK(polarity IN ('positive','negative','neutral')),
    truth_status TEXT NOT NULL CHECK(truth_status IN ('verified','unverified','discredited')),
    root_digest TEXT NOT NULL,
    summary TEXT NOT NULL
);
CREATE TABLE rumor_deliveries(
    id INTEGER PRIMARY KEY,
    claim INTEGER NOT NULL REFERENCES rumor_claims(id),
    recipient INTEGER NOT NULL REFERENCES people(id),
    year INTEGER NOT NULL,
    hop_count INTEGER NOT NULL DEFAULT 0 CHECK(hop_count>=0),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100),
    deduped_echo INTEGER NOT NULL DEFAULT 0 CHECK(deduped_echo IN (0,1)),
    UNIQUE(claim,recipient)
);
CREATE TABLE rumor_discredits(
    id INTEGER PRIMARY KEY,
    claim INTEGER NOT NULL UNIQUE REFERENCES rumor_claims(id),
    year INTEGER NOT NULL,
    reason_code TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX rumor_by_site ON rumor_claims(settlement,origin_year DESC,id DESC);
CREATE INDEX rumor_by_root ON rumor_claims(root_digest,origin_year DESC);
CREATE INDEX rdeliv_by_recip ON rumor_deliveries(recipient,year DESC);
"""


@dataclass(frozen=True)
class ClaimSeed:
    """Grounded proposition minted from an actual world state condition."""
    settlement: int
    topic: str
    polarity: str
    truth_status: str
    summary: str


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _root_digest(settlement, topic, polarity, year):
    payload = {
        'settlement': settlement,
        'topic': topic,
        'polarity': polarity,
        'bucket': year // 2,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    ).hexdigest()[:20]


def _gather_grounded_seeds(db, year):
    """Derive claim propositions from real live tables instead of fabricated lore."""
    seeds = []
    if _has_table(db, 'drought_logs'):
        for site, sev in db.execute(
            'SELECT settlement,severity FROM drought_logs WHERE year=? AND severity>=2 LIMIT 4',
            (year,),
        ).fetchall():
            seeds.append(ClaimSeed(
                site, 'harvest_outlook', 'negative', 'verified',
                f'Observed drought severity {sev}/5 threatening harvests at site #{site}.',
            ))
    if _has_table(db, 'breakthrough_assessments'):
        for site, verdict in db.execute(
            "SELECT settlement,verdict FROM breakthrough_assessments WHERE year=? AND verdict='ready' LIMIT 4",
            (year,),
        ).fetchall():
            seeds.append(ClaimSeed(
                site, 'realm_breakthrough', 'positive', 'unverified',
                f'Talk of a {verdict} breakthrough candidate near site #{site}.',
            ))
    if _has_table(db, 'market_price_indices'):
        for site, mat in db.execute(
            "SELECT settlement,material FROM market_price_indices WHERE year=? AND state='scarce' LIMIT 4",
            (year,),
        ).fetchall():
            seeds.append(ClaimSeed(
                site, 'market_shortage', 'negative', 'verified',
                f'Reports of scarce {mat} supply at site #{site}.',
            ))
    if _has_table(db, 'convergence_leads'):
        for site, conf in db.execute(
            "SELECT settlement,confidence FROM convergence_leads WHERE status='open' ORDER BY confidence DESC LIMIT 3"
        ).fetchall():
            seeds.append(ClaimSeed(
                site, 'ruin_sighting', 'neutral', 'unverified',
                f'Sighting lead at site #{site} (confidence {conf}%).',
            ))
    return seeds


def _mint_claims(db, year):
    for seed in _gather_grounded_seeds(db, year):
        rd = _root_digest(seed.settlement, seed.topic, seed.polarity, year)
        exists = db.execute(
            'SELECT id FROM rumor_claims WHERE root_digest=? LIMIT 1',
            (rd,),
        ).fetchone()
        if exists:
            continue
        db.execute(
            '''INSERT INTO rumor_claims
               (root_claim,settlement,origin_year,topic,polarity,truth_status,root_digest,summary)
               VALUES(NULL,?,?,?,?,?,?,?)''',
            (seed.settlement, year, seed.topic, seed.polarity, seed.truth_status, rd, seed.summary),
        )


def _propagate_claims(db, year, seed):
    """Relay active claims to nearby residents while flagging shared-root echoes."""
    claims = db.execute(
        '''SELECT id,settlement,truth_status,root_digest
           FROM rumor_claims
           WHERE truth_status<>'discredited' AND ?-origin_year<=4
           ORDER BY origin_year DESC,id DESC LIMIT 12''',
        (year,),
    ).fetchall()
    for cid, site, status, rd in claims:
        people = db.execute(
            '''SELECT id,comprehension FROM people
               WHERE death IS NULL AND home=?
               ORDER BY id LIMIT 10''',
            (site,),
        ).fetchall()
        for pid, comp in people:
            rng = rng_for(seed, 'rumor-relay', cid, pid, year)
            if rng.randrange(100) >= 35:
                continue
            already_root = db.execute(
                '''SELECT 1 FROM rumor_deliveries d
                   JOIN rumor_claims c ON c.id=d.claim
                   WHERE d.recipient=? AND c.root_digest=? LIMIT 1''',
                (pid, rd),
            ).fetchone()
            deduped = 1 if already_root else 0
            base_conf = 74 if status == 'verified' else 48
            conf = max(12, min(95, base_conf + (comp - 50) // 4 - (20 if deduped else 0)))
            db.execute(
                '''INSERT OR IGNORE INTO rumor_deliveries
                   (claim,recipient,year,hop_count,confidence,deduped_echo)
                   VALUES(?,?,?,1,?,?)''',
                (cid, pid, year, conf, deduped),
            )


def _discredit_stale_claims(db, year):
    """Retract aging unverified claims without deleting original claim history."""
    stale = db.execute(
        '''SELECT id FROM rumor_claims
           WHERE truth_status='unverified' AND ?-origin_year>=6
           ORDER BY id LIMIT 8''',
        (year,),
    ).fetchall()
    for (cid,) in stale:
        db.execute(
            "UPDATE rumor_claims SET truth_status='discredited' WHERE id=?",
            (cid,),
        )
        db.execute(
            '''INSERT OR IGNORE INTO rumor_discredits(claim,year,reason_code,detail)
               VALUES(?,?,'STALE_UNCORROBORATED','No independent evidence arrived within 6 years.')''',
            (cid, year),
        )


def step_rumors(db, year, seed):
    """Mint grounded rumors, propagate with echo deduplication, and retract stale claims."""
    _mint_claims(db, year)
    _propagate_claims(db, year, seed)
    _discredit_stale_claims(db, year)


def step(world, year):
    if not rules.get(world.db, 'rumor-provenance-enabled'):
        return
    step_rumors(world.db, year, world.seed)


def inspect(db, page=1):
    """Display recent origin-tracked rumor claims and their truth status."""
    for cid, site, yr, topic, pol, status, summary in page_rows(
        db,
        '''SELECT id,settlement,origin_year,topic,polarity,truth_status,summary
           FROM rumor_claims ORDER BY origin_year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Claim #{cid} | site #{site} yr {yr} | {topic} ({pol}) | '
            f'{status} | {summary}'
        )
