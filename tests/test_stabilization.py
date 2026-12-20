"""Regression checks for cross-worker schema and transaction repairs."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from mandate import World
from mandate_sim.cultivation import genetics_expression
from mandate_sim.economy import currency_reform, market_clearing, loan_ledger, guild_escrow, person_cash, household_ledgers, labor_capacity
from mandate_sim.economy import material_provenance, auction_clearing, freight_network
from mandate_sim.economy import relay_logistics,spatial_freight
from mandate_sim.economy import herb_gardens,timber_yards,quarry_sites,paper_mills,silk_looms
from mandate_sim.world import mineral_veins
from mandate_sim.cultivation import legacy_wills
from mandate_sim.population import estate_settlement, households
from mandate_sim.runtime import schema_migrations
from mandate_sim.society.society import rng_for
from mandate_sim.tools import audit, observer_contract, reports


class SchemaTransactions(unittest.TestCase):
    def test_comments_literals_and_trigger_body_stay_inside_transaction(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('BEGIN')
            schema_migrations.execute_script(db, """
                -- A comment; must not become its own query.
                CREATE TABLE example(value TEXT);
                CREATE TABLE log(value TEXT);
                CREATE TRIGGER example_insert AFTER INSERT ON example BEGIN
                    INSERT INTO log VALUES('one;two');
                    INSERT INTO log VALUES(NEW.value);
                END;
                INSERT INTO example VALUES('three;four');
            """)
            self.assertTrue(db.in_transaction)
            self.assertEqual(db.execute('SELECT value FROM log ORDER BY rowid').fetchall(),
                             [('one;two',), ('three;four',)])
            db.rollback()
            self.assertEqual(db.execute("SELECT count(*) FROM sqlite_master WHERE name='example'").fetchone()[0],0)

    def test_additive_install_is_idempotent_and_preserves_rows(self):
        with closing(sqlite3.connect(':memory:')) as db:
            schema = 'CREATE TABLE data(id INTEGER PRIMARY KEY); CREATE INDEX data_idx ON data(id);'
            schema_migrations.install_additions(db,schema)
            db.execute('INSERT INTO data VALUES(42)')
            schema_migrations.install_additions(db,schema)
            self.assertEqual(db.execute('SELECT * FROM data').fetchall(),[(42,)])
            with self.assertRaises(ValueError):
                schema_migrations.install_additions(db,'DELETE FROM data;')


class WorkerIntegration(unittest.TestCase):
    def setUp(self):
        self.world=World(':memory:')
        self.addCleanup(self.world.close)
        self.world.initialize(100,42,'cultivation',40)
        self.db=self.world.db

    def test_fresh_schema_and_read_only_catalog(self):
        self.assertEqual(self.world.seed,42)
        self.assertEqual(observer_contract.contract_report(self.db)['missing'],())
        self.world.step()
        self.assertEqual(self.db.execute('PRAGMA integrity_check').fetchall(),[('ok',)])
        self.assertEqual(self.db.execute('PRAGMA foreign_key_check').fetchall(),[])
        for check in audit.CHECKS:
            self.db.execute(check.query).fetchmany(1)
        for dataset in reports.DATASETS.values():
            start,end=(0,1) if dataset.reviewed_year is not None else (None,None)
            query,args=reports.query_specification(dataset,start,end)
            self.db.execute(query,args).fetchmany(1)

    def test_private_root_test_does_not_supply_public_truth(self):
        person,site=self.db.execute('SELECT id,home FROM people WHERE root=0 ORDER BY id LIMIT 1').fetchone()
        result=genetics_expression.test_root(self.db,person,0,settlement=site,disclose=False)
        self.assertEqual(result['grade'],'absent')
        self.assertFalse(genetics_expression.root_capability(self.db,person))
        self.assertEqual(genetics_expression.assess_profile(self.db,person,known=True)['root']['grade'],'unverified')
        genetics_expression.test_root(self.db,person,0,settlement=site,disclose=True)
        self.assertEqual(genetics_expression.assess_profile(self.db,person,known=True)['root']['grade'],'absent')

    def test_market_escrow_and_indivisible_lot_conservation(self):
        self.db.execute("INSERT INTO settlements VALUES(2,'Second',1,0,'forest',90,45,100,50,0,0,0)")
        self.db.execute('INSERT INTO settlement_economy(settlement,base_capacity,treasury) VALUES(2,100,500)')
        self.db.execute('UPDATE settlement_economy SET treasury=500 WHERE settlement=1')
        lot=self.db.execute("""INSERT INTO material_lots(origin_site,current_site,material,renewable,grade,created_year,
            initial_qty,remaining_qty,lineage_digest,status) VALUES(1,1,'ore',0,50,0,4,4,'regression','available')""").lastrowid
        start=self.db.execute('SELECT sum(treasury) FROM settlement_economy').fetchone()[0]
        sell=market_clearing._place_order(self.db,0,1,'ore','sell',4,5,0)
        self.assertIsNotNone(sell)
        self.assertIsNone(self.db.execute('SELECT id FROM available_material_lots WHERE id=?',(lot,)).fetchone())
        self.assertIsNone(market_clearing._place_order(self.db,0,1,'ore','sell',4,5,1))
        buy=market_clearing._place_order(self.db,0,2,'ore','buy',4,7,0)
        market_clearing._clear_orders(self.db,0,'ore')
        self.assertEqual(self.db.execute('SELECT current_site,remaining_qty FROM material_lots WHERE id=?',(lot,)).fetchone(),(1,4))
        for order in (sell,buy):
            self.assertEqual(self.db.execute('SELECT filled_qty,status,escrow_currency FROM market_orders WHERE id=?',(order,)).fetchone(),(4,'filled',0))
        self.assertEqual(self.db.execute('SELECT goods_escrow,seller_paid,buyer_refund FROM market_delivery_contracts').fetchall(),[(24,0,0)])
        self.assertEqual(self.db.execute('SELECT sum(treasury) FROM settlement_economy').fetchone()[0],start-24)
        self.assertEqual(self.db.execute('SELECT count(*) FROM market_transactions').fetchone()[0],0)
        self.assertIsNone(self.db.execute('SELECT id FROM available_material_lots WHERE id=?',(lot,)).fetchone())
        with patch.object(freight_network,'_assess_transit',return_value=freight_network.TransitAssessment(0,0,False,'arrival')):
            freight_network._settle_open_manifests(self.db,2,42)
        market_clearing.settle_delivery_contracts(self.db,2)
        market_clearing.settle_delivery_contracts(self.db,2)
        self.assertEqual(self.db.execute('SELECT current_site,remaining_qty FROM material_lots WHERE id=?',(lot,)).fetchone(),(2,4))
        self.assertEqual(self.db.execute('SELECT sum(treasury) FROM settlement_economy').fetchone()[0],start)
        sell_again=market_clearing._place_order(self.db,2,2,'ore','sell',4,10,2)
        self.assertIsNotNone(sell_again)
        market_clearing._expire_orders(self.db,3)
        self.assertIsNotNone(self.db.execute('SELECT id FROM available_material_lots WHERE id=?',(lot,)).fetchone())
        # A second buy with no available matching sell must refund on expiry.
        order=market_clearing._place_order(self.db,3,1,'ore','buy',3,7,1)
        self.assertIsNotNone(order)
        market_clearing._expire_orders(self.db,4)
        self.assertEqual(self.db.execute('SELECT status,escrow_currency FROM market_orders WHERE id=?',(order,)).fetchone(),('expired',0))
        self.assertEqual(self.db.execute('SELECT sum(treasury) FROM settlement_economy').fetchone()[0],start)

    def test_market_delivery_pays_only_arrived_units_and_refunds_loss(self):
        self.db.execute("INSERT INTO settlements VALUES(2,'Second',1,0,'forest',90,45,100,50,0,0,0)")
        self.db.execute('INSERT INTO settlement_economy(settlement,base_capacity,treasury) VALUES(2,100,500)')
        self.db.execute('UPDATE settlement_economy SET treasury=500 WHERE settlement=1')
        lot=self.db.execute("""INSERT INTO material_lots(origin_site,current_site,material,renewable,grade,created_year,
            initial_qty,remaining_qty,lineage_digest,status) VALUES(1,1,'herb',1,50,0,5,5,'market-loss','available')""").lastrowid
        market_clearing._place_order(self.db,0,1,'herb','sell',5,4,0)
        market_clearing._place_order(self.db,0,2,'herb','buy',5,6,0)
        market_clearing._clear_orders(self.db,0,'herb')
        relay_logistics.step_logistics(self.db,0,42)
        relay_logistics.step_logistics(self.db,0,42)
        self.assertEqual(self.db.execute('SELECT count(*) FROM logistics_manifest_links').fetchone()[0],1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM logistics_dispatches').fetchone()[0],1)
        with patch.object(freight_network,'_assess_transit',return_value=freight_network.TransitAssessment(0,2,False,'partial arrival')):
            freight_network._settle_open_manifests(self.db,2,42)
        market_clearing.settle_delivery_contracts(self.db,2)
        relay_logistics.step_logistics(self.db,2,42)
        self.assertEqual(self.db.execute('SELECT delivered_year,status FROM logistics_dispatches').fetchall(),[(2,'delivered')])
        self.assertEqual(self.db.execute('SELECT current_site,remaining_qty,spoiled_qty FROM material_lots WHERE id=?',(lot,)).fetchone(),(2,3,2))
        self.assertEqual(self.db.execute('SELECT goods_escrow,seller_paid,buyer_refund FROM market_delivery_contracts').fetchone(),(25,15,10))
        self.assertEqual(self.db.execute('SELECT quantity,total_paid FROM market_transactions').fetchone(),(3,15))
        self.assertEqual(self.db.execute('SELECT treasury FROM settlement_economy ORDER BY settlement').fetchall(),[(515,),(485,)])
        check=next(c for c in audit.CHECKS if c.name=='market freight delivery escrow')
        self.assertEqual(self.db.execute(check.query).fetchall(),[])

    def test_spatial_corridor_capacity_reserves_real_manifest_once(self):
        self.db.execute("INSERT INTO settlements VALUES(2,'Second',1,0,'forest',90,45,100,50,0,0,0)")
        self.db.execute('INSERT INTO settlement_economy(settlement,base_capacity,treasury) VALUES(2,100,500)')
        self.db.execute('UPDATE settlement_economy SET treasury=500 WHERE settlement=1')
        corridor=self.db.execute("""INSERT INTO spatial_corridors(origin_site,dest_site,opened_year,capacity_units,stability,upkeep_cost,status)
            VALUES(1,2,0,5,85,3,'active')""").lastrowid
        spatial_freight._step_corridors(self.db,0,42)
        spatial_freight._step_corridors(self.db,0,42)
        self.assertEqual(self.db.execute('SELECT treasury FROM settlement_economy WHERE settlement=1').fetchone()[0],497)
        for n in range(2):
            lot=self.db.execute("""INSERT INTO material_lots(origin_site,current_site,material,renewable,grade,created_year,
                initial_qty,remaining_qty,lineage_digest,status) VALUES(1,1,'ore',0,50,0,4,4,?,'available')""",(f'spatial-{n}',)).lastrowid
            market_clearing._place_order(self.db,0,1,'ore','sell',4,4,n)
            market_clearing._place_order(self.db,0,2,'ore','buy',4,6,n)
        market_clearing._clear_orders(self.db,0,'ore')
        self.assertEqual(self.db.execute('SELECT used_units FROM spatial_corridors WHERE id=?',(corridor,)).fetchone()[0],4)
        self.assertEqual(self.db.execute('SELECT count(*) FROM spatial_freight_manifest_links').fetchone()[0],1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM freight_manifests').fetchone()[0],2)
        manifest=self.db.execute('SELECT manifest FROM spatial_freight_manifest_links').fetchone()[0]
        spatial_freight.assign_manifest(self.db,manifest,1,2,4,0)
        self.assertEqual(self.db.execute('SELECT used_units FROM spatial_corridors WHERE id=?',(corridor,)).fetchone()[0],4)
        with patch.object(freight_network,'_assess_transit',return_value=freight_network.TransitAssessment(0,0,False,'arrival')):
            freight_network._settle_open_manifests(self.db,2,42)
        market_clearing.settle_delivery_contracts(self.db,2)
        self.assertEqual(self.db.execute('SELECT outcome FROM spatial_dispatches').fetchall(),[('delivered',)])
        for name in ('spatial freight actual dispatch','spatial freight annual capacity'):
            check=next(c for c in audit.CHECKS if c.name==name)
            self.assertEqual(self.db.execute(check.query).fetchall(),[])

    def test_currency_account_identity_and_denomination(self):
        currency_reform._ensure_base_currency(self.db,0)
        denomination=self.db.execute('SELECT id FROM currency_denominations ORDER BY id LIMIT 1').fetchone()[0]
        debit=self.db.execute("INSERT INTO currency_accounts(denomination,holder_kind,holder_id,available_subunits) VALUES(?,'carrier',99,100)",(denomination,)).lastrowid
        credit=self.db.execute("INSERT INTO currency_accounts(denomination,holder_kind,holder_id) VALUES(?,'carrier',100)",(denomination,)).lastrowid
        self.assertFalse(currency_reform.transfer_subunits(self.db,0,denomination,debit,999999,20))
        self.assertTrue(currency_reform.reserve_subunits(self.db,0,denomination,debit,20))
        self.assertTrue(currency_reform.release_subunits(self.db,0,denomination,debit,10))
        self.assertTrue(currency_reform.transfer_subunits(self.db,0,denomination,debit,credit,30))
        self.assertEqual(self.db.execute('SELECT available_subunits,reserved_subunits FROM currency_accounts WHERE id=?',(debit,)).fetchone(),(60,10))
        self.assertEqual(self.db.execute('SELECT available_subunits FROM currency_accounts WHERE id=?',(credit,)).fetchone()[0],30)

    def _budget(self, person, balance):
        site = self.db.execute('SELECT home FROM people WHERE id=?',(person,)).fetchone()[0]
        return self.db.execute('''INSERT INTO household_budgets(settlement,head_person,updated_year,income,
            upkeep_spend,savings,solvency) VALUES(?,?,0,0,0,?,'balanced')''',(site,person,balance)).lastrowid

    def test_municipal_loan_moves_principal_and_repayment_exactly_once(self):
        person,site = self.db.execute('SELECT id,home FROM people WHERE birth<=-18 ORDER BY id LIMIT 1').fetchone()
        budget = self._budget(person,50)
        self.db.execute('UPDATE settlement_economy SET treasury=1000 WHERE settlement=?',(site,))
        initial = 1050
        for year in range(1,100):
            loan_ledger._issue_loans(self.db,year,42)
            contract = self.db.execute('SELECT id,principal FROM loan_contracts WHERE borrower=?',(person,)).fetchone()
            if contract:
                break
        self.assertIsNotNone(contract)
        loan,principal=contract
        self.assertEqual(self.db.execute('SELECT amount,budget FROM loan_disbursements WHERE loan=?',(loan,)).fetchone(),(principal,budget))
        self.assertEqual(person_cash.balance(self.db,person),50+principal)
        def total():
            return person_cash.balance(self.db,person)+self.db.execute('SELECT treasury FROM settlement_economy WHERE settlement=?',(site,)).fetchone()[0]
        self.assertEqual(total(),initial)
        loan_ledger._service_loans(self.db,year+1)
        loan_ledger._service_loans(self.db,year+1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM loan_payments WHERE loan=?',(loan,)).fetchone()[0],1)
        self.assertEqual(total(),initial)

    def test_escrow_cannot_consume_auction_reserved_stock(self):
        person,site = self.db.execute('SELECT id,home FROM people WHERE birth<=-18 ORDER BY id LIMIT 1').fetchone()
        self._budget(person,100)
        lot = self.db.execute('''INSERT INTO material_lots(origin_site,current_site,material,renewable,grade,created_year,
            initial_qty,remaining_qty,lineage_digest,status) VALUES(?,?,'ore',0,40,0,5,5,'custody-regression','available')''',(site,site)).lastrowid
        auction = self.db.execute('''INSERT INTO auction_escrow_lots(settlement,item_kind,item_ref,opened_year,closes_year,
            true_value,appraised_value,reserve_price,lot_digest,status) VALUES(?,'material_lot',?,0,1,8,8,6,'custody-regression','open')''',(site,lot)).lastrowid
        self.assertTrue(person_cash.debit(self.db,person,10))
        escrow = self.db.execute('''INSERT INTO trade_escrow_orders(settlement,buyer,good_kind,qty_ordered,unit_price,escrow_locked,
            created_year,expires_year,status) VALUES(?,?,'ore',5,2,10,0,100,'open')''',(site,person)).lastrowid
        for year in range(1,6):
            guild_escrow._settle_orders(self.db,year,42)
        self.assertEqual(self.db.execute('SELECT qty_filled FROM trade_escrow_orders WHERE id=?',(escrow,)).fetchone()[0],0)
        self.db.execute("UPDATE auction_escrow_lots SET status='unsold' WHERE id=?",(auction,))
        start=self.db.execute('SELECT treasury FROM settlement_economy WHERE settlement=?',(site,)).fetchone()[0]
        for year in range(6,100):
            guild_escrow._settle_orders(self.db,year,42)
            if self.db.execute('SELECT qty_filled FROM trade_escrow_orders WHERE id=?',(escrow,)).fetchone()[0]==5:
                break
        self.assertEqual(self.db.execute('SELECT qty_filled,payout_released,status FROM trade_escrow_orders WHERE id=?',(escrow,)).fetchone(),(5,10,'filled'))
        self.assertEqual(self.db.execute('SELECT remaining_qty,consumed_qty FROM material_lots WHERE id=?',(lot,)).fetchone(),(0,5))
        self.assertEqual(self.db.execute('SELECT treasury FROM settlement_economy WHERE settlement=?',(site,)).fetchone()[0],start+10)

    def test_budget_income_uses_existing_household_cash(self):
        first,second = [r[0] for r in self.db.execute('SELECT id FROM people WHERE birth<=-18 ORDER BY id LIMIT 2')]
        site = self.db.execute('SELECT home FROM people WHERE id=?',(first,)).fetchone()[0]
        self.db.execute('INSERT INTO households(home,founder,partner,steward,founded,savings) VALUES(?,?,?,?,0,70)',(site,first,second,first))
        def total():
            return self.db.execute('''SELECT (SELECT coalesce(sum(savings),0) FROM households)+
                (SELECT coalesce(sum(savings),0) FROM household_budgets)+
                (SELECT coalesce(sum(amount),0) FROM personal_savings)+
                (SELECT coalesce(sum(treasury),0) FROM settlement_economy)+
                (SELECT coalesce(sum(fund),0) FROM charity_halls)''').fetchone()[0]
        initial=total()
        household_ledgers.step_budgets(self.db,1,42)
        self.assertEqual(total(),initial)
        self.assertGreater(self.db.execute('SELECT income FROM household_budgets WHERE head_person=?',(first,)).fetchone()[0],0)
        household_ledgers.step_budgets(self.db,1,42)
        self.assertEqual(total(),initial)

    def test_will_and_probate_credit_real_heir_without_budget(self):
        parent,heir=[r[0] for r in self.db.execute('SELECT id FROM people ORDER BY id LIMIT 2')]
        site=self.db.execute('SELECT home FROM people WHERE id=?',(parent,)).fetchone()[0]
        self._budget(parent,20)
        self.db.execute('UPDATE people SET death=0 WHERE id=?',(parent,))
        self.db.execute('UPDATE people SET mother=? WHERE id=?',(parent,heir))
        self.db.execute('''INSERT INTO legacy_wills(testator,beneficiary,settlement,will_kind,registered_year,amount_allocated,status)
            VALUES(?,?,?,'bequest',0,8,'registered')''',(parent,heir,site))
        legacy_wills._execute_wills(self.db,1)
        self.assertEqual(person_cash.balance(self.db,heir),8)
        estate_settlement.step_probate(self.db,1)
        self.assertEqual(person_cash.balance(self.db,heir),20)
        self.assertEqual(person_cash.balance(self.db,parent),0)
        estate_settlement.step_probate(self.db,2)
        self.assertEqual(person_cash.balance(self.db,heir),20)
        self.assertTrue(person_cash.credit(self.db,parent,6,year=3,source='regression late escrow refund'))
        self.assertEqual(person_cash.balance(self.db,parent),0)
        self.assertEqual(person_cash.balance(self.db,heir),26)
        self.assertEqual(self.db.execute('SELECT amount FROM estate_supplemental_receipts').fetchall(),[(6,)])
        estate_settlement.step_probate(self.db,3)
        self.assertEqual(person_cash.balance(self.db,heir),26)

    def test_defaulted_loan_is_collected_from_combined_estate_before_will(self):
        borrower,heir=[r[0] for r in self.db.execute('SELECT id FROM people ORDER BY id LIMIT 2')]
        site=self.db.execute('SELECT home FROM people WHERE id=?',(borrower,)).fetchone()[0]
        self._budget(borrower,5)
        self.db.execute('INSERT INTO personal_savings VALUES(?,15)',(borrower,))
        self.db.execute('UPDATE people SET death=0 WHERE id=?',(borrower,))
        self.db.execute('UPDATE people SET mother=? WHERE id=?',(borrower,heir))
        loan=self.db.execute("""INSERT INTO loan_contracts(settlement,borrower,issued_year,maturity_year,
            principal,interest_bps,balance_due,status) VALUES(?,?,0,1,12,0,12,'defaulted')""",(site,borrower)).lastrowid
        self.db.execute("""INSERT INTO legacy_wills(testator,beneficiary,settlement,will_kind,registered_year,amount_allocated,status)
            VALUES(?,?,?,'bequest',0,4,'registered')""",(borrower,heir,site))
        treasury=self.db.execute('SELECT treasury FROM settlement_economy WHERE settlement=?',(site,)).fetchone()[0]
        loan_ledger.settle_deceased_loans(self.db,2)
        loan_ledger.settle_deceased_loans(self.db,2)
        self.assertEqual(self.db.execute('SELECT balance_due,paid_total,status FROM loan_contracts WHERE id=?',(loan,)).fetchone(),(0,12,'repaid'))
        self.assertEqual(self.db.execute('SELECT count(*) FROM loan_payments WHERE loan=?',(loan,)).fetchone()[0],1)
        self.assertEqual(self.db.execute('SELECT treasury FROM settlement_economy WHERE settlement=?',(site,)).fetchone()[0],treasury+12)
        self.assertEqual(person_cash.estate_balance(self.db,borrower),8)
        legacy_wills._execute_wills(self.db,2)
        estate_settlement.step_probate(self.db,2)
        self.assertEqual(person_cash.balance(self.db,heir),8)
        self.assertEqual(person_cash.estate_balance(self.db,borrower),0)

    def test_birth_candidates_require_living_local_healthy_active_partners(self):
        mother=self.db.execute('SELECT id FROM people WHERE sex=0 ORDER BY id LIMIT 1').fetchone()[0]
        father=self.db.execute('SELECT id FROM people WHERE sex=1 ORDER BY id LIMIT 1').fetchone()[0]
        self.db.execute('UPDATE people SET birth=-25,home=1 WHERE id IN (?,?)',(mother,father))
        self.db.execute('UPDATE settlements SET shortage=0,capacity=300 WHERE id=1')
        household=self.db.execute('INSERT INTO households(home,founder,partner,steward,founded,savings) VALUES(1,?,?,?,0,30)',
                                  (mother,father,mother)).lastrowid
        self.db.executemany("INSERT INTO household_members VALUES(?,?,'partner',0,NULL)",[(household,mother),(household,father)])
        households.pair_parents(self.db,1,42)
        self.assertEqual(self.db.execute('SELECT mother,father FROM parents').fetchall(),[(mother,father)])
        self.db.execute("INSERT INTO illness_episodes(person,origin,illness,began) VALUES(?,1,'winter ague',1)",(mother,))
        households.pair_parents(self.db,1,42)
        self.assertEqual(self.db.execute('SELECT * FROM parents').fetchall(),[])
        self.db.execute('UPDATE illness_episodes SET resolved=1 WHERE person=?',(mother,))
        self.db.execute('UPDATE household_members SET departed=1 WHERE household=? AND person=?',(household,father))
        households.pair_parents(self.db,1,42)
        self.assertEqual(self.db.execute('SELECT * FROM parents').fetchall(),[])

    def test_private_material_inheritance_and_resale_preserve_stock_and_cash(self):
        owner,heir,buyer,partner=[r[0] for r in self.db.execute('SELECT id FROM people ORDER BY id LIMIT 4')]
        self.db.execute('UPDATE people SET birth=-25,home=1 WHERE id IN (?,?,?,?)',(owner,heir,buyer,partner))
        self.db.execute('UPDATE people SET birth=-60,death=0 WHERE id=?',(owner,))
        self.db.execute('UPDATE people SET mother=? WHERE id=?',(owner,heir))
        lot=self.db.execute("""INSERT INTO material_lots(origin_site,current_site,material,renewable,grade,created_year,
            initial_qty,remaining_qty,lineage_digest,status) VALUES(1,1,'ore',0,50,0,5,5,'private-regression','available')""").lastrowid
        prior=self.db.execute("""INSERT INTO auction_escrow_lots(settlement,item_kind,item_ref,opened_year,closes_year,true_value,
            appraised_value,reserve_price,winner_person,hammer_price,lot_digest,status)
            VALUES(1,'material_lot',?,0,1,12,12,8,?,10,'private-regression-initial','sold')""",(lot,owner)).lastrowid
        self.db.execute('INSERT INTO auction_material_custody VALUES(?,?,?,0,NULL)',(prior,lot,owner))
        auction_clearing.settle_private_titles(self.db,1)
        auction_clearing.settle_private_titles(self.db,1)
        self.assertEqual(self.db.execute('SELECT owner_person FROM current_private_material_owners WHERE material_lot=?',(lot,)).fetchone(),(heir,))
        self.assertEqual(self.db.execute('SELECT owner_person FROM auction_material_custody WHERE auction=?',(prior,)).fetchone(),(owner,))
        self.assertIsNone(self.db.execute('SELECT id FROM available_material_lots WHERE id=?',(lot,)).fetchone())
        self.assertIsNone(auction_clearing.list_private_material(self.db,1,1,prior,owner,12,8))
        auction=auction_clearing.list_private_material(self.db,1,1,prior,heir,12,8)
        self.assertIsNotNone(auction)
        group=self.db.execute('INSERT INTO households(home,founder,partner,steward,founded,savings) VALUES(1,?,?,?,1,20)',(buyer,partner,buyer)).lastrowid
        self.db.executemany("INSERT INTO household_members VALUES(?,?,'partner',1,NULL)",[(group,buyer),(group,partner)])
        bid=self.db.execute("INSERT INTO auction_escrow_bids(lot,bidder,year,amount,escrow_state) VALUES(?,?,1,10,'held')",(auction,buyer)).lastrowid
        self.db.execute('UPDATE households SET savings=savings-10 WHERE id=?',(group,))
        self.db.execute('INSERT INTO auction_bid_funds(bid,household,held_amount) VALUES(?,?,10)',(bid,group))
        treasury=self.db.execute('SELECT treasury FROM settlement_economy WHERE settlement=1').fetchone()[0]
        auction_clearing._settle_due_lots(self.db,2)
        self.assertEqual(person_cash.balance(self.db,heir),10)
        self.assertEqual(self.db.execute('SELECT treasury FROM settlement_economy WHERE settlement=1').fetchone()[0],treasury)
        self.assertEqual(self.db.execute('SELECT owner_person FROM current_private_material_owners WHERE material_lot=?',(lot,)).fetchone(),(buyer,))
        self.assertEqual(self.db.execute('SELECT remaining_qty FROM material_lots WHERE id=?',(lot,)).fetchone(),(5,))
        self.assertEqual(self.db.execute('SELECT released_year FROM auction_material_custody WHERE auction=?',(prior,)).fetchone(),(2,))

    def test_reserved_perishable_lot_expires_changed_sell_order_once(self):
        lot=self.db.execute("""INSERT INTO material_lots(origin_site,current_site,material,renewable,grade,created_year,
            initial_qty,remaining_qty,lineage_digest,status) VALUES(1,1,'herb',1,50,0,10,10,'decay-regression','available')""").lastrowid
        order=market_clearing._place_order(self.db,0,1,'herb','sell',10,3,0)
        self.assertIsNotNone(order)
        seed=next(s for s in range(1000) if rng_for(s,'material-storage-decay',lot,1).randrange(100)<24)
        material_provenance.settle_storage_decay(self.db,1,seed)
        material_provenance.settle_storage_decay(self.db,1,seed)
        self.assertEqual(self.db.execute('SELECT remaining_qty,spoiled_qty FROM material_lots WHERE id=?',(lot,)).fetchone(),(9,1))
        self.assertEqual(self.db.execute('SELECT status FROM market_orders WHERE id=?',(order,)).fetchone(),('expired',))
        self.assertEqual(self.db.execute('SELECT before_qty,spoiled_qty,after_qty,custody_kind FROM material_storage_decay_periods WHERE lot=?',(lot,)).fetchone(),(10,1,9,'market'))
        self.assertEqual(self.db.execute('SELECT remaining_qty FROM available_material_lots WHERE id=?',(lot,)).fetchone(),(9,))

    def test_delayed_freight_spoilage_is_not_charged_twice_on_arrival(self):
        self.db.execute("INSERT INTO settlements VALUES(2,'Second',1,0,'forest',90,45,100,50,0,0,0)")
        lot=self.db.execute("""INSERT INTO material_lots(origin_site,current_site,material,renewable,grade,created_year,
            initial_qty,remaining_qty,lineage_digest,status) VALUES(1,1,'herb',1,50,0,10,10,'delay-regression','available')""").lastrowid
        manifest=self.db.execute("""INSERT INTO freight_manifests(origin_site,dest_site,material_lot,cargo_kind,quantity,
            dispatched_year,eta_year,carrier_kind,manifest_digest,status) VALUES(1,2,?,'herb',10,0,1,'cart','delay-regression','in_transit')""",(lot,)).lastrowid
        self.db.execute('INSERT INTO freight_lot_holds(manifest,lot,origin_site,held_qty,held_year) VALUES(?,?,1,10,0)',(manifest,lot))
        with patch.object(freight_network,'_assess_transit',return_value=freight_network.TransitAssessment(1,2,False,'delay')):
            freight_network._settle_open_manifests(self.db,1,42)
        self.assertEqual(self.db.execute('SELECT remaining_qty,spoiled_qty FROM material_lots WHERE id=?',(lot,)).fetchone(),(8,2))
        with patch.object(freight_network,'_assess_transit',return_value=freight_network.TransitAssessment(0,1,False,'arrival')):
            freight_network._settle_open_manifests(self.db,2,42)
        self.assertEqual(self.db.execute('SELECT current_site,remaining_qty,spoiled_qty FROM material_lots WHERE id=?',(lot,)).fetchone(),(2,7,3))
        self.assertEqual(self.db.execute('SELECT delivered_qty,spoiled_qty,status FROM freight_manifests WHERE id=?',(manifest,)).fetchone(),(7,3,'partial_loss'))

    def test_material_supply_comes_from_one_actual_producer_period(self):
        self.db.execute("UPDATE settlement_economy SET treasury=1000 WHERE settlement=1")
        fixtures=(
            ('herb_gardens',"INSERT INTO herb_gardens(settlement,variety,planted_year,plots,fertility,status) VALUES(1,'ginseng',0,4,90,'thriving')",herb_gardens.step_gardens),
            ('timber_yards',"INSERT INTO timber_yards(settlement,opened_year,timber_kind,grove_reserve,status) VALUES(1,0,'cedar',2,'active')",timber_yards.step_yards),
            ('quarry_sites',"INSERT INTO quarry_sites(settlement,opened_year,stone_kind,reserve,status) VALUES(1,0,'granite',1,'active')",quarry_sites.step_quarries),
            ('mineral_veins',"INSERT INTO mineral_veins(settlement,mineral,richness,reserve,discovered_year,status) VALUES(1,'iron',90,4,0,'active')",mineral_veins.step_veins),
            ('paper_mills',"INSERT INTO paper_mills(settlement,kind,opened_year,status) VALUES(1,'bamboo_paper',0,'active')",paper_mills.step_mills),
            ('silk_looms',"INSERT INTO silk_looms(settlement,opened_year,weave,status) VALUES(1,0,'plain_silk','active')",silk_looms.step_looms),
        )
        original_ore=self.db.execute('SELECT ore FROM settlement_economy WHERE settlement=1').fetchone()[0]
        outputs={}
        for table,insert,advance in fixtures:
            source=self.db.execute(insert).lastrowid
            advance(self.db,1,42)
            outputs[table]=self.db.execute('''SELECT gross_qty,lot_qty,aggregate_qty,other_qty,lot
                 FROM material_source_outputs WHERE source_table=? AND source_id=? AND year=1''',(table,source)).fetchone()
            self.assertIsNotNone(outputs[table])
            before=self.db.execute(f'SELECT * FROM {table} WHERE id=?',(source,)).fetchone()
            advance(self.db,1,42)
            self.assertEqual(self.db.execute(f'SELECT * FROM {table} WHERE id=?',(source,)).fetchone(),before)
        self.assertEqual(outputs['timber_yards'][:4],(2,2,0,0))
        self.assertEqual(outputs['quarry_sites'][:4],(1,1,0,0))
        self.assertEqual(outputs['mineral_veins'][:4],(2,1,1,0))
        self.assertEqual(outputs['silk_looms'][:4],(1,1,0,0))
        for table,allocation in outputs.items():
            gross,physical,aggregate,other,lot=allocation
            self.assertEqual(gross,physical+aggregate+other)
            if lot:
                self.assertEqual(self.db.execute('SELECT initial_qty,remaining_qty FROM material_lots WHERE id=?',(lot,)).fetchone(),(physical,physical))
        # There may be additional discovered veins, but every aggregate unit
        # must have exactly one producer allocation rather than a duplicate lot.
        added=self.db.execute("SELECT sum(aggregate_qty) FROM material_source_outputs WHERE source_table='mineral_veins' AND settlement=1").fetchone()[0]
        self.assertEqual(self.db.execute('SELECT ore FROM settlement_economy WHERE settlement=1').fetchone()[0],original_ore+added)
        stock=self.db.execute('SELECT id,remaining_qty,current_site FROM material_lots ORDER BY id').fetchall()
        material_provenance.step_provenance(self.db,1,42)
        self.assertEqual(self.db.execute('SELECT id,remaining_qty,current_site FROM material_lots ORDER BY id').fetchall(),stock)
        for name in ('material source output allocation','quarry output reconciliation'):
            check=next(c for c in audit.CHECKS if c.name==name)
            self.assertEqual(self.db.execute(check.query).fetchall(),[])

    def test_reopen_old_feature_snapshot_preserves_existing_records(self):
        self.world.step()
        before=self.db.execute('SELECT id,name,birth,root,home FROM people ORDER BY id').fetchall()
        with tempfile.TemporaryDirectory(prefix='mandate-migration-') as directory:
            path=Path(directory)/'disposable.db'
            self.db.commit()
            with closing(sqlite3.connect(path)) as copy:
                self.db.backup(copy)
                with copy:
                    copy.execute('DROP TABLE loan_disbursements')
                    copy.execute('DROP TABLE root_observation_access')
                    copy.execute('DROP TABLE technique_practice_calculations')
                    copy.execute('DROP VIEW available_material_lots')
                    copy.execute('DROP TABLE market_sell_lots')
                    copy.execute(material_provenance.AVAILABILITY_SCHEMA)
                    copy.execute('DROP TABLE individual_wage_periods')
                    copy.execute('DROP TABLE estate_supplemental_distributions')
                    copy.execute('DROP TABLE estate_supplemental_receipts')
                    copy.execute('DROP VIEW current_private_material_owners')
                    copy.execute('DROP TABLE auction_material_listings')
                    copy.execute('DROP TABLE auction_material_title_events')
                    copy.execute('DROP TABLE material_storage_decay_periods')
                    copy.execute('DROP TABLE material_source_outputs')
                    copy.execute('DROP TABLE market_delivery_contracts')
                    copy.execute('DROP TABLE logistics_manifest_links')
                    copy.execute('DROP TABLE habitat_disturbance_inputs')
                    copy.execute('DROP TABLE spatial_freight_manifest_links')
                    copy.execute('DROP TABLE spatial_corridor_periods')
                    copy.execute('DROP INDEX material_event_period')
                    copy.execute('DROP INDEX market_transaction_period')
                    for key in ('funded_loan_disbursements_v1','worker_root_observation_access_v1',
                                'technique_practice_calculation_evidence_v1','market_sell_custody_v1',
                                'unpartnered_wage_accounting_v1','estate_supplemental_receipts_v1',
                                'private_material_title_history_v1','material_storage_decay_v1','material_source_outputs_v1',
                                'market_freight_delivery_v1','relay_manifest_projection_v1','habitat_disturbance_inputs_v1',
                                'spatial_manifest_capacity_v1','material_flow_period_indexes_v1'):
                        copy.execute('DELETE FROM meta WHERE key=?',(key,))
            with closing(World(path)) as upgraded:
                self.assertEqual(upgraded.year,1)
                self.assertEqual(upgraded.db.execute('SELECT id,name,birth,root,home FROM people ORDER BY id').fetchall(),before)
                self.assertEqual(upgraded.pending_features(),[])
                self.assertEqual(upgraded.db.execute('PRAGMA integrity_check').fetchall(),[('ok',)])
                self.assertEqual(upgraded.db.execute('PRAGMA foreign_key_check').fetchall(),[])
                upgraded.step()
                self.assertEqual(upgraded.year,2)

    def test_batched_service_capacity_matches_scalar_and_actual_claim(self):
        self.world.step()
        people=[r[0] for r in self.db.execute('SELECT person FROM economic_labor_periods WHERE year=1 ORDER BY person LIMIT 12')]
        self.assertTrue(people)
        scalar={person:labor_capacity.whole_capacity(self.db,1,'person',person,'regression-scalar',days*4)
                for person,days in self.db.execute('SELECT person,available_days FROM economic_labor_periods WHERE year=1') if person in people}
        slots=labor_capacity.service_slots(self.db,1,people,'regression-batch',4)
        self.assertEqual({p:v for p,v in self.db.execute("SELECT owner,units FROM economic_capacity_history WHERE activity='regression-batch'")},scalar)
        self.assertEqual(slots,labor_capacity.service_slots(self.db,1,people,'regression-batch',4))
        if slots:
            person=slots[0]
            prior=slots.count(person)
            labor_capacity.record_service(self.db,1,person,'regression-batch','regression',1)
            self.assertLess(labor_capacity.service_slots(self.db,1,people,'regression-batch',4).count(person),prior)

    def test_unpartnered_worker_has_documented_income(self):
        self.world.step()
        rows=self.db.execute('SELECT person,earned,subsistence,tax,saved FROM individual_wage_periods WHERE year=1').fetchall()
        self.assertTrue(rows)
        self.assertTrue(all(earned==subsistence+tax+saved for _,earned,subsistence,tax,saved in rows))
        check=next(c for c in audit.CHECKS if c.name=='individual wage source accounting')
        self.assertEqual(self.db.execute(check.query).fetchall(),[])


if __name__=='__main__':
    unittest.main()
