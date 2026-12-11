"""Read workbook bytes only; preserve formulas and their existing cached values."""
import io
import json
import sys
from datetime import date, datetime
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


def extract(data):
    formulas = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
    values = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        def table(name):
            rows = values[name].iter_rows(values_only=True)
            headers = next(rows)
            return [dict(zip(headers, row)) for row in rows if row[0] is not None]

        companies, pipelines = table('Companies'), table('Pipeline')
        pipeline = {r['company_id']: r for r in pipelines}
        for company in companies:
            p = pipeline.get(company['company_id'], {})
            for key in ['stage', 'owner', 'next_action', 'next_action_date', 'buyer_verified',
                        'cnc_outsourcing_confirmed', 'capability_fit_confirmed']:
                company[key] = p.get(key)
            company['pipeline_simulated'] = p.get('is_simulated', 0)
        opportunities = {r['opportunity_id']: r for r in table('Opportunities')}
        rfqs = table('RFQs')
        for r in rfqs:
            parent = opportunities[r['opportunity_id']]
            r['company_id'] = parent['company_id']
            r['is_simulated'] = int(bool(r['is_simulated'] or parent['is_simulated']))
        rfq_index = {r['rfq_id']: r for r in rfqs}
        quotes = table('Quotes')
        for q in quotes:
            parent = rfq_index[q['rfq_id']]
            q['company_id'] = parent['company_id']
            q['is_simulated'] = int(bool(q['is_simulated'] or parent['is_simulated']))
        quote_index = {q['quote_id']: q for q in quotes}
        orders = table('Orders')
        for o in orders:
            parent = quote_index[o['quote_id']]
            o['company_id'] = parent['company_id']
            o['is_simulated'] = int(bool(o['is_simulated'] or parent['is_simulated']))
        sheets = []
        for name in ['Dashboard', 'Invoice balances', 'Order closeout']:
            sheet = formulas[name]
            cached = values[name]
            saved_rows = list(cached.iter_rows())
            rows = []
            for row_index, row in enumerate(sheet.iter_rows()):
                cells = []
                for col_index, cell in enumerate(row):
                    cached_cell = saved_rows[row_index][col_index]
                    formula = cell.value if cell.data_type == 'f' else None
                    value = cached_cell.value
                    cells.append({'cell': f'{get_column_letter(col_index+1)}{row_index+1}', 'value': value,
                                  'formula': formula,
                                  'status': 'uncalculated' if formula and value is None
                                  else 'error' if cached_cell.data_type == 'e'
                                  else 'cached' if formula else 'saved'})
                rows.append(cells)
            sheets.append({'name': name, 'rows': rows})
        # Export just the fields needed for the shared summary, not contact details.
        def project(records, keys):
            return [{key: r.get(key) for key in keys} for r in records]
        return {'sheets': sheets, 'records': {
            'companies': project(companies, ['company_id', 'company_name', 'stage', 'is_simulated',
                'pipeline_simulated', 'buyer_verified', 'cnc_outsourcing_confirmed', 'capability_fit_confirmed']),
            'rfqs': project(rfqs, ['company_id', 'is_simulated']),
            'quotes': project(quotes, ['company_id', 'is_simulated', 'status']),
            'orders': project(orders, ['company_id', 'is_simulated', 'status', 'order_type', 'currency', 'revenue']),
            'followups': project(table('Follow-ups'), ['company_id', 'is_simulated', 'status', 'due_date'])}}
    finally:
        formulas.close()
        values.close()


def encode(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(type(value).__name__)


if __name__ == '__main__':
    print(json.dumps(extract(sys.stdin.buffer.read()), default=encode, allow_nan=False))
