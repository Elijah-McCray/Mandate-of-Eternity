"""Currency denominations, explicit redenomination rules, and exchange evidence.

Implements Sections 027 and 077 of the Mandate of Eternity specification:
- Records sovereign/regional currency epochs (`currency_denominations`) with
  explicit integer exchange ratios (basis points).
- Performs bounded redenomination events (`redenomination_events`) that convert
  treasury snapshots cleanly using integer arithmetic while preserving old
  denomination labels, exchange evidence, and rounding dust.
"""

from dataclasses import dataclass

from mandate_sim.runtime.registry import page_rows
from mandate_sim.society.society import rng_for
from mandate_sim.world import rules


SCHEMA = """
CREATE TABLE currency_denominations(
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    label TEXT NOT NULL,
    introduced_year INTEGER NOT NULL,
    retired_year INTEGER,
    ratio_to_base_bps INTEGER NOT NULL CHECK(ratio_to_base_bps>0),
    status TEXT NOT NULL CHECK(status IN ('active','retired'))
);
CREATE TABLE redenomination_events(
    id INTEGER PRIMARY KEY,
    settlement INTEGER NOT NULL REFERENCES settlements(id),
    old_denomination INTEGER NOT NULL REFERENCES currency_denominations(id),
    new_denomination INTEGER NOT NULL REFERENCES currency_denominations(id),
    year INTEGER NOT NULL,
    old_amount INTEGER NOT NULL CHECK(old_amount>=0),
    new_amount INTEGER NOT NULL CHECK(new_amount>=0),
    rounding_dust INTEGER NOT NULL CHECK(rounding_dust>=0),
    CHECK(old_denomination<>new_denomination)
);
CREATE INDEX cd_by_status ON currency_denominations(status,introduced_year DESC);
CREATE INDEX re_by_site_yr ON redenomination_events(settlement,year DESC,id DESC);
-- Currency is accounted for independently of a nominal price quote.  Account
-- balances make circulating/reserved supply inspectable and the journal gives
-- every transfer a two-sided counterparty.
CREATE TABLE currency_issuers(
    id INTEGER PRIMARY KEY, denomination INTEGER NOT NULL UNIQUE REFERENCES currency_denominations(id),
    issuer_settlement INTEGER REFERENCES settlements(id), creation_rule TEXT NOT NULL
        CHECK(creation_rule IN ('mint','mining','authorized_credit')),
    annual_issue_limit INTEGER NOT NULL CHECK(annual_issue_limit>=0), active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1))
);
CREATE TABLE currency_accounts(
    id INTEGER PRIMARY KEY, denomination INTEGER NOT NULL REFERENCES currency_denominations(id),
    holder_kind TEXT NOT NULL CHECK(holder_kind IN ('settlement','household','carrier','reserve')),
    holder_id INTEGER NOT NULL, available_subunits INTEGER NOT NULL DEFAULT 0 CHECK(available_subunits>=0),
    reserved_subunits INTEGER NOT NULL DEFAULT 0 CHECK(reserved_subunits>=0),
    UNIQUE(denomination,holder_kind,holder_id)
);
CREATE TABLE currency_journal(
    id INTEGER PRIMARY KEY, year INTEGER NOT NULL, denomination INTEGER NOT NULL REFERENCES currency_denominations(id),
    debit_account INTEGER REFERENCES currency_accounts(id), credit_account INTEGER REFERENCES currency_accounts(id),
    amount_subunits INTEGER NOT NULL CHECK(amount_subunits>0), event_kind TEXT NOT NULL
        CHECK(event_kind IN ('transfer','reserve','release','issue','burn','redenomination')),
    note TEXT NOT NULL,
    CHECK((event_kind IN ('issue','burn') AND (debit_account IS NULL OR credit_account IS NULL))
       OR (event_kind NOT IN ('issue','burn') AND debit_account IS NOT NULL AND credit_account IS NOT NULL))
);
CREATE TABLE currency_acceptance(
    settlement INTEGER NOT NULL REFERENCES settlements(id), denomination INTEGER NOT NULL REFERENCES currency_denominations(id),
    accepted INTEGER NOT NULL CHECK(accepted IN (0,1)), observed_year INTEGER NOT NULL,
    PRIMARY KEY(settlement,denomination)
);
CREATE TABLE barter_exchange_offers(
    id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL,
    offered_kind TEXT NOT NULL, requested_kind TEXT NOT NULL, offered_units INTEGER NOT NULL CHECK(offered_units>0),
    requested_units INTEGER NOT NULL CHECK(requested_units>0), status TEXT NOT NULL CHECK(status IN ('open','accepted','expired')),
    CHECK(offered_kind<>requested_kind)
);
CREATE INDEX currency_journal_year ON currency_journal(year DESC,id DESC);
CREATE INDEX currency_accounts_holder ON currency_accounts(holder_kind,holder_id);
CREATE INDEX barter_offer_market ON barter_exchange_offers(settlement,status,year DESC);
-- A collectible coin is a single physical object, deliberately separate from
-- fungible account units.  It may be valued uncertainly without creating cash.
CREATE TABLE coin_collectibles(
    id INTEGER PRIMARY KEY, denomination INTEGER NOT NULL REFERENCES currency_denominations(id),
    serial_mark TEXT NOT NULL UNIQUE, minted_year INTEGER NOT NULL, origin_settlement INTEGER REFERENCES settlements(id),
    custodian_kind TEXT NOT NULL CHECK(custodian_kind IN ('person','household','settlement','institution')),
    custodian_id INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('held','lost','retired')),
    provenance_note TEXT NOT NULL
);
CREATE TABLE coin_collectible_appraisals(
    id INTEGER PRIMARY KEY, collectible INTEGER NOT NULL REFERENCES coin_collectibles(id), year INTEGER NOT NULL,
    appraiser TEXT NOT NULL, estimated_subunits INTEGER NOT NULL CHECK(estimated_subunits>=0),
    confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100), evidence_note TEXT NOT NULL
);
CREATE INDEX collectible_custody ON coin_collectibles(custodian_kind,custodian_id,status);
"""


@dataclass(frozen=True)
class ExchangeResult:
    """Exact integer conversion result with explicit rounding remainder."""
    new_amount: int
    dust: int


def convert_integer(amount, old_bps, new_bps):
    """Convert integer currency units without floats, preserving remainder dust."""
    scaled = amount * old_bps
    return ExchangeResult(new_amount=scaled // new_bps, dust=scaled % new_bps)


def _has_table(db, name):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    )


def _ensure_accounting_schema(db):
    """Add the additive ledger tables when loading a pre-ledger world."""
    from mandate_sim.runtime.schema_migrations import execute_script
    execute_script(db, '''
    CREATE TABLE IF NOT EXISTS currency_issuers(id INTEGER PRIMARY KEY, denomination INTEGER NOT NULL UNIQUE REFERENCES currency_denominations(id), issuer_settlement INTEGER REFERENCES settlements(id), creation_rule TEXT NOT NULL CHECK(creation_rule IN ('mint','mining','authorized_credit')), annual_issue_limit INTEGER NOT NULL CHECK(annual_issue_limit>=0), active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)));
    CREATE TABLE IF NOT EXISTS currency_accounts(id INTEGER PRIMARY KEY, denomination INTEGER NOT NULL REFERENCES currency_denominations(id), holder_kind TEXT NOT NULL CHECK(holder_kind IN ('settlement','household','carrier','reserve')), holder_id INTEGER NOT NULL, available_subunits INTEGER NOT NULL DEFAULT 0 CHECK(available_subunits>=0), reserved_subunits INTEGER NOT NULL DEFAULT 0 CHECK(reserved_subunits>=0), UNIQUE(denomination,holder_kind,holder_id));
    CREATE TABLE IF NOT EXISTS currency_journal(id INTEGER PRIMARY KEY, year INTEGER NOT NULL, denomination INTEGER NOT NULL REFERENCES currency_denominations(id), debit_account INTEGER REFERENCES currency_accounts(id), credit_account INTEGER REFERENCES currency_accounts(id), amount_subunits INTEGER NOT NULL CHECK(amount_subunits>0), event_kind TEXT NOT NULL CHECK(event_kind IN ('transfer','reserve','release','issue','burn','redenomination')), note TEXT NOT NULL, CHECK((event_kind IN ('issue','burn') AND (debit_account IS NULL OR credit_account IS NULL)) OR (event_kind NOT IN ('issue','burn') AND debit_account IS NOT NULL AND credit_account IS NOT NULL)));
    CREATE TABLE IF NOT EXISTS currency_acceptance(settlement INTEGER NOT NULL REFERENCES settlements(id), denomination INTEGER NOT NULL REFERENCES currency_denominations(id), accepted INTEGER NOT NULL CHECK(accepted IN (0,1)), observed_year INTEGER NOT NULL, PRIMARY KEY(settlement,denomination));
    CREATE TABLE IF NOT EXISTS barter_exchange_offers(id INTEGER PRIMARY KEY, settlement INTEGER NOT NULL REFERENCES settlements(id), year INTEGER NOT NULL, offered_kind TEXT NOT NULL, requested_kind TEXT NOT NULL, offered_units INTEGER NOT NULL CHECK(offered_units>0), requested_units INTEGER NOT NULL CHECK(requested_units>0), status TEXT NOT NULL CHECK(status IN ('open','accepted','expired')), CHECK(offered_kind<>requested_kind));
    CREATE INDEX IF NOT EXISTS currency_journal_year ON currency_journal(year DESC,id DESC);
    CREATE INDEX IF NOT EXISTS currency_accounts_holder ON currency_accounts(holder_kind,holder_id);
    CREATE INDEX IF NOT EXISTS barter_offer_market ON barter_exchange_offers(settlement,status,year DESC);
    CREATE TABLE IF NOT EXISTS coin_collectibles(id INTEGER PRIMARY KEY, denomination INTEGER NOT NULL REFERENCES currency_denominations(id), serial_mark TEXT NOT NULL UNIQUE, minted_year INTEGER NOT NULL, origin_settlement INTEGER REFERENCES settlements(id), custodian_kind TEXT NOT NULL CHECK(custodian_kind IN ('person','household','settlement','institution')), custodian_id INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('held','lost','retired')), provenance_note TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS coin_collectible_appraisals(id INTEGER PRIMARY KEY, collectible INTEGER NOT NULL REFERENCES coin_collectibles(id), year INTEGER NOT NULL, appraiser TEXT NOT NULL, estimated_subunits INTEGER NOT NULL CHECK(estimated_subunits>=0), confidence INTEGER NOT NULL CHECK(confidence BETWEEN 0 AND 100), evidence_note TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS collectible_custody ON coin_collectibles(custodian_kind,custodian_id,status);
    ''')


def _ensure_base_currency(db, year):
    existing = db.execute('SELECT count(*) FROM currency_denominations').fetchone()[0]
    if existing == 0:
        db.execute(
            '''INSERT INTO currency_denominations(code,label,introduced_year,ratio_to_base_bps,status)
               VALUES('SILVER_STD','Standard Silver Tael',?,10000,'active')''',
            (year,),
        )
    denom = db.execute("SELECT id FROM currency_denominations WHERE code='SILVER_STD'").fetchone()
    if denom:
        did = denom[0]
        db.execute('''INSERT OR IGNORE INTO currency_issuers
                      (denomination,issuer_settlement,creation_rule,annual_issue_limit,active)
                      VALUES(?,NULL,'mint',1000000,1)''', (did,))
        # A settlement's pre-existing treasury is recognised once as a real
        # opening balance; this is not newly minted money.
        if _has_table(db, 'settlement_economy'):
            for site, treasury in db.execute('SELECT settlement,treasury FROM settlement_economy'):
                db.execute('''INSERT OR IGNORE INTO currency_accounts
                              (denomination,holder_kind,holder_id,available_subunits)
                              VALUES(?,'settlement',?,?)''', (did, site, treasury))
                db.execute('''INSERT OR IGNORE INTO currency_acceptance
                              (settlement,denomination,accepted,observed_year) VALUES(?,?,1,?)''',
                           (site, did, year))


def account_for(db, denomination, holder_kind, holder_id):
    """Return a persistent account, creating an empty account only on demand."""
    db.execute('''INSERT OR IGNORE INTO currency_accounts
                  (denomination,holder_kind,holder_id) VALUES(?,?,?)''',
               (denomination, holder_kind, holder_id))
    return db.execute('''SELECT id FROM currency_accounts WHERE denomination=? AND holder_kind=? AND holder_id=?''',
                      (denomination, holder_kind, holder_id)).fetchone()[0]


def transfer_subunits(db, year, denomination, debit, credit, amount, note=''):
    """Move integer subunits atomically between accounts, never creating money."""
    if type(amount) is not int or amount <= 0 or debit == credit:
        return False
    if db.execute('SELECT 1 FROM currency_accounts WHERE id=? AND denomination=?', (credit, denomination)).fetchone() is None:
        return False
    debited = db.execute('''UPDATE currency_accounts SET available_subunits=available_subunits-?
                            WHERE id=? AND denomination=? AND available_subunits>=?''', (amount, debit, denomination, amount)).rowcount
    if not debited:
        return False
    db.execute('UPDATE currency_accounts SET available_subunits=available_subunits+? WHERE id=?',
               (amount, credit))
    db.execute('''INSERT INTO currency_journal
                  (year,denomination,debit_account,credit_account,amount_subunits,event_kind,note)
                  VALUES(?,?,?,?,?,'transfer',?)''', (year, denomination, debit, credit, amount, note))
    return True


def reserve_subunits(db, year, denomination, account, amount, note=''):
    """Reserve funds for a future order without treating the reserve as spending."""
    if type(amount) is not int or amount <= 0 or not db.execute('''UPDATE currency_accounts
            SET available_subunits=available_subunits-?,reserved_subunits=reserved_subunits+?
            WHERE id=? AND denomination=? AND available_subunits>=?''', (amount, amount, account, denomination, amount)).rowcount:
        return False
    db.execute('''INSERT INTO currency_journal(year,denomination,debit_account,credit_account,amount_subunits,event_kind,note)
                  VALUES(?,?,?,?,?,'reserve',?)''', (year, denomination, account, account, amount, note))
    return True


def release_subunits(db, year, denomination, account, amount, note=''):
    """Release only funds actually reserved in the same denomination/account."""
    if type(amount) is not int or amount <= 0 or not db.execute('''UPDATE currency_accounts
            SET available_subunits=available_subunits+?, reserved_subunits=reserved_subunits-?
            WHERE id=? AND denomination=? AND reserved_subunits>=?''',
            (amount, amount, account, denomination, amount)).rowcount:
        return False
    db.execute('''INSERT INTO currency_journal(year,denomination,debit_account,credit_account,amount_subunits,event_kind,note)
                  VALUES(?,?,?,?,?,'release',?)''', (year, denomination, account, account, amount, note))
    return True


def issue_subunits(db, year, denomination, recipient, amount, note='authorized issuance'):
    """Issue under the registered rule and annual cap; all supply growth is explicit."""
    issuer = db.execute('''SELECT annual_issue_limit FROM currency_issuers
                           WHERE denomination=? AND active=1''', (denomination,)).fetchone()
    already = db.execute('''SELECT coalesce(sum(amount_subunits),0) FROM currency_journal
                            WHERE denomination=? AND year=? AND event_kind='issue' ''',
                         (denomination, year)).fetchone()[0]
    if not issuer or type(amount) is not int or amount <= 0 or already + amount > issuer[0]:
        return False
    if not db.execute('UPDATE currency_accounts SET available_subunits=available_subunits+? WHERE id=? AND denomination=?',
                      (amount, recipient, denomination)).rowcount:
        return False
    db.execute('''INSERT INTO currency_journal(year,denomination,credit_account,amount_subunits,event_kind,note)
                  VALUES(?,?,?,?, 'issue',?)''', (year, denomination, recipient, amount, note))
    return True


def offer_barter(db, settlement, year, offered_kind, requested_kind, offered_units, requested_units):
    """Record barter only as an explicit, mutually typed exchange proposal."""
    if offered_kind == requested_kind or min(offered_units, requested_units) <= 0:
        return None
    cur = db.execute('''INSERT INTO barter_exchange_offers
                      (settlement,year,offered_kind,requested_kind,offered_units,requested_units,status)
                      VALUES(?,?,?,?,?,?,'open')''',
                     (settlement, year, offered_kind, requested_kind, offered_units, requested_units))
    return cur.lastrowid


def register_collectible_coin(db, denomination, serial_mark, minted_year, origin_settlement,
                              custodian_kind, custodian_id, provenance_note):
    """Register a significant coin as one custodial object, not spendable cash."""
    if custodian_kind not in ('person', 'household', 'settlement', 'institution') or not serial_mark:
        return None
    cur = db.execute('''INSERT OR IGNORE INTO coin_collectibles
        (denomination,serial_mark,minted_year,origin_settlement,custodian_kind,custodian_id,status,provenance_note)
        VALUES(?,?,?,?,?,?, 'held',?)''',
        (denomination, serial_mark, minted_year, origin_settlement, custodian_kind, custodian_id, provenance_note))
    return cur.lastrowid or db.execute('SELECT id FROM coin_collectibles WHERE serial_mark=?', (serial_mark,)).fetchone()[0]


def appraise_collectible_coin(db, collectible, year, appraiser, estimated_subunits, confidence, evidence_note):
    """Store an appraisal as evidence only; it never alters monetary supply."""
    if not appraiser or estimated_subunits < 0 or not 0 <= confidence <= 100:
        return None
    cur = db.execute('''INSERT INTO coin_collectible_appraisals
        (collectible,year,appraiser,estimated_subunits,confidence,evidence_note) VALUES(?,?,?,?,?,?)''',
        (collectible, year, appraiser, estimated_subunits, confidence, evidence_note))
    return cur.lastrowid


def _maybe_redenominate(db, year, seed):
    rng = rng_for(seed, 'currency-reform', year)
    if rng.randrange(100) >= 3:
        return
    active = db.execute(
        '''SELECT id,ratio_to_base_bps FROM currency_denominations
           WHERE status='active' ORDER BY id DESC LIMIT 1'''
    ).fetchone()
    if not active:
        return
    old_id, old_bps = active
    new_bps = max(5000, min(20000, old_bps + (2500 if rng.randrange(2) else -1000)))
    if new_bps == old_bps:
        return
    code = f'COIN_Y{year}'
    cur = db.execute(
        '''INSERT OR IGNORE INTO currency_denominations
           (code,label,introduced_year,ratio_to_base_bps,status)
           VALUES(?,?,?,?,'active')''',
        (code, f'Reformed Coinage (Yr {year})', year, new_bps),
    )
    if not cur.rowcount:
        return
    new_id = cur.lastrowid
    db.execute('''INSERT OR IGNORE INTO currency_issuers
                  (denomination,issuer_settlement,creation_rule,annual_issue_limit,active)
                  VALUES(?,NULL,'mint',1000000,1)''', (new_id,))
    db.execute(
        "UPDATE currency_denominations SET status='retired',retired_year=? WHERE id=?",
        (year, old_id),
    )
    has_se = _has_table(db, 'settlement_economy')
    sites = db.execute('SELECT id FROM settlements ORDER BY id LIMIT 16').fetchall()
    for (site_id,) in sites:
        old_amt = 0
        if has_se:
            row = db.execute(
                'SELECT treasury FROM settlement_economy WHERE settlement=?', (site_id,)
            ).fetchone()
            old_amt = row[0] if row else 0
        conv = convert_integer(old_amt, old_bps, new_bps)
        db.execute(
            '''INSERT INTO redenomination_events
               (settlement,old_denomination,new_denomination,year,old_amount,new_amount,rounding_dust)
               VALUES(?,?,?,?,?,?,?)''',
            (site_id, old_id, new_id, year, old_amt, conv.new_amount, conv.dust),
        )
        # The denomination conversion is a labeled accounting event, not a
        # hidden change in supply.  Existing account holders retain auditable
        # old balances until an integrating payment system elects to exchange.
        db.execute('''INSERT OR REPLACE INTO currency_acceptance
                      (settlement,denomination,accepted,observed_year) VALUES(?,?,1,?)''',
                   (site_id, new_id, year))


def monetary_snapshot(db, year):
    """Return supply, reserves and transaction volume without equating them to welfare."""
    supply = db.execute('''SELECT coalesce(sum(available_subunits+reserved_subunits),0)
                           FROM currency_accounts''').fetchone()[0]
    reserved = db.execute('SELECT coalesce(sum(reserved_subunits),0) FROM currency_accounts').fetchone()[0]
    volume = db.execute('''SELECT coalesce(sum(amount_subunits),0) FROM currency_journal
                           WHERE year=? AND event_kind='transfer' ''', (year,)).fetchone()[0]
    # The household distribution is deliberately exposed separately from cash:
    # no caller can infer wellbeing solely from the nominal supply figure.
    households = db.execute('''SELECT count(*),coalesce(sum(CASE WHEN savings<=0 THEN 1 ELSE 0 END),0)
                               FROM households WHERE dissolved IS NULL''').fetchone() if _has_table(db, 'households') else (0, 0)
    return {'circulating_subunits': supply - reserved, 'reserved_subunits': reserved,
            'transfer_volume': volume, 'active_households': households[0],
            'cash_poor_households': households[1]}


def step(world, year):
    if not rules.get(world.db, 'currency-reform-enabled'):
        return
    _ensure_accounting_schema(world.db)
    _ensure_base_currency(world.db, year)
    _maybe_redenominate(world.db, year, world.seed)
    world.db.execute("UPDATE barter_exchange_offers SET status='expired' WHERE status='open' AND year<?", (year,))


def inspect(db, page=1):
    """Display currency denominations and historical redenomination events."""
    for eid, site_id, old_d, new_d, yr, old_a, new_a, dust in page_rows(
        db,
        '''SELECT id,settlement,old_denomination,new_denomination,year,old_amount,new_amount,rounding_dust
           FROM redenomination_events ORDER BY year DESC,id DESC''',
        (),
        page,
    ):
        print(
            f'Redenom #{eid} | site #{site_id} yr {yr} | #{old_d}->#{new_d} | '
            f'{old_a}->{new_a} (dust {dust})'
        )
    snap = monetary_snapshot(db, max([r[0] for r in db.execute('SELECT coalesce(max(year),0) FROM currency_journal')], default=0))
    print('Currency totals | circulating {circulating_subunits} | reserved {reserved_subunits} | '
          'transfer volume {transfer_volume} | cash-poor households {cash_poor_households}/{active_households} '
          '(not a welfare conclusion)'.format(**snap))
    if _has_table(db, 'coin_collectibles'):
        print('Tracked collectible coins (physical custody; appraisals are non-binding):')
        for coin, serial, denomination, minted, holder_kind, holder, status, value, confidence in page_rows(
            db, '''SELECT c.id,c.serial_mark,c.denomination,c.minted_year,c.custodian_kind,c.custodian_id,c.status,
                          a.estimated_subunits,a.confidence FROM coin_collectibles c
                   LEFT JOIN coin_collectible_appraisals a ON a.id=(SELECT id FROM coin_collectible_appraisals
                       WHERE collectible=c.id ORDER BY year DESC,id DESC LIMIT 1)
                   ORDER BY c.id DESC''', (), page
        ):
            appraisal = '-' if value is None else f'{value} ({confidence}% confidence)'
            print(f'Coin #{coin} {serial} denom #{denomination}, minted {minted} | {status} by {holder_kind} #{holder} | appraisal {appraisal}')
