"""Exercise fulfillment, payment exceptions and Excel parity on disposable copies."""
import hashlib
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries

from complete_sample_sale import apply, ROOT, TABLES
from run_sample_sale import apply as start_sale


class CloseoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='saif-closeout-test-')
        cls.root = Path(cls.temp.name)
        for name in ('build_database.py','prepare_qualification.py','extend_sales_pipeline.py'):
            shutil.copy2(ROOT/name,cls.root/name)
            subprocess.run([sys.executable,str(cls.root/name)],cwd=cls.root,check=True,capture_output=True)
        start_sale(cls.root)
        with sqlite3.connect(cls.root/'saif_customer_management.sqlite') as d:
            cls.originals={t:d.execute(f'SELECT * FROM {t} WHERE company_id<>1 ORDER BY 1').fetchall()
                           for t in ('companies','qualification','sales_pipeline')}
        cls.before=cls.root/'before'
        cls.before.mkdir()
        for ext in ('sqlite','xlsx'):
            shutil.copy2(cls.root/f'saif_customer_management.{ext}',cls.before)
        assert apply(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        with sqlite3.connect(self.root/'saif_customer_management.sqlite') as source:
            source.backup(self.db)
        self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')

    def tearDown(self):
        self.db.close()

    def test_final_fulfillment_finance_and_profit(self):
        r=self.db.execute('SELECT * FROM order_closeout').fetchone()
        expected={'ordered_quantity':500,'shipped_quantity':500,'delivered_quantity':500,
                  'remaining_to_ship':0,'remaining_to_deliver':0,'invoiced':6250,'collected':6250,
                  'outstanding':0,'estimated_cost':4250,'actual_cost':4650,'estimated_profit':2000,
                  'actual_profit':1600,'cost_overrun':400,'actual_margin':.256,
                  'fulfillment_status':'Delivered','payment_status':'Paid',
                  'shipped_on_time':0,'delivered_on_time':0,'is_simulated':1}
        for key,value in expected.items():
            self.assertEqual(r[key],value,key)
        order=self.db.execute('SELECT * FROM order_performance').fetchone()
        self.assertEqual(order['actual_ship_date'],'2027-01-07')
        self.assertEqual(order['promised_ship_date'],'2027-01-05')
        self.assertEqual(order['actual_total_cost'],4650)
        self.assertAlmostEqual(order['actual_gross_margin'],.256)
        self.assertEqual(order['shipped_on_time'],0)
        self.assertEqual(self.db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
        self.assertFalse(self.db.execute('PRAGMA foreign_key_check').fetchall())

    def test_partial_shipment_does_not_complete_order(self):
        self.db.execute('DELETE FROM payments WHERE invoice_id=2')
        self.db.execute('DELETE FROM invoices WHERE shipment_id=2')
        self.db.execute('DELETE FROM shipments WHERE shipment_id=2')
        r=self.db.execute('SELECT * FROM order_closeout').fetchone()
        self.assertEqual((r['shipped_quantity'],r['remaining_to_ship'],r['delivered_quantity']),(300,200,300))
        self.assertEqual(r['fulfillment_status'],'Partially shipped')
        self.assertEqual(r['payment_status'],'Partial billing paid')
        self.assertIsNone(r['shipped_on_time'])
        self.assertIsNone(r['delivered_on_time'])
        order=self.db.execute('SELECT status,actual_ship_date FROM orders').fetchone()
        self.assertEqual(tuple(order),('In production',None))
        self.reject("UPDATE orders SET status='Shipped',actual_ship_date='2027-01-04'")

    def test_partial_and_late_payments(self):
        self.assertEqual([tuple(r) for r in self.db.execute('SELECT invoice_reference,days_late FROM invoice_balances ORDER BY 1')],
                         [('SIM-INV-001',0),('SIM-INV-002',4)])
        self.db.execute('DELETE FROM payments WHERE invoice_id=2')
        r=self.db.execute('SELECT * FROM order_closeout').fetchone()
        self.assertEqual((r['outstanding'],r['payment_status']),(2500,'Unpaid balance'))
        self.db.execute("INSERT INTO payments(invoice_id,payment_reference,received_on,currency,amount_cents,notes,is_simulated) VALUES(2,'SIM-PARTIAL-TEST','2027-02-07','USD',100000,'SIMULATED',1)")
        r=self.db.execute('SELECT * FROM invoice_balances WHERE invoice_id=2').fetchone()
        self.assertEqual(r['balance_cents'],150000)
        self.assertIsNone(r['paid_on'])
        self.assertIsNone(r['days_late'])
        self.db.execute("INSERT INTO payments(invoice_id,payment_reference,received_on,currency,amount_cents,notes,is_simulated) VALUES(2,'SIM-FINAL-TEST','2027-02-10','USD',150000,'SIMULATED',1)")
        self.assertEqual(self.db.execute('SELECT days_late FROM invoice_balances WHERE invoice_id=2').fetchone()[0],4)

    def reject(self,sql):
        self.db.execute('SAVEPOINT invalid')
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(sql)
        self.db.execute('ROLLBACK TO invalid')
        self.db.execute('RELEASE invalid')

    def test_rejects_overshipment_overpayment_bad_dates_and_amounts(self):
        for sql in (
            'UPDATE shipments SET quantity=301 WHERE shipment_id=1',
            'UPDATE shipments SET quantity=299 WHERE shipment_id=1',
            "INSERT INTO shipments(order_id,shipment_reference,quantity,shipped_on,notes,is_simulated) VALUES(1,'SIM-EXCESS',1,'2027-01-08','SIMULATED',1)",
            'UPDATE payments SET amount_cents=amount_cents+1 WHERE payment_id=2',
            "UPDATE payments SET received_on='2027-01-03' WHERE payment_id=1",
            "UPDATE shipments SET shipped_on='2027-02-30' WHERE shipment_id=1",
            "UPDATE shipments SET delivered_on='2027-01-01' WHERE shipment_id=1",
            "UPDATE shipments SET shipped_on='2027-01-05' WHERE shipment_id=1",
            "UPDATE invoices SET due_on='2027-01-01' WHERE invoice_id=1",
            'UPDATE invoices SET amount_cents=1 WHERE invoice_id=1',
            'UPDATE payments SET amount_cents=250000.1 WHERE payment_id=2',
            'UPDATE order_costs SET amount_cents=-1 WHERE cost_id=1',
            'UPDATE orders SET actual_total_cost=1 WHERE order_id=1',
            'UPDATE orders SET quantity=501,revenue=6262.5 WHERE order_id=1',
            'UPDATE shipments SET order_id=999 WHERE shipment_id=1',
        ):
            with self.subTest(sql=sql):self.reject(sql)

    def test_rejects_mixed_simulation_and_currency(self):
        for table in ('shipments','invoices','payments','order_costs','fulfillment_events'):
            self.reject(f'UPDATE {table} SET is_simulated=0')
        for table in ('invoices','payments','order_costs'):
            self.reject(f"UPDATE {table} SET currency='EUR'")
        for table in ('shipments','invoices','payments','order_costs','fulfillment_events','quality_results'):
            self.assertEqual(self.db.execute(f'SELECT count(*) FROM {table} WHERE is_simulated=0').fetchone()[0],0)

    def test_cost_ledger_updates_existing_order_total(self):
        self.db.execute('UPDATE order_costs SET amount_cents=amount_cents+100 WHERE cost_id=1')
        self.assertEqual(self.db.execute('SELECT actual_total_cost FROM orders').fetchone()[0],4651)
        self.assertEqual(self.db.execute('SELECT actual_profit FROM order_closeout').fetchone()[0],1599)
        self.db.execute('DELETE FROM order_costs WHERE cost_id=1')
        self.assertEqual(self.db.execute('SELECT actual_total_cost FROM orders').fetchone()[0],3350)

    def test_other_companies_and_followups_preserved(self):
        for table,rows in self.originals.items():
            self.assertEqual([tuple(r) for r in self.db.execute(f'SELECT * FROM {table} WHERE company_id<>1 ORDER BY 1')],rows)
        row=self.db.execute('SELECT * FROM sales_funnel_summary').fetchone()
        self.assertEqual((row['stage'],row['conversion_status'],row['next_follow_up']),('Trial order','Trial booked','2027-02-17'))
        self.assertEqual(self.db.execute("SELECT count(*) FROM follow_ups WHERE status='Completed'").fetchone()[0],3)
        self.assertEqual(self.db.execute("SELECT count(*) FROM follow_ups WHERE status='Open'").fetchone()[0],1)
        self.assertEqual(self.db.execute('SELECT buyer_verified+cnc_outsourcing_confirmed+capability_fit_confirmed FROM sales_pipeline WHERE company_id=1').fetchone()[0],0)

    def test_workbook_parity_tables_formulas_and_snapshot_labels(self):
        for root in (self.root,ROOT):
            with sqlite3.connect(root/'saif_customer_management.sqlite') as db:
                db.row_factory=sqlite3.Row
                wb=load_workbook(root/'saif_customer_management.xlsx')
                for table,title in TABLES.items():
                    ws=wb[title];headers=[c.value for c in ws[1]]
                    records=list(db.execute(f'SELECT * FROM {table} ORDER BY 1'))
                    nonempty=[r for r in list(ws.values)[1:] if r[0] is not None]
                    self.assertEqual(len(nonempty),len(records),title)
                    for n,record in enumerate(records,2):
                        for key in record.keys():
                            self.assertEqual(ws.cell(n,headers.index(key)+1).value,record[key],(title,key,n))
                    for t in ws.tables.values():
                        self.assertEqual([c.name for c in t.tableColumns],headers)
                        self.assertEqual(range_boundaries(t.ref)[2],len(headers))
                        self.assertGreaterEqual(range_boundaries(t.ref)[3],ws.max_row)
                for cell in ('O2','P2'):
                    self.assertTrue(wb['Orders'][cell].value.startswith('='))
                self.assertIn('2027-02-10',wb['Read me']['A2'].value)
                self.assertTrue(wb.calculation.fullCalcOnLoad)
                wb.close()

    def test_repeat_run_is_noop(self):
        paths=[self.root/f'saif_customer_management.{e}' for e in ('sqlite','xlsx')]
        before=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
        self.assertFalse(apply(self.root))
        self.assertEqual(before,[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths])

    def test_refuses_to_overwrite_workbook_only_edits(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for ext in ('sqlite','xlsx'):
                shutil.copy2(self.before/f'saif_customer_management.{ext}',root)
            path=root/'saif_customer_management.xlsx'
            w=load_workbook(path);w['Companies']['X3']='User note only in Excel';w.save(path);w.close()
            db_path=root/'saif_customer_management.sqlite'
            before=hashlib.sha256(db_path.read_bytes()).hexdigest()
            with self.assertRaisesRegex(RuntimeError,'differs from SQLite'):
                apply(root)
            self.assertEqual(before,hashlib.sha256(db_path.read_bytes()).hexdigest())
            w=load_workbook(path);self.assertEqual(w['Companies']['X3'].value,'User note only in Excel');w.close()


if __name__=='__main__':
    unittest.main()
