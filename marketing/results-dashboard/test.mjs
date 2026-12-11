import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,copyFileSync,readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {customerSnapshot} from './customers.mjs';
import {createHash} from 'node:crypto';
import {saveWorkbookSnapshot} from './save-workbook-snapshot.mjs';
import {workbookSnapshots} from './snapshots.mjs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createApp} from './server.mjs';
import {totals,validate,toCSV,customerResults} from './model.mjs';
const fixture={date:'2026-12-10',channel:'Instagram',campaign:'Test only',spend:100,impressions:1000,clicks:20,inquiries:5};
test('empty and missing results remain unknown; measured zero stays zero',()=>{
  assert.equal(totals([]).spend,null);
  assert.equal(totals([validate({...fixture,spend:'',clicks:0})]).spend,null);
  assert.equal(totals([validate({...fixture,clicks:0})]).clicks,0);
});
test('weighted rates use matching reported inputs and totals avoid currency rounding errors',()=>{
  const t=totals([validate({...fixture,spend:0.1,impressions:100,clicks:10}),validate({...fixture,spend:0.2,impressions:900,clicks:9}),validate({...fixture,impressions:1000,clicks:''})]);
  assert.equal(t.spend,100.3);assert.equal(t.ctr.value,1.9);assert.equal(t.ctr.coverage,2);
  assert.equal(totals([validate({...fixture,inquiries:0})]).cpl.value,null);
});
test('invalid dates, negative values, noninteger counts and infinite amounts are rejected',()=>{
  for(const patch of [{date:'2026-02-30'},{date:'bad'},{spend:-1},{clicks:1.5},{revenue:Infinity},{channel:'Facebook'},{campaign:''}]) assert.throws(()=>validate({...fixture,...patch}));
});
test('CSV handles commas, quotes, line breaks, missing values and formula injection',()=>{
  const csv=toCSV([validate({...fixture,campaign:'=SUM(A1)',notes:'One, "two"\nthree'})]);
  assert.ok(csv.includes('"\'=SUM(A1)"'));assert.ok(csv.includes('"One, ""two""\nthree"'));assert.ok(csv.includes('""'));
});
async function listen(server){await new Promise(r=>server.listen(0,'127.0.0.1',r));return 'http://127.0.0.1:'+server.address().port;}
async function close(server){server.closeAllConnections();await new Promise(r=>server.close(r));}
test('CRUD persists across restart and stale writes cannot overwrite newer edits',async()=>{
  const folder=mkdtempSync(join(tmpdir(),'saif-dashboard-'));const dbPath=join(folder,'records.sqlite');let server=createApp({dbPath});let base=await listen(server);
  const request=async(path,method,data)=>fetch(base+path,{method,headers:{'Content-Type':'application/json'},body:data?JSON.stringify(data):undefined});
  try {
    const added=await request('/api/records','POST',fixture);assert.equal(added.status,201);const record=await added.json();
    const update=await request('/api/records/'+record.id,'PUT',{...record,spend:175});assert.equal(update.status,200);const changed=await update.json();
    assert.equal((await request('/api/records/'+record.id,'PUT',{...record,spend:999})).status,409);
    assert.equal((await request('/api/records/'+record.id,'DELETE',{revision:1})).status,409);
    await close(server);server=createApp({dbPath});base=await listen(server);
    const rows=await(await request('/api/records','GET')).json();assert.equal(rows[0].spend,175);assert.equal(totals(rows).spend,175);
    assert.equal((await request('/api/records/'+record.id,'DELETE',{revision:changed.revision})).status,200);
    assert.equal((await(await request('/api/records','GET')).json()).length,0);
  }finally{await close(server);rmSync(folder,{recursive:true,force:true});}
});
test('server validates requests, serves assets, and blocks cross-origin mutations',async()=>{
  const server=createApp({dbPath:':memory:'});const base=await listen(server);
  try{
    for(const path of ['/','/style.css','/app.js','/model.mjs'])assert.equal((await fetch(base+path)).status,200);
    assert.equal((await fetch(base+'/../package.json')).status,404);
    assert.equal((await fetch(base+'/api/records',{method:'POST',body:JSON.stringify({...fixture,spend:-1})})).status,400);
    assert.equal((await fetch(base+'/api/records',{method:'POST',headers:{Origin:'https://example.com'},body:JSON.stringify(fixture)})).status,403);
  }finally{await close(server);}
});
test('changes emit live events for other open dashboards',async()=>{
  const server=createApp({dbPath:':memory:'});const base=await listen(server);const abort=new AbortController();
  try{
    const response=await fetch(base+'/api/events',{signal:abort.signal});const reader=response.body.getReader();await reader.read();
    await fetch(base+'/api/records',{method:'POST',body:JSON.stringify(fixture)});
    const event=await reader.read();assert.match(new TextDecoder().decode(event.value),/data: changed/);
    abort.abort();
  }finally{abort.abort();await close(server);}
});

test('automotive metadata and expanded marketing channels survive validation and export',()=>{
  const row=validate({...fixture,channel:'Email',segment:'Motorsport',objective:'Drawing/RFQ requests'});
  assert.equal(row.segment,'Motorsport');assert.ok(toCSV([row]).includes('Drawing/RFQ requests'));
  assert.equal(validate(fixture).segment,'');
});

test('customer filters separate training activity, apply qualification gates and keep currencies separate',()=>{
  const snapshot={companies:[{company_id:1,company_name:'Real shop',stage:'Prospect',buyer_verified:1,cnc_outsourcing_confirmed:1,capability_fit_confirmed:1},{company_id:2,company_name:'Training shop',is_simulated:1}],rfqs:[],quotes:[],followups:[{company_id:1,status:'Open',due_date:'2026-01-01',is_simulated:0}],orders:[{company_id:1,status:'Booked',currency:'USD',revenue:100,is_simulated:0},{company_id:1,status:'Shipped',order_type:'Repeat',currency:'EUR',revenue:50,is_simulated:0},{company_id:1,status:'Cancelled',currency:'USD',revenue:900,is_simulated:0},{company_id:1,status:'Booked',currency:'USD',revenue:999,is_simulated:1},{company_id:2,status:'Shipped',currency:'USD',revenue:500,is_simulated:1}]};
  const real=customerResults(snapshot,{today:'2026-12-10'});
  assert.equal(real.companies.length,1);assert.equal(real.qualified,1);assert.equal(real.overdue,1);assert.equal(real.repeat,1);assert.deepEqual(real.booked,{USD:100,EUR:50});
  assert.deepEqual(customerResults(snapshot,{search:'no match'}).booked,{});
  assert.equal(customerResults(snapshot,{scope:'training'}).booked.USD,500);
  assert.equal(customerResults(snapshot,{stage:'Trial order'}).orders.length,0);
});

test('customer API reads fresh database changes without altering the shared source',async()=>{
  const original=new URL('../../customer-management/saif_customer_management.sqlite',import.meta.url);
  const before=readFileSync(original);const folder=mkdtempSync(join(tmpdir(),'saif-customer-'));const copy=join(folder,'customers.sqlite');copyFileSync(original,copy);
  const server=createApp({dbPath:':memory:',customerPath:copy});const base=await listen(server);
  try{
    const first=await(await fetch(base+'/api/customers')).json();assert.ok(first.companies.length>0);
    const id=first.companies[0].company_id;
    const writer=new DatabaseSync(copy);writer.prepare('UPDATE companies SET company_name=? WHERE company_id=?').run('QA automotive account',id);writer.close();
    const second=await(await fetch(base+'/api/customers')).json();assert.ok(second.companies.some(c=>c.company_name==='QA automotive account'));
    assert.equal((await fetch(base+'/api/customers',{method:'POST',body:'{}'})).status,404);
    assert.ok(customerSnapshot(copy).orders.some(o=>o.is_simulated));
    assert.deepEqual(readFileSync(original),before);
  }finally{await close(server);rmSync(folder,{recursive:true,force:true});}
});

test('missing customer database returns an actionable error',async()=>{
  const server=createApp({dbPath:':memory:',customerPath:join(tmpdir(),'does-not-exist-saif','missing.sqlite')});const base=await listen(server);
  try{const res=await fetch(base+'/api/customers');assert.equal(res.status,503);assert.match((await res.json()).error,/unavailable/);}finally{await close(server);}
});

test('saved workbook summary preserves provenance, uncached formulas and frozen values',()=>{
  const folder=new URL('workbook-snapshots/',import.meta.url);
  const result=workbookSnapshots(folder,new URL('../../customer-management/saif_customer_management.xlsx',import.meta.url));
  assert.ok(result.snapshots.length>0);
  const saved=result.snapshots[0];
  assert.equal(createHash('sha256').update(readFileSync(new URL(saved.source.workbookFile,folder))).digest('hex'),saved.source.sha256);
  const formulas=saved.sheets.flatMap(s=>s.rows.flat()).filter(c=>c.formula);
  assert.ok(formulas.length>0);assert.ok(formulas.every(c=>c.value!==null||c.status==='uncalculated'));
  assert.equal(saved.summaries.real.orders,0);assert.equal(saved.summaries.training.booked.USD,6250);
});

test('archive API discovers captures, compares changed source and restricts downloads',async()=>{
  const folder=mkdtempSync(join(tmpdir(),'saif-archive-'));const source=join(folder,'source.xlsx');
  const {writeFileSync}=await import('node:fs');writeFileSync(source,'original');
  const id='2026-12-10T00-00-00-000Z-12345678';
  const saved={id,capturedAt:'2026-12-10T00:00:00Z',source:{sha256:createHash('sha256').update('original').digest('hex')}};
  writeFileSync(join(folder,id+'.json'),JSON.stringify(saved));
  const server=createApp({dbPath:':memory:',snapshotDirectory:folder,workbookPath:source});const base=await listen(server);
  try{
    const first=await(await fetch(base+'/api/workbook-snapshots')).json();assert.equal(first.currentHash,saved.source.sha256);
    writeFileSync(source,'new saved workbook');
    const second=await(await fetch(base+'/api/workbook-snapshots')).json();assert.notEqual(second.currentHash,saved.source.sha256);assert.deepEqual(second.snapshots,first.snapshots);
    const nextId='2026-12-11T00-00-00-000Z-12345678';writeFileSync(join(folder,nextId+'.json'),JSON.stringify({...saved,id:nextId}));
    assert.equal((await(await fetch(base+'/api/workbook-snapshots')).json()).snapshots.length,2);
    assert.equal((await fetch(base+'/workbook-snapshots/'+id+'.json')).status,200);
    assert.equal((await fetch(base+'/workbook-snapshots/source.xlsx')).status,404);
    assert.equal((await fetch(base+'/workbook-snapshots/2026-01-01T00-00-00-000Z-12345678.xlsx')).status,404);
  }finally{await close(server);rmSync(folder,{recursive:true,force:true});}
});

test('new captures are immutable and preserve the original workbook bytes',{skip:!process.env.SAIF_PYTHON},async()=>{
  const folder=mkdtempSync(join(tmpdir(),'saif-capture-'));const sourcePath=new URL('../../customer-management/saif_customer_management.xlsx',import.meta.url);const original=readFileSync(sourcePath);
  try{
    const options={sourcePath,directory:folder,now:new Date('2026-12-10T12:00:00Z')};
    const saved=await saveWorkbookSnapshot(options);
    assert.deepEqual(readFileSync(join(folder,saved.source.workbookFile)),original);
    await assert.rejects(saveWorkbookSnapshot(options),/EEXIST/);
    assert.deepEqual(readFileSync(sourcePath),original);
    assert.equal(saved.summaries.training.orders,1);
  }finally{rmSync(folder,{recursive:true,force:true});}
});
