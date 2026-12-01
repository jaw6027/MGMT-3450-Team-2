"""Apply the labeled training sale once; never contact a business or replace user edits."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sqlite3

from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.datavalidation import DataValidation


ROOT = Path(__file__).resolve().parent
LABEL = 'SIMULATED — training only; no real customer activity or verified manufacturing capability.'
SCENARIO = 'SIM-TC-001'
SHEETS = {
    'companies': 'Companies', 'qualification': 'Qualification',
    'sales_pipeline': 'Pipeline', 'opportunities': 'Opportunities',
    'rfqs': 'RFQs', 'quotes': 'Quotes', 'orders': 'Orders',
    'interactions': 'Interactions', 'follow_ups': 'Follow-ups',
    'quality_results': 'Quality', 'sales_stage_history': 'Stage history',
}


def apply(root=ROOT):
    root = Path(root)
    db_path = root / 'saif_customer_management.sqlite'
    workbook_path = root / 'saif_customer_management.xlsx'
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    if db.execute("SELECT 1 FROM metadata WHERE key=?", (SCENARIO,)).fetchone():
        db.close()
        return False  # Already applied: leave subsequent user edits untouched.
    wb = load_workbook(workbook_path)
    company = dict(db.execute('SELECT * FROM companies WHERE company_name=?',
                              ('TOTAL CHAOS Fabrication',)).fetchone())
    cid = company['company_id']
    if company['lifecycle_status'] != 'Prospect' or db.execute(
        'SELECT COUNT(*) FROM opportunities WHERE company_id=?', (cid,)
    ).fetchone()[0]:
        raise RuntimeError('Sample company has existing sales activity; refusing to overwrite it.')
    originals = {t: [tuple(r) for r in db.execute(f'SELECT * FROM {t} WHERE company_id<>?', (cid,))]
                 for t in ('companies', 'qualification', 'sales_pipeline')}
    baseline = {t: dict(db.execute(f'SELECT * FROM {t} WHERE company_id=?', (cid,)).fetchone())
                for t in ('companies', 'qualification', 'sales_pipeline')}
    backup = root / 'backups' / ('sample-sale-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    backup.mkdir(parents=True)
    with sqlite3.connect(backup / db_path.name) as target:
        db.backup(target)
    shutil.copy2(workbook_path, backup / workbook_path.name)

    def add(table, **values):
        names = ','.join(values)
        return db.execute(f'INSERT INTO {table} ({names}) VALUES ({",".join("?" for _ in values)})',
                          tuple(values.values())).lastrowid

    def update(table, **values):
        db.execute(f'UPDATE {table} SET {",".join(k+"=?" for k in values)} WHERE company_id=?',
                   (*values.values(), cid))

    try:
        db.execute('BEGIN')
        for table in SHEETS:
            if table == 'sales_stage_history':
                continue
            db.execute(f'ALTER TABLE {table} ADD COLUMN is_simulated INTEGER NOT NULL DEFAULT 0 CHECK(is_simulated IN (0,1))')
        for table, column, kind in (
            ('rfqs', 'rfq_reference', 'TEXT'), ('orders', 'order_reference', 'TEXT'),
            ('quotes', 'unit_price', 'REAL CHECK(unit_price>0)'),
            ('orders', 'unit_price', 'REAL CHECK(unit_price>0)'),
            ('opportunities', 'conversion_status', "TEXT NOT NULL DEFAULT 'Not converted' CHECK(conversion_status IN ('Not converted','Trial booked','Repeat converted','Lost'))"),
        ):
            db.execute(f'ALTER TABLE {table} ADD COLUMN {column} {kind}')
        db.execute('CREATE UNIQUE INDEX unique_rfq_reference ON rfqs(rfq_reference)')
        db.execute('CREATE UNIQUE INDEX unique_order_reference ON orders(order_reference)')
        db.execute('''CREATE TABLE sales_stage_history (
            event_id INTEGER PRIMARY KEY,
            company_id INTEGER NOT NULL REFERENCES companies(company_id),
            opportunity_id INTEGER NOT NULL REFERENCES opportunities(opportunity_id),
            occurred_on TEXT NOT NULL,
            stage TEXT NOT NULL CHECK(stage IN ('Prospect','Qualified buyer','Drawing/RFQ received','Quote submitted','Trial order','Follow-up')),
            reference TEXT NOT NULL, details TEXT NOT NULL,
            is_simulated INTEGER NOT NULL DEFAULT 0 CHECK(is_simulated IN (0,1)))''')
        # New entries must have usable business references and a consistent chronology.
        checks = {
            'rfqs': "NEW.rfq_reference IS NULL OR trim(NEW.rfq_reference)='' OR (NEW.due_date IS NOT NULL AND NEW.due_date<NEW.received_date)",
            'quotes': "NEW.valid_until IS NULL OR NEW.valid_until<NEW.sent_date OR NEW.unit_price IS NULL OR abs(NEW.quantity*NEW.unit_price-NEW.total_quoted_revenue)>0.005 OR (NEW.status='Won' AND (NEW.decision_date IS NULL OR NEW.decision_date<NEW.sent_date OR NEW.decision_date>NEW.valid_until))",
            'orders': "NEW.order_reference IS NULL OR trim(NEW.order_reference)='' OR NEW.promised_ship_date<NEW.ordered_date OR NEW.unit_price IS NULL OR abs(NEW.quantity*NEW.unit_price-NEW.revenue)>0.005 OR (NEW.actual_ship_date IS NOT NULL AND NEW.actual_ship_date<NEW.ordered_date)",
        }
        for table, condition in checks.items():
            for action in ('INSERT', 'UPDATE'):
                db.execute(f'''CREATE TRIGGER validate_{table}_{action.lower()} BEFORE {action} ON {table}
                    WHEN {condition} BEGIN SELECT RAISE(ABORT, 'Missing reference, invalid chronology or inconsistent price'); END''')
        for table, parent, key, pk in (
            ('opportunities', 'companies', 'company_id', 'company_id'),
            ('rfqs', 'opportunities', 'opportunity_id', 'opportunity_id'),
            ('quotes', 'rfqs', 'rfq_id', 'rfq_id'),
            ('orders', 'quotes', 'quote_id', 'quote_id'),
            ('quality_results', 'orders', 'order_id', 'order_id'),
            ('follow_ups', 'companies', 'company_id', 'company_id'),
            ('interactions', 'companies', 'company_id', 'company_id'),
        ):
            for action in ('INSERT', 'UPDATE'):
                db.execute(f'''CREATE TRIGGER simulation_{table}_{action.lower()} BEFORE {action} ON {table}
                    WHEN NEW.is_simulated<>(SELECT is_simulated FROM {parent} WHERE {pk}=NEW.{key})
                    BEGIN SELECT RAISE(ABORT, 'Cannot mix simulated and real records'); END''')
        db.execute('''CREATE VIEW sales_funnel_summary AS
            SELECT c.company_id,c.company_name,o.opportunity_id,o.is_simulated,
              p.stage,o.status,o.conversion_status,o.currency,
              o.estimated_value AS expected_revenue,
              COALESCE((SELECT SUM(r.revenue) FROM orders r JOIN quotes q USING(quote_id)
                JOIN rfqs f USING(rfq_id) WHERE f.opportunity_id=o.opportunity_id
                AND r.status<>'Cancelled'),0) AS booked_order_value,
              (SELECT MIN(due_date) FROM follow_ups u WHERE u.company_id=c.company_id AND u.status='Open') AS next_follow_up
            FROM companies c JOIN opportunities o USING(company_id)
            JOIN sales_pipeline p USING(company_id)''')
        # Keep factual company identity and verification unchanged; this status is a demo.
        update('companies', lifecycle_status='Customer', assigned_to='SIMULATED — training owner',
               last_contact_date='2026-12-04', next_follow_up='2026-12-07',
               notes=(company['notes'] or '') + '\n' + LABEL + ' Scenario ' + SCENARIO + '; real lifecycle remains Prospect.',
               is_simulated=1)
        update('qualification', capability_fit_status='SIMULATED fit accepted for training spacer only',
               contact_verification_status='SIMULATED buyer role; no verified individual',
               outsourcing_status='SIMULATED outsourcing need',
               supplier_requirements='SIMULATED drawing compliance, dimensional report, material certificate',
               evidence_summary=LABEL + ' Assumed drawing/capacity/cost review; no external evidence.',
               research_status='SIMULATED qualification complete', next_action='SIMULATED order review on 2026-12-07',
               reviewed_at_utc='2026-12-01T12:00:00Z', is_simulated=1)
        # Flags remain zero: hypothetical review is not factual buyer/capability verification.
        update('sales_pipeline', stage='Trial order', evidence_reference='SIM-RFQ-TC-001 / SIM-Q-001 / SIM-SO-001',
               owner='SIMULATED — training owner', next_action='SIMULATED confirm PO, drawing and production slot',
               next_action_date='2026-12-07', notes=LABEL + ' Qualification assumed within scenario; factual gates stay unconfirmed.', is_simulated=1)
        opp = add('opportunities', company_id=cid, part_family='SIMULATED suspension spacer',
                  part_description='SIMULATED non-flight training part: TC-SIM-500, rev A; no real customer drawing.',
                  expected_quantity=500, currency='USD', estimated_value=6250, decision_date='2026-12-04',
                  reorder_potential='Unknown; no repeat order assumed', status='Won', conversion_status='Trial booked',
                  owner='SIMULATED — training owner', next_action='SIMULATED order review', next_action_date='2026-12-07',
                  notes=LABEL, is_simulated=1)
        rfq = add('rfqs', opportunity_id=opp, rfq_reference='SIM-RFQ-TC-001', received_date='2026-12-02',
                  due_date='2026-12-03', drawing_reference='SIM-TC-500', drawing_revision='A', material='SIMULATED 6061-T6 aluminum',
                  quantity=500, critical_tolerances='SIMULATED OD 25.00 ±0.05 mm; bore 10.20 +0.10/-0.00 mm; length 15.00 ±0.10 mm',
                  surface_finish='SIMULATED Ra 3.2 micrometers maximum', finishing_requirements='SIMULATED deburr; break edges 0.2–0.5 mm; no coating',
                  inspection_requirements='SIMULATED first-article dimensions, final sampling report and material certificate',
                  delivery_required='2027-01-08', supplier_requirements='SIMULATED 500 pieces, one lot; quote due Dec 3; drawing acceptance required',
                  technical_review_status='Accepted', notes=LABEL + ' See sample-sale.md for the fictional RFQ text.', is_simulated=1)
        quote = add('quotes', rfq_id=rfq, quote_reference='SIM-Q-001', sent_date='2026-12-03', valid_until='2026-12-10',
                    currency='USD', quantity=500, unit_price=12.50, total_quoted_revenue=6250, total_estimated_cost=4250,
                    lead_time_business_days=20, payment_terms='SIMULATED Net 30 from invoice; subject to credit approval',
                    status='Won', decision_date='2026-12-04', notes=LABEL + ' Cost: material 1250 + setup 500 + machining 1500 + inspection 400 + packaging 100 + overhead 500 = USD 4250. Freight/tax excluded; no separate setup charge.', is_simulated=1)
        order = add('orders', quote_id=quote, order_reference='SIM-SO-001', po_reference='SIM-PO-TC-001', order_type='Trial',
                    ordered_date='2026-12-04', promised_ship_date='2027-01-05', quantity=500, currency='USD', unit_price=12.50,
                    revenue=6250, estimated_machine_hours=25, status='Booked',
                    notes=LABEL + ' Fictional PO accepts quote/drawing rev A. Required arrival Jan 8; planned ship Jan 5. Not shipped, invoiced or paid; revenue is booked order value, not recognized revenue.', is_simulated=1)
        add('interactions', company_id=cid, occurred_at='2026-12-04T14:00:00', channel='Other',
            summary='SIMULATED customer accepts SIM-Q-001 via SIM-PO-TC-001',
            outcome='SIMULATED trial order booked; no actual communication', recorded_by='SIMULATED — training owner', is_simulated=1)
        add('follow_ups', company_id=cid, due_date='2026-12-07', task='SIMULATED confirm PO, drawing revision, material and production slot for SIM-SO-001',
            assigned_to='SIMULATED — training owner', status='Open', notes=LABEL, is_simulated=1)
        add('follow_ups', company_id=cid, due_date='2027-01-11', task='SIMULATED check delivery and customer feedback for SIM-SO-001; only after actual shipment in scenario',
            assigned_to='SIMULATED — training owner', status='Open', notes=LABEL + ' No delivery, approval or repeat conversion claimed.', is_simulated=1)
        for date, stage, ref, details in (
            ('2026-12-01', 'Prospect', SCENARIO, 'Existing unverified company selected for classroom test.'),
            ('2026-12-01', 'Qualified buyer', SCENARIO, 'Assumed need, fit, capacity and purchasing role; simulated qualification only.'),
            ('2026-12-02', 'Drawing/RFQ received', 'SIM-RFQ-TC-001', '500 spacers requested for Jan 8 delivery.'),
            ('2026-12-03', 'Quote submitted', 'SIM-Q-001', 'USD 12.50 each; USD 6250; valid through Dec 10.'),
            ('2026-12-04', 'Trial order', 'SIM-SO-001', 'Fictional PO acceptance; trial booked, not repeat conversion.'),
            ('2026-12-04', 'Follow-up', 'SIM-SO-001', 'Follow-up scheduled for Dec 7; task remains open, not completed.'),
        ):
            add('sales_stage_history', company_id=cid, opportunity_id=opp, occurred_on=date,
                stage=stage, reference=ref, details='SIMULATED — ' + details, is_simulated=1)
        add('metadata', key=SCENARIO, value=json.dumps({'label': LABEL, 'baseline': baseline, 'opportunity_id': opp,
            'rfq_id': rfq, 'quote_id': quote, 'order_id': order}, sort_keys=True))
        add('metadata', key='simulation_policy', value='is_simulated=1 means training only. Company identity is real but its changed sales status is simulated. SIM-TC-001 retains baseline real statuses. Real evidence flags remain zero.')

        # Match workbook records to SQLite by header name, preserving computed columns/styles.
        for table, title in SHEETS.items():
            ws = wb[title] if title in wb.sheetnames else wb.create_sheet(title)
            columns = [r['name'] for r in db.execute(f'PRAGMA table_info({table})')]
            if ws.cell(1, 1).value is None:
                for col, name in enumerate(columns, 1):
                    ws.cell(1, col, name)
            headers = [c.value for c in ws[1]]
            for name in columns:
                if name not in headers:
                    headers.append(name)
                    ws.cell(1, len(headers), name)
            for rownum, record in enumerate(db.execute(f'SELECT * FROM {table} ORDER BY {columns[0]}'), 2):
                for col, name in enumerate(headers, 1):
                    if name in columns:
                        ws.cell(rownum, col).value = record[name]
                if table == 'quotes':
                    ws.cell(rownum, headers.index('estimated_gross_margin')+1,
                            f'=IF(H{rownum}>0,(H{rownum}-I{rownum})/H{rownum},"")')
                if record['is_simulated']:
                    for cell in ws[rownum]:
                        cell.fill = PatternFill('solid', fgColor='FFF2CC')
            for cell in ws[1]:
                cell.font = Font(bold=True, color='FFFFFF')
                cell.fill = PatternFill('solid', fgColor='365F91')
            ref = f'A1:{get_column_letter(len(headers))}{max(ws.max_row,2)}'
            if ws.tables:
                for t in ws.tables.values():
                    t.ref = ref
                    # Existing table column definitions must include appended fields.
                    t.tableColumns = []
                    t._initialise_columns()
                    t.autoFilter.ref = ref
                    for tc, header in zip(t.tableColumns, headers):
                        tc.name = header
            else:
                t = Table(displayName='SalesStageHistoryTable', ref=ref)
                t.tableStyleInfo = TableStyleInfo(name='TableStyleMedium2', showRowStripes=True)
                ws.add_table(t)
            ws.freeze_panes = 'A2'
            flag = get_column_letter(headers.index('is_simulated') + 1)
            validation = DataValidation(type='whole', operator='between', formula1=0, formula2=1)
            validation.errorTitle = 'Simulation flag required'
            validation.error = 'Use 0 for real activity or 1 for simulated training only.'
            validation.showErrorMessage = True
            ws.add_data_validation(validation)
            validation.add(f'{flag}2:{flag}1048576')
        wb['Read me'].insert_rows(2)
        wb['Read me'].cell(2, 1, 'SIMULATED SALES EXERCISE — yellow rows / is_simulated=1')
        wb['Read me'].cell(2, 2, LABEL + ' See sample-sale.md. TOTAL CHAOS remains unverified in reality. All dates, specifications, prices and acceptance are fictional. Real baselines retained in SQLite metadata SIM-TC-001.')
        dash = wb['Dashboard']
        # All operational metrics explicitly exclude training rows, including future quality data.
        def count(table, field, value):
            return f'COUNTIFS({table}[{field}],"{value}",{table}[is_simulated],0)'
        won, lost = count('QuotesSalesTable', 'status', 'Won'), count('QuotesSalesTable', 'status', 'Lost')
        repeat = 'COUNTIFS(OrdersSalesTable[order_type],"Repeat",OrdersSalesTable[status],"<>Cancelled",OrdersSalesTable[is_simulated],0)'
        formulas = {
            2: '=COUNTIFS(CompaniesTable[lifecycle_status],"Prospect",CompaniesTable[is_simulated],0)',
            3: '=COUNTIFS(SalesPipelineTable[buyer_verified],1,SalesPipelineTable[cnc_outsourcing_confirmed],1,SalesPipelineTable[capability_fit_confirmed],1,SalesPipelineTable[is_simulated],0)',
            4: '=COUNTIFS(RfqsSalesTable[rfq_id],">0",RfqsSalesTable[is_simulated],0)',
            5: '=COUNTIFS(QuotesSalesTable[quote_id],">0",QuotesSalesTable[is_simulated],0)',
            6: f'=IF({won}+{lost}=0,"N/A",{won}/({won}+{lost}))',
            7: '='+count('OrdersSalesTable','status','Booked')+'+'+count('OrdersSalesTable','status','In production'),
            8: '=IF(COUNTIFS(OrdersSalesTable[status],"Shipped",OrdersSalesTable[actual_ship_date],"<>",OrdersSalesTable[is_simulated],0)=0,"N/A",AVERAGEIFS(OrdersSalesTable[shipped_on_time],OrdersSalesTable[status],"Shipped",OrdersSalesTable[actual_ship_date],"<>",OrdersSalesTable[is_simulated],0))',
            9: '=SUMIFS(QualityresultsSalesTable[units_inspected],QualityresultsSalesTable[is_simulated],0)',
            10: '=IF(SUMIFS(QualityresultsSalesTable[units_inspected],QualityresultsSalesTable[is_simulated],0)=0,"N/A",SUMIFS(QualityresultsSalesTable[units_rejected],QualityresultsSalesTable[is_simulated],0)/SUMIFS(QualityresultsSalesTable[units_inspected],QualityresultsSalesTable[is_simulated],0))',
            11: '='+repeat,
        }
        for row, formula in formulas.items():
            dash.cell(row, 2, formula)
            dash.cell(row, 3, str(dash.cell(row, 3).value or '') + ' Excludes simulated rows.')
        dash.cell(2, 3, '44 non-demo prospect rows; 1 existing real prospect is used as a simulated customer. Its original real status is preserved in metadata; no real conversion occurred.')
        dash.cell(12, 2, 'Training sale present; no real sales recorded')
        dash.cell(12, 3, LABEL)
        for row in (
            ('SIMULATED trial orders', '=COUNTIFS(OrdersSalesTable[is_simulated],1,OrdersSalesTable[status],"Booked")', 'Training only: expected 1.'),
            ('SIMULATED booked order value (USD)', '=SUMIFS(OrdersSalesTable[revenue],OrdersSalesTable[is_simulated],1,OrdersSalesTable[currency],"USD",OrdersSalesTable[status],"<>Cancelled")', 'Training only: USD 6250; not recognized revenue.'),
            ('SIMULATED next follow-up', '2026-12-07', 'Open order-review task; not completed.'),
            ('SIMULATED conversion', 'Trial booked', 'Prospect to trial customer in scenario only; no repeat order.'),
        ):
            dash.append(row)
        if wb.calculation:
            wb.calculation.fullCalcOnLoad = True
            wb.calculation.forceFullCalc = True
        for table, rows in originals.items():
            width = len(rows[0])
            assert rows == [tuple(r)[:width] for r in db.execute(f'SELECT * FROM {table} WHERE company_id<>?', (cid,))]
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        temporary = root / '.sample-sale.pending.xlsx'
        wb.save(temporary)
        load_workbook(temporary).close()
        db.commit()
        temporary.replace(workbook_path)
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()
    print('Applied SIM-TC-001. All other 44 company/qualification/pipeline records preserved. Backup:', backup)
    return True


if __name__ == '__main__':
    if not apply():
        print('SIM-TC-001 already applied; no changes made.')
