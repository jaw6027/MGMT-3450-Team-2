"""Integration checks use disposable data; checked-in customer records are read-only."""
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries

from run_sample_sale import apply, ROOT, SCENARIO, SHEETS


class SampleSaleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='saif-sale-test-')
        cls.root = Path(cls.temp.name)
        for name in ('build_database.py', 'prepare_qualification.py', 'extend_sales_pipeline.py'):
            shutil.copy2(ROOT / name, cls.root / name)
            subprocess.run([sys.executable, str(cls.root / name)], cwd=cls.root,
                           check=True, capture_output=True, text=True)
        cls.before = sqlite3.connect(cls.root / 'saif_customer_management.sqlite')
        cls.originals = {t: cls.before.execute(f'SELECT * FROM {t} ORDER BY company_id').fetchall()
                         for t in ('companies', 'qualification', 'sales_pipeline')}
        cls.before.close()
        assert apply(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        with sqlite3.connect(self.root / 'saif_customer_management.sqlite') as source:
            source.backup(self.db)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')

    def tearDown(self):
        self.db.close()

    def test_complete_linked_sale_and_economics(self):
        d = self.db
        row = d.execute('SELECT * FROM sales_funnel_summary').fetchone()
        self.assertEqual(row['company_name'], 'TOTAL CHAOS Fabrication')
        self.assertEqual((row['stage'], row['status'], row['conversion_status']),
                         ('Trial order', 'Won', 'Trial booked'))
        self.assertEqual((row['expected_revenue'], row['booked_order_value'], row['next_follow_up']),
                         (6250, 6250, '2026-12-07'))
        quote = d.execute('SELECT * FROM quote_economics').fetchone()
        self.assertEqual(quote['quantity'] * quote['unit_price'], 6250)
        self.assertAlmostEqual(quote['estimated_gross_margin'], .32)
        self.assertLessEqual(quote['sent_date'], quote['decision_date'])
        self.assertLessEqual(quote['decision_date'], quote['valid_until'])
        order = d.execute('SELECT * FROM order_performance').fetchone()
        self.assertEqual(order['order_reference'], 'SIM-SO-001')
        self.assertIsNone(order['actual_ship_date'])
        self.assertIsNone(order['actual_total_cost'])
        self.assertIsNone(order['shipped_on_time'])
        stages = [r[0] for r in d.execute('SELECT stage FROM sales_stage_history ORDER BY event_id')]
        self.assertEqual(stages, ['Prospect', 'Qualified buyer', 'Drawing/RFQ received',
                                  'Quote submitted', 'Trial order', 'Follow-up'])
        self.assertEqual(d.execute("SELECT count(*) FROM follow_ups WHERE status='Open'").fetchone()[0], 2)
        self.assertEqual(d.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        self.assertFalse(d.execute('PRAGMA foreign_key_check').fetchall())

    def test_preserves_other_44_and_factual_verification(self):
        for table, original in self.originals.items():
            width = len(original[0])
            now = [tuple(r)[:width] for r in self.db.execute(
                f'SELECT * FROM {table} WHERE company_id<>1 ORDER BY company_id')]
            self.assertEqual(now, [r for r in original if r[0] != 1])
        self.assertEqual(self.db.execute('SELECT count(*) FROM companies').fetchone()[0], 45)
        company = self.db.execute('SELECT * FROM companies WHERE company_id=1').fetchone()
        self.assertEqual(company['verification_status'], 'Unverified')
        pipeline = self.db.execute('SELECT * FROM sales_pipeline WHERE company_id=1').fetchone()
        for flag in ('buyer_verified', 'cnc_outsourcing_confirmed', 'capability_fit_confirmed'):
            self.assertEqual(pipeline[flag], 0)
        baseline = json.loads(self.db.execute('SELECT value FROM metadata WHERE key=?', (SCENARIO,)).fetchone()[0])
        self.assertEqual(baseline['baseline']['companies']['lifecycle_status'], 'Prospect')
        self.assertEqual(baseline['baseline']['sales_pipeline']['stage'], 'Prospect')

    def test_no_simulated_sales_in_real_totals(self):
        for table in ('opportunities', 'rfqs', 'quotes', 'orders', 'interactions', 'follow_ups', 'sales_stage_history'):
            self.assertEqual(self.db.execute(f'SELECT count(*) FROM {table} WHERE is_simulated=0').fetchone()[0], 0)
            self.assertGreater(self.db.execute(f'SELECT count(*) FROM {table} WHERE is_simulated=1').fetchone()[0], 0)

    def reject(self, sql):
        self.db.execute('SAVEPOINT invalid_change')
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(sql)
        self.db.execute('ROLLBACK TO invalid_change')
        self.db.execute('RELEASE invalid_change')

    def test_rejects_invalid_dates_references_and_prices(self):
        for sql in (
            "UPDATE rfqs SET rfq_reference=''",
            "UPDATE rfqs SET due_date='2026-12-01'",
            "UPDATE quotes SET valid_until=NULL",
            "UPDATE quotes SET valid_until='2026-12-01'",
            "UPDATE quotes SET decision_date='2026-12-11'",
            "UPDATE quotes SET unit_price=10",
            "UPDATE orders SET order_reference=NULL",
            "UPDATE orders SET promised_ship_date='2026-12-03'",
            "UPDATE orders SET actual_ship_date='2026-12-03'",
            "UPDATE orders SET revenue=1",
            "UPDATE orders SET quote_id=999",
        ):
            with self.subTest(sql=sql):
                self.reject(sql)

    def test_rejects_real_and_simulated_record_mixing(self):
        for sql in (
            'UPDATE opportunities SET is_simulated=0',
            'UPDATE rfqs SET is_simulated=0',
            'UPDATE quotes SET is_simulated=0',
            'UPDATE orders SET is_simulated=0',
            'UPDATE follow_ups SET is_simulated=0',
            'UPDATE interactions SET company_id=2',
            "INSERT INTO quality_results(order_id,inspected_date,units_inspected,units_rejected,units_reworked) VALUES(1,'2027-01-05',500,0,0)",
        ):
            with self.subTest(sql=sql):
                self.reject(sql)

    def assert_workbook_matches(self, root):
        with sqlite3.connect(root / 'saif_customer_management.sqlite') as db:
            db.row_factory = sqlite3.Row
            wb = load_workbook(root / 'saif_customer_management.xlsx')
            for table, name in SHEETS.items():
                ws = wb[name]
                headers = [c.value for c in ws[1]]
                for number, record in enumerate(db.execute(f'SELECT * FROM {table} ORDER BY 1'), 2):
                    for key in record.keys():
                        self.assertEqual(ws.cell(number, headers.index(key)+1).value, record[key], (name, number, key))
                for excel_table in ws.tables.values():
                    _, _, maxcol, maxrow = range_boundaries(excel_table.ref)
                    self.assertEqual(len(excel_table.tableColumns), maxcol)
                    self.assertEqual([c.name for c in excel_table.tableColumns], headers)
                    self.assertGreaterEqual(maxrow, ws.max_row)
            self.assertTrue(wb['Quotes']['P2'].value.startswith('='))
            self.assertTrue(wb['Orders']['O2'].value.startswith('='))
            self.assertTrue(wb['Orders']['P2'].value.startswith('='))
            for row in range(2, 12):
                self.assertIn('is_simulated', wb['Dashboard'].cell(row, 2).value)
            self.assertTrue(wb.calculation.fullCalcOnLoad)
            wb.close()

    def test_workbook_database_parity_and_table_definitions(self):
        self.assert_workbook_matches(self.root)
        self.assert_workbook_matches(ROOT)

    def test_repeat_run_preserves_files(self):
        paths = [self.root / ('saif_customer_management.'+extension) for extension in ('sqlite', 'xlsx')]
        before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
        self.assertFalse(apply(self.root))
        self.assertEqual(before, [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths])


if __name__ == '__main__':
    unittest.main()
