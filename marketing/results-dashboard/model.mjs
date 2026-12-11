export const counts = ['impressions','clicks','inquiries','qualified','meetings','quotes'];
export const metrics = ['spend', ...counts, 'revenue'];
export function validate(input) {
  const r = {};
  for (const key of ['date','channel','campaign','creative','notes','segment','objective']) r[key] = String(input[key] ?? '').trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(r.date) || new Date(r.date+'T00:00:00Z').toISOString().slice(0,10) !== r.date) throw Error('Enter a valid reporting date.');
  if (!['Instagram','LinkedIn','Email','Website','Trade show','Other'].includes(r.channel)) throw Error('Choose a valid channel.');
  if (r.segment.length > 120 || r.objective.length > 120) throw Error('Segment and objective allow 120 characters.');
  if (!r.campaign || r.campaign.length > 120 || r.creative.length > 120 || r.notes.length > 2000) throw Error('Campaign is required (120 characters maximum); notes allow 2,000 characters.');
  for (const key of metrics) {
    const raw = input[key];
    if (raw === '' || raw === null || raw === undefined) { r[key] = null; continue; }
    const n = Number(raw);
    if (!Number.isFinite(n) || n < 0 || n > 1e12 || (counts.includes(key) && !Number.isSafeInteger(n))) throw Error(`${key} must be a nonnegative ${counts.includes(key) ? 'whole number' : 'amount'}.`);
    r[key] = counts.includes(key) ? n : Math.round((n + Number.EPSILON)*100)/100;
  }
  return r;
}
export function totals(rows) {
  const out = {};
  for (const key of metrics) {
    const values = rows.map(r=>r[key]).filter(v=>v !== null && v !== undefined);
    out[key] = values.length ? Math.round(values.reduce((a,b)=>a+Math.round(b*100),0))/100 : null;
  }
  // Rates use only records with both inputs; missing values never become zeros.
  const rate = (a,b,mult=1) => {
    const paired=rows.filter(r=>r[a]!=null && r[b]!=null);
    const denominator=paired.reduce((s,r)=>s+r[b],0);
    return {value:denominator ? paired.reduce((s,r)=>s+r[a],0)/denominator*mult : null, coverage:paired.length};
  };
  return {...out, ctr:rate('clicks','impressions',100), cpl:rate('spend','inquiries'), roas:rate('revenue','spend')};
}
export const csvFields=['date','channel','campaign','creative','segment','objective',...metrics,'notes'];
export function toCSV(rows) {
  const cell=v=>{let s=String(v??''); if (/^[=+@\-\t\r]/.test(s)) s="'"+s; return '"'+s.replaceAll('"','""')+'"';};
  return [csvFields,...rows.map(r=>csvFields.map(k=>r[k]))].map(row=>row.map(cell).join(',')).join('\r\n');
}

// Customer filters apply to every customer metric. Never blend training transactions.
export function customerResults(snapshot,{scope='real',search='',stage='',today}={}) {
  const training=scope==='training';
  const companies=snapshot.companies.filter(c=>Boolean(c.is_simulated||c.pipeline_simulated)===training)
    .filter(c=>!stage||(c.stage||'Prospect')===stage)
    .filter(c=>`${c.company_name} ${c.potential_cnc_work||''} ${c.state||''}`.toLowerCase().includes(search.toLowerCase()));
  const ids=new Set(companies.map(c=>c.company_id));
  const rows=key=>snapshot[key].filter(r=>ids.has(r.company_id)&&Boolean(r.is_simulated)===training);
  const rfqs=rows('rfqs'),quotes=rows('quotes').filter(q=>!['Superseded','Withdrawn'].includes(q.status));
  const orders=rows('orders').filter(o=>o.status!=='Cancelled');
  const followups=rows('followups').filter(f=>f.status==='Open');
  const booked={};
  for(const o of orders)booked[o.currency]=(booked[o.currency]||0)+Math.round(o.revenue*100);
  for(const currency of Object.keys(booked))booked[currency]/=100;
  const qualified=companies.filter(c=>c.buyer_verified&&c.cnc_outsourcing_confirmed&&c.capability_fit_confirmed).length;
  return {companies,rfqs,quotes,orders,followups,booked,qualified,
    repeat:new Set(orders.filter(o=>o.order_type==='Repeat').map(o=>o.company_id)).size,
    overdue:followups.filter(f=>today&&f.due_date<today).length};
}
