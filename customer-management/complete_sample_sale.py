"""Extend SIM-SO-001 through fulfillment/payment; all scenario activity is fictional."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sqlite3

from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from run_sample_sale import ROOT, LABEL, SHEETS

MARKER = 'SIM-TC-001-CLOSEOUT'
AS_OF = '2027-02-10'
LEDGERS = {
    'shipments': 'Shipments', 'invoices': 'Invoices', 'payments': 'Payments',
    'order_costs': 'Order costs', 'fulfillment_events': 'Fulfillment history',
    'invoice_balances': 'Invoice balances', 'order_closeout': 'Order closeout',
}
TABLES = {**SHEETS, **LEDGERS}


def check_parity(db, wb):
    """Refuse a bulk export if someone edited only the independent Excel copy."""
    for table, title in SHEETS.items():
        columns = [r[1] for r in db.execute(f'PRAGMA table_info({table})')]
        sheet = wb[title]
        headers = [c.value for c in sheet[1]]
        rows = [tuple(sheet.cell(n, headers.index(k) + 1).value for k in columns)
                for n in range(2, sheet.max_row + 1)
                if sheet.cell(n, headers.index(columns[0]) + 1).value is not None]
        expected = [tuple(r) for r in db.execute(f'SELECT * FROM {table} ORDER BY 1')]
        if rows != expected:
            raise RuntimeError(f'{title} differs from SQLite; reconcile edits before exporting.')


def export_sheet(db, wb, table, title):
    ws = wb[title] if title in wb.sheetnames else wb.create_sheet(title)
    cursor = db.execute(f'SELECT * FROM {table} ORDER BY 1')
    columns = [c[0] for c in cursor.description]
    if ws.cell(1, 1).value is None:
        for n, key in enumerate(columns, 1):
            ws.cell(1, n, key)
    headers = [c.value for c in ws[1]]
    for rownum, record in enumerate(cursor, 2):
        for key in columns:
            ws.cell(rownum, headers.index(key) + 1).value = record[key]
        if 'is_simulated' in record.keys() and record['is_simulated']:
            for cell in ws[rownum]:
                cell.fill = PatternFill('solid', fgColor='FFF2CC')
    for cell in ws[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='365F91')
    ref = f'A1:{get_column_letter(len(headers))}{max(ws.max_row, 2)}'
    if ws.tables:
        for table_object in ws.tables.values():
            table_object.ref = ref
            table_object.autoFilter.ref = ref
    else:
        table_object = Table(displayName='Closeout' + ''.join(title.split()) + 'Table', ref=ref)
        table_object.tableStyleInfo = TableStyleInfo(name='TableStyleMedium2', showRowStripes=True)
        ws.add_table(table_object)
        for col in range(1, len(headers) + 1):
            ws.column_dimensions[get_column_letter(col)].width = 24
    ws.freeze_panes = 'A2'


def apply(root=ROOT):
    root = Path(root)
    path = root / 'saif_customer_management.sqlite'
    xlsx = root / 'saif_customer_management.xlsx'
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    if db.execute('SELECT 1 FROM metadata WHERE key=?', (MARKER,)).fetchone():
        db.close()
        return False
    if not db.execute("SELECT 1 FROM metadata WHERE key='SIM-TC-001'").fetchone():
        db.close()
        raise RuntimeError('Run run_sample_sale.py first.')
    wb = load_workbook(xlsx)
    try:
        check_parity(db, wb)
    except BaseException:
        db.close()
        wb.close()
        raise
    order = db.execute("SELECT * FROM orders WHERE order_reference='SIM-SO-001'").fetchone()
    if not order or order['is_simulated'] != 1 or order['status'] != 'Booked' or order['quantity'] != 500 or order['revenue'] != 6250 or order['actual_total_cost'] is not None:
        raise RuntimeError('SIM-SO-001 has changed; refusing to overwrite sales edits.')
    oid = order['order_id']
    scenario = json.loads(db.execute("SELECT value FROM metadata WHERE key='SIM-TC-001'").fetchone()[0])
    opp = scenario['opportunity_id']
    cid = scenario['baseline']['companies']['company_id']
    originals = {t: [tuple(r) for r in db.execute(f'SELECT * FROM {t} WHERE company_id<>?', (cid,))]
                 for t in ('companies', 'qualification', 'sales_pipeline')}
    backup = root / 'backups' / ('sale-closeout-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    backup.mkdir(parents=True)
    with sqlite3.connect(backup / path.name) as target:
        db.backup(target)
    shutil.copy2(xlsx, backup / xlsx.name)

    def add(table, **values):
        return db.execute(f'INSERT INTO {table} ({",".join(values)}) VALUES ({",".join("?" for _ in values)})',
                          tuple(values.values())).lastrowid

    def guard(table, condition):
        for action in ('INSERT', 'UPDATE'):
            db.execute(f'''CREATE TRIGGER closeout_{table}_{action.lower()} BEFORE {action} ON {table}
                WHEN {condition} BEGIN SELECT RAISE(ABORT, 'Invalid fulfillment link, amount, quantity or chronology'); END''')

    def date_check(column, nullable=False):
        valid = f"(length({column})=10 AND date({column},'+0 days') IS NOT NULL AND date({column},'+0 days')={column})"
        return f'CHECK({column} IS NULL OR {valid})' if nullable else f'CHECK({valid})'

    try:
        db.execute('BEGIN')
        db.execute(f'''CREATE TABLE shipments (
            shipment_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(order_id),
            shipment_reference TEXT NOT NULL UNIQUE CHECK(trim(shipment_reference)<>''),
            quantity INTEGER NOT NULL CHECK(typeof(quantity)='integer' AND quantity>0),
            shipped_on TEXT NOT NULL {date_check('shipped_on')},
            delivered_on TEXT {date_check('delivered_on', True)},
            carrier_reference TEXT, exception_reason TEXT, notes TEXT NOT NULL,
            is_simulated INTEGER NOT NULL DEFAULT 0 CHECK(is_simulated IN (0,1)),
            CHECK(delivered_on IS NULL OR delivered_on>=shipped_on))''')
        db.execute(f'''CREATE TABLE invoices (
            invoice_id INTEGER PRIMARY KEY, shipment_id INTEGER NOT NULL UNIQUE REFERENCES shipments(shipment_id),
            invoice_reference TEXT NOT NULL UNIQUE CHECK(trim(invoice_reference)<>''),
            issued_on TEXT NOT NULL {date_check('issued_on')},
            due_on TEXT NOT NULL {date_check('due_on')},
            currency TEXT NOT NULL, amount_cents INTEGER NOT NULL CHECK(typeof(amount_cents)='integer' AND amount_cents>0),
            notes TEXT NOT NULL, is_simulated INTEGER NOT NULL DEFAULT 0 CHECK(is_simulated IN (0,1)),
            CHECK(due_on>=issued_on))''')
        db.execute(f'''CREATE TABLE payments (
            payment_id INTEGER PRIMARY KEY, invoice_id INTEGER NOT NULL REFERENCES invoices(invoice_id),
            payment_reference TEXT NOT NULL UNIQUE CHECK(trim(payment_reference)<>''),
            received_on TEXT NOT NULL {date_check('received_on')},
            currency TEXT NOT NULL, amount_cents INTEGER NOT NULL CHECK(typeof(amount_cents)='integer' AND amount_cents>0),
            notes TEXT NOT NULL, is_simulated INTEGER NOT NULL DEFAULT 0 CHECK(is_simulated IN (0,1)))''')
        db.execute(f'''CREATE TABLE order_costs (
            cost_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(order_id),
            cost_reference TEXT NOT NULL UNIQUE, category TEXT NOT NULL,
            incurred_on TEXT NOT NULL {date_check('incurred_on')},
            currency TEXT NOT NULL, amount_cents INTEGER NOT NULL CHECK(typeof(amount_cents)='integer' AND amount_cents>=0),
            notes TEXT NOT NULL, is_simulated INTEGER NOT NULL DEFAULT 0 CHECK(is_simulated IN (0,1)))''')
        db.execute(f'''CREATE TABLE fulfillment_events (
            event_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(order_id),
            occurred_on TEXT NOT NULL {date_check('occurred_on')},
            event_type TEXT NOT NULL, reference TEXT NOT NULL, details TEXT NOT NULL,
            is_simulated INTEGER NOT NULL DEFAULT 0 CHECK(is_simulated IN (0,1)))''')
        guard('shipments', '''
            NEW.is_simulated<>(SELECT is_simulated FROM orders WHERE order_id=NEW.order_id)
            OR NEW.shipped_on<(SELECT ordered_date FROM orders WHERE order_id=NEW.order_id)
            OR (SELECT status FROM orders WHERE order_id=NEW.order_id)='Cancelled'
            OR NEW.quantity+COALESCE((SELECT SUM(quantity) FROM shipments WHERE order_id=NEW.order_id AND shipment_id<>NEW.shipment_id),0)>(SELECT quantity FROM orders WHERE order_id=NEW.order_id)
            OR EXISTS(SELECT 1 FROM invoices i JOIN orders o ON o.order_id=NEW.order_id
                WHERE i.shipment_id=NEW.shipment_id AND (i.is_simulated<>NEW.is_simulated
                OR i.currency<>o.currency OR i.amount_cents<>CAST(ROUND(NEW.quantity*o.unit_price*100) AS INTEGER)
                OR i.issued_on<NEW.shipped_on))''')
        guard('invoices', '''
            NEW.is_simulated<>(SELECT is_simulated FROM shipments WHERE shipment_id=NEW.shipment_id)
            OR NEW.currency<>(SELECT o.currency FROM shipments s JOIN orders o USING(order_id) WHERE s.shipment_id=NEW.shipment_id)
            OR NEW.issued_on<(SELECT shipped_on FROM shipments WHERE shipment_id=NEW.shipment_id)
            OR NEW.amount_cents<>(SELECT CAST(ROUND(s.quantity*o.unit_price*100) AS INTEGER) FROM shipments s JOIN orders o USING(order_id) WHERE s.shipment_id=NEW.shipment_id)
            OR EXISTS(SELECT 1 FROM payments p WHERE p.invoice_id=NEW.invoice_id
                AND (p.received_on<NEW.issued_on OR p.currency<>NEW.currency OR p.is_simulated<>NEW.is_simulated))
            OR NEW.amount_cents<COALESCE((SELECT SUM(amount_cents) FROM payments WHERE invoice_id=NEW.invoice_id),0)''')
        guard('payments', '''
            NEW.is_simulated<>(SELECT is_simulated FROM invoices WHERE invoice_id=NEW.invoice_id)
            OR NEW.currency<>(SELECT currency FROM invoices WHERE invoice_id=NEW.invoice_id)
            OR NEW.received_on<(SELECT issued_on FROM invoices WHERE invoice_id=NEW.invoice_id)
            OR NEW.amount_cents+COALESCE((SELECT SUM(amount_cents) FROM payments WHERE invoice_id=NEW.invoice_id AND payment_id<>NEW.payment_id),0)>(SELECT amount_cents FROM invoices WHERE invoice_id=NEW.invoice_id)''')
        guard('order_costs', '''
            NEW.is_simulated<>(SELECT is_simulated FROM orders WHERE order_id=NEW.order_id)
            OR NEW.currency<>(SELECT currency FROM orders WHERE order_id=NEW.order_id)
            OR NEW.incurred_on<(SELECT ordered_date FROM orders WHERE order_id=NEW.order_id)''')
        guard('fulfillment_events', 'NEW.is_simulated<>(SELECT is_simulated FROM orders WHERE order_id=NEW.order_id)')
        # A first partial shipment must not mark the whole order as shipped.
        for action, affected in (('INSERT',('NEW',)),('UPDATE',('OLD','NEW')),('DELETE',('OLD',))):
            statements=' '.join(f'''UPDATE orders SET status=CASE
                WHEN COALESCE((SELECT SUM(quantity) FROM shipments WHERE order_id={record}.order_id),0)=0 THEN 'Booked'
                WHEN (SELECT SUM(quantity) FROM shipments WHERE order_id={record}.order_id)=quantity THEN 'Shipped'
                ELSE 'In production' END,
                actual_ship_date=CASE WHEN (SELECT SUM(quantity) FROM shipments WHERE order_id={record}.order_id)=quantity
                THEN (SELECT MAX(shipped_on) FROM shipments WHERE order_id={record}.order_id) END
                WHERE order_id={record}.order_id;''' for record in affected)
            db.execute(f'CREATE TRIGGER sync_order_shipping_{action.lower()} AFTER {action} ON shipments BEGIN {statements} END')
        # Keep the existing Orders actual-cost field synchronized with the cost ledger.
        for action, affected in (('INSERT',('NEW',)),('UPDATE',('OLD','NEW')),('DELETE',('OLD',))):
            statements=' '.join(f'''UPDATE orders SET actual_total_cost=(
                SELECT SUM(amount_cents)/100.0 FROM order_costs WHERE order_id={record}.order_id
                ) WHERE order_id={record}.order_id;''' for record in affected)
            db.execute(f'CREATE TRIGGER sync_order_cost_{action.lower()} AFTER {action} ON order_costs BEGIN {statements} END')
        # Prevent a parent edit from silently invalidating its existing shipment/cost ledger.
        db.execute('''CREATE TRIGGER closeout_order_parent BEFORE UPDATE ON orders
            WHEN EXISTS(SELECT 1 FROM shipments WHERE order_id=OLD.order_id)
            AND (NEW.order_id<>OLD.order_id OR NEW.quantity<>OLD.quantity OR NEW.unit_price<>OLD.unit_price
                 OR NEW.currency<>OLD.currency OR NEW.is_simulated<>OLD.is_simulated
                 OR NEW.ordered_date<>OLD.ordered_date OR NEW.quote_id<>OLD.quote_id OR NEW.status='Cancelled')
            BEGIN SELECT RAISE(ABORT, 'Order has fulfillment records; reconcile ledger before changing terms'); END''')
        db.execute('''CREATE TRIGGER closeout_order_shipping BEFORE UPDATE ON orders
            WHEN EXISTS(SELECT 1 FROM shipments WHERE order_id=NEW.order_id) AND
            (NEW.status<>CASE WHEN (SELECT SUM(quantity) FROM shipments WHERE order_id=NEW.order_id)=NEW.quantity
                              THEN 'Shipped' ELSE 'In production' END
             OR NEW.actual_ship_date IS NOT CASE WHEN (SELECT SUM(quantity) FROM shipments WHERE order_id=NEW.order_id)=NEW.quantity
                           THEN (SELECT MAX(shipped_on) FROM shipments WHERE order_id=NEW.order_id) END)
            BEGIN SELECT RAISE(ABORT, 'Order shipping status must match shipment ledger'); END''')
        db.execute('''CREATE TRIGGER closeout_order_cost BEFORE UPDATE OF actual_total_cost ON orders
            WHEN EXISTS(SELECT 1 FROM order_costs WHERE order_id=NEW.order_id) AND
                NEW.actual_total_cost IS NOT (SELECT SUM(amount_cents)/100.0 FROM order_costs WHERE order_id=NEW.order_id)
            BEGIN SELECT RAISE(ABORT, 'Order actual cost must match cost ledger'); END''')
        db.execute('''CREATE VIEW invoice_balances AS
            SELECT i.*,s.order_id,
            COALESCE((SELECT SUM(p.amount_cents) FROM payments p WHERE p.invoice_id=i.invoice_id),0) AS paid_cents,
            i.amount_cents-COALESCE((SELECT SUM(p.amount_cents) FROM payments p WHERE p.invoice_id=i.invoice_id),0) AS balance_cents,
            CASE WHEN COALESCE((SELECT SUM(p.amount_cents) FROM payments p WHERE p.invoice_id=i.invoice_id),0)=i.amount_cents
                 THEN (SELECT MAX(received_on) FROM payments p WHERE p.invoice_id=i.invoice_id) END AS paid_on,
            CASE WHEN COALESCE((SELECT SUM(p.amount_cents) FROM payments p WHERE p.invoice_id=i.invoice_id),0)=i.amount_cents
                 THEN MAX(0,CAST(julianday((SELECT MAX(received_on) FROM payments p WHERE p.invoice_id=i.invoice_id))-julianday(i.due_on) AS INTEGER)) END AS days_late
            FROM invoices i JOIN shipments s USING(shipment_id)''')
        db.execute('''CREATE VIEW order_closeout AS
            WITH totals AS (
              SELECT o.order_id,o.order_reference,o.is_simulated,o.currency,o.quantity AS ordered_quantity,
                o.revenue AS order_value,q.total_estimated_cost*o.quantity/q.quantity AS estimated_cost,
                (SELECT SUM(amount_cents)/100.0 FROM order_costs c WHERE c.order_id=o.order_id) AS actual_cost,
                COALESCE((SELECT SUM(quantity) FROM shipments s WHERE s.order_id=o.order_id),0) AS shipped_quantity,
                COALESCE((SELECT SUM(quantity) FROM shipments s WHERE s.order_id=o.order_id AND delivered_on IS NOT NULL),0) AS delivered_quantity,
                (SELECT MAX(shipped_on) FROM shipments s WHERE s.order_id=o.order_id) AS final_ship_date,
                (SELECT MAX(delivered_on) FROM shipments s WHERE s.order_id=o.order_id) AS latest_delivery_date,
                o.promised_ship_date,r.delivery_required AS required_arrival,
                COALESCE((SELECT SUM(amount_cents) FROM invoice_balances i WHERE i.order_id=o.order_id),0)/100.0 AS invoiced,
                COALESCE((SELECT SUM(paid_cents) FROM invoice_balances i WHERE i.order_id=o.order_id),0)/100.0 AS collected,
                COALESCE((SELECT SUM(balance_cents) FROM invoice_balances i WHERE i.order_id=o.order_id),0)/100.0 AS outstanding
              FROM orders o JOIN quotes q USING(quote_id) JOIN rfqs r USING(rfq_id)
            ) SELECT *,ordered_quantity-shipped_quantity AS remaining_to_ship,
                ordered_quantity-delivered_quantity AS remaining_to_deliver,
                order_value-estimated_cost AS estimated_profit,
                order_value-actual_cost AS actual_profit,
                CASE WHEN order_value>0 THEN (order_value-actual_cost)/order_value END AS actual_margin,
                actual_cost-estimated_cost AS cost_overrun,
                CASE WHEN shipped_quantity=ordered_quantity THEN CASE WHEN final_ship_date<=promised_ship_date THEN 1 ELSE 0 END END AS shipped_on_time,
                CASE WHEN delivered_quantity=ordered_quantity THEN CASE WHEN latest_delivery_date<=required_arrival THEN 1 ELSE 0 END END AS delivered_on_time,
                CASE WHEN shipped_quantity=0 THEN 'Not shipped' WHEN shipped_quantity<ordered_quantity THEN 'Partially shipped'
                     WHEN delivered_quantity<ordered_quantity THEN 'Shipped, awaiting delivery' ELSE 'Delivered' END AS fulfillment_status,
                CASE WHEN invoiced=0 THEN 'Not invoiced' WHEN outstanding>0 THEN 'Unpaid balance'
                     WHEN invoiced<order_value THEN 'Partial billing paid' ELSE 'Paid' END AS payment_status
            FROM totals''')

        first = add('shipments', order_id=oid, shipment_reference='SIM-SHIP-001', quantity=300,
                    shipped_on='2027-01-04', delivered_on='2027-01-06', carrier_reference='SIM-TRACK-001',
                    notes=LABEL + ' First partial shipment; 200 units remain.', is_simulated=1)
        second = add('shipments', order_id=oid, shipment_reference='SIM-SHIP-002', quantity=200,
                     shipped_on='2027-01-07', delivered_on='2027-01-11', carrier_reference='SIM-TRACK-002',
                     exception_reason='SIMULATED delayed material; customer advised Jan 4; original promise retained.',
                     notes=LABEL + ' Final balance shipped two calendar days after promised ship date; delivery three calendar days late.', is_simulated=1)
        inv1 = add('invoices', shipment_id=first, invoice_reference='SIM-INV-001', issued_on='2027-01-04', due_on='2027-02-03',
                   currency='USD', amount_cents=375000, notes=LABEL + ' 300 × $12.50. Net 30. Sample assumes tax $0 and no freight billed; not a real tax determination.', is_simulated=1)
        inv2 = add('invoices', shipment_id=second, invoice_reference='SIM-INV-002', issued_on='2027-01-07', due_on='2027-02-06',
                   currency='USD', amount_cents=250000, notes=LABEL + ' 200 × $12.50. Net 30 calendar days, no weekend extension. Tax/freight billed $0 for training.', is_simulated=1)
        add('payments', invoice_id=inv1, payment_reference='SIM-PAY-001', received_on='2027-02-03', currency='USD', amount_cents=375000, notes=LABEL, is_simulated=1)
        add('payments', invoice_id=inv2, payment_reference='SIM-PAY-002', received_on='2027-02-10', currency='USD', amount_cents=250000, notes=LABEL + ' Four calendar days late; no late fee assumed.', is_simulated=1)
        for n, (category, cents) in enumerate((('Material',130000),('Setup/programming',50000),('Machining',160000),
                                               ('Inspection',45000),('Packaging',10000),('Overhead',50000),('Expedited freight absorbed',20000)),1):
            add('order_costs', order_id=oid, cost_reference=f'SIM-COST-{n:03}', category=category,
                incurred_on='2027-01-07', currency='USD', amount_cents=cents, notes=LABEL + ' Fictional final job-cost allocation, not supplier evidence.', is_simulated=1)
        db.execute('''UPDATE orders SET actual_ship_date='2027-01-07',status='Shipped',actual_total_cost=4650,notes=? WHERE order_id=?''',
                   (LABEL + ' Completed in fictional scenario as of 2027-02-10. 300 shipped Jan 4, 200 Jan 7; final delivery Jan 11. Fully invoiced/paid. Original Jan 5 ship and Jan 8 arrival promises retained; see ledgers.',oid))
        add('quality_results', order_id=oid, inspected_date='2027-01-07', units_inspected=500, units_rejected=0, units_reworked=0,
            customer_feedback='SIMULATED Jan 11: all 500 accepted; late remainder disrupted planned assembly.',
            corrective_action='SIMULATED reserve material before promising ship date; communicate shortages earlier.', notes=LABEL + ' One consolidated final inspection; first 300 inspected before Jan 4 shipment, remainder before Jan 7 shipment. No real certificate.', is_simulated=1)
        db.execute("UPDATE follow_ups SET status='Completed',completed_at=due_date,notes=? WHERE company_id=? AND is_simulated=1 AND status='Open' AND due_date IN ('2026-12-07','2027-01-11')",
                   (LABEL + ' Completed in fictional closeout scenario; see fulfillment history.', cid))
        add('follow_ups', company_id=cid, due_date='2027-02-08', task='SIMULATED chase overdue SIM-INV-002',
            assigned_to='SIMULATED — training owner', status='Completed', completed_at='2027-02-08',
            notes=LABEL + ' Fictional customer promises Feb 10 settlement; payment recorded separately.', is_simulated=1)
        add('follow_ups', company_id=cid, due_date='2027-02-17', task='SIMULATED review satisfaction and ask about reorder; no repeat order assumed',
            assigned_to='SIMULATED — training owner', status='Open', notes=LABEL, is_simulated=1)
        db.execute("UPDATE companies SET last_contact_date=?,next_follow_up='2027-02-17' WHERE company_id=?", (AS_OF,cid))
        for table in ('sales_pipeline','opportunities'):
            db.execute(f"UPDATE {table} SET next_action=?,next_action_date='2027-02-17' WHERE company_id=?",
                       ('SIMULATED post-payment satisfaction / reorder review; not approved supplier or repeat customer',cid))
        db.execute("UPDATE qualification SET next_action='SIMULATED post-payment review 2027-02-17; real verification still pending' WHERE company_id=?", (cid,))
        for date, event, ref, detail in (
            ('2026-12-07','Order review','SIM-SO-001','PO/drawing/material review completed within scenario.'),
            ('2027-01-04','Partial shipment','SIM-SHIP-001','300 of 500 shipped; 200 backordered. Customer informed of material delay.'),
            ('2027-01-04','Invoice','SIM-INV-001','USD 3750 issued for first shipment; due Feb 3.'),
            ('2027-01-06','Partial delivery','SIM-SHIP-001','300 received; 200 still outstanding.'),
            ('2027-01-07','Final shipment','SIM-SHIP-002','200 shipped late; complete-order shipping measure fails original Jan 5 promise.'),
            ('2027-01-07','Invoice','SIM-INV-002','USD 2500 issued; due Feb 6.'),
            ('2027-01-11','Delivery and feedback','SIM-SO-001','All 500 received/accepted; final 200 arrived after Jan 8 required arrival. Late-delivery complaint recorded.'),
            ('2027-02-03','Payment','SIM-PAY-001','USD 3750 settled on time; USD 2500 remains outstanding.'),
            ('2027-02-08','Collections follow-up','SIM-INV-002','USD 2500 overdue; customer promises Feb 10 payment.'),
            ('2027-02-10','Final payment','SIM-PAY-002','USD 2500 received four calendar days late. Balance zero; no repeat purchase assumed.'),
        ):
            add('fulfillment_events', order_id=oid, occurred_on=date, event_type=event, reference=ref, details='SIMULATED — '+detail, is_simulated=1)
        add('interactions', company_id=cid, occurred_at='2027-01-11T12:00:00', channel='Other',
            summary='SIMULATED delivery-feedback review', outcome='SIMULATED all parts accepted, late delivery complaint; no repeat order or supplier approval',
            recorded_by='SIMULATED — training owner', is_simulated=1)
        add('interactions', company_id=cid, occurred_at='2027-02-10T12:00:00', channel='Other',
            summary='SIMULATED final payment confirmed', outcome='SIMULATED USD 6250 collected in total; invoice 2 paid four days late',
            recorded_by='SIMULATED — training owner', is_simulated=1)
        add('metadata', key=MARKER, value=json.dumps({'label':LABEL,'as_of':AS_OF,'order_id':oid,'status':'Delivered and paid; late shipment and payment retained'}))

        for table, title in TABLES.items():
            export_sheet(db, wb, table, title)
        wb['Read me'].insert_rows(2)
        wb['Read me'].cell(2,1,'SIMULATED closeout snapshot — as of 2027-02-10 (fictional future timeline)')
        wb['Read me'].cell(2,2,LABEL + ' New ledgers and summary sheets show partial shipment, late delivery, full settlement and cost variance. See sample-closeout.md. Balances/closeout sheets are saved snapshots, not live workbook formulas.')
        dash=wb['Dashboard']
        for row in dash:
            if row[0].value=='SIMULATED trial orders':
                row[2].value='Open booked training orders; expected 0 after final shipment.'
            if row[0].value=='SIMULATED next follow-up':
                row[1].value='2027-02-17'; row[2].value='Open satisfaction / reorder review; no repeat order assumed.'
            if row[0].value=='SIMULATED conversion':
                row[2].value='Trial delivered and paid in scenario; no repeat conversion.'
        for row in (
            ('SIMULATED closeout as of',AS_OF,'Fictional snapshot; not real activity or today.'),
            ('SIMULATED shipped / delivered units',500,'300 + 200; final shipment Jan 7, delivery Jan 11.'),
            ('SIMULATED invoiced USD',6250,'Two invoices; tax and billed freight assumed zero.'),
            ('SIMULATED collected USD',6250,'Two payments; final invoice four calendar days late.'),
            ('SIMULATED outstanding USD',0,'As of fictional 2027-02-10.'),
            ('SIMULATED estimated / actual cost USD','4250 / 4650','Actual cost is fictional; includes absorbed freight.'),
            ('SIMULATED estimated / actual profit USD','2000 / 1600','USD 400 unfavorable; estimated vs actual margin 32% vs 25.6%.'),
            ('SIMULATED on-time ship / delivery','No / No','Original promises retained; do not treat first partial shipment as complete.'),
        ):
            dash.append(row)
        wb.calculation.fullCalcOnLoad=True
        wb.calculation.forceFullCalc=True
        for table, rows in originals.items():
            assert rows==[tuple(r) for r in db.execute(f'SELECT * FROM {table} WHERE company_id<>?',(cid,))]
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        temporary=root/'.sample-closeout.pending.xlsx'
        wb.save(temporary)
        load_workbook(temporary).close()
        db.commit()
        temporary.replace(xlsx)
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()
    print('Applied simulated closeout as of',AS_OF,'Backup:',backup)
    return True


if __name__=='__main__':
    if not apply():
        print('Closeout already applied; no changes made.')
