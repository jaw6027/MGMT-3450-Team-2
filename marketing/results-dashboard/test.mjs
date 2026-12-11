import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createApp} from './server.mjs';
import {totals,validate,toCSV} from './model.mjs';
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
