import http from 'node:http';
import {DatabaseSync} from 'node:sqlite';
import {mkdirSync, readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {join, dirname, resolve} from 'node:path';
import {randomUUID} from 'node:crypto';
import {validate} from './model.mjs';
import {customerSnapshot} from './customers.mjs';
import {workbookSnapshots} from './snapshots.mjs';

export function createApp({dbPath=join(dirname(fileURLToPath(import.meta.url)),'data','results.sqlite'),customerPath=fileURLToPath(new URL('../../customer-management/saif_customer_management.sqlite',import.meta.url)),workbookPath=fileURLToPath(new URL('../../customer-management/saif_customer_management.xlsx',import.meta.url)),snapshotDirectory=fileURLToPath(new URL('workbook-snapshots/',import.meta.url))}={}) {
  if(dbPath!==':memory:') mkdirSync(dirname(dbPath),{recursive:true});
  const db=new DatabaseSync(dbPath);
  db.exec('PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, data TEXT NOT NULL)');
  const clients=new Set();
  const list=()=>db.prepare('SELECT * FROM records ORDER BY rowid DESC').all().map(r=>({...JSON.parse(r.data),id:r.id,revision:r.revision}));
  const notify=()=>{for(const res of clients) res.write('data: changed\n\n');};
  const server=http.createServer(async(req,res)=>{
    const url=new URL(req.url,'http://localhost');
    const send=(status,data)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(data));};
    if(req.headers.origin && req.headers.origin!==`http://${req.headers.host}`) return send(403,{error:'Cross-origin requests are not allowed.'});
    try {
      if(url.pathname==='/api/events' && req.method==='GET') {
        res.writeHead(200,{'Content-Type':'text/event-stream','Cache-Control':'no-cache','Connection':'keep-alive'});res.write(': connected\n\n'); clients.add(res);req.on('close',()=>clients.delete(res));return;
      }
      if(url.pathname==='/api/records' && req.method==='GET') return send(200,list());
      if(url.pathname==='/api/workbook-snapshots' && req.method==='GET') {
        try{return send(200,workbookSnapshots(snapshotDirectory,workbookPath));}
        catch{return send(503,{error:'Workbook snapshots unavailable. Run the snapshot capture command.'});}
      }
      const download=url.pathname.match(/^\/workbook-snapshots\/([\dTZ.-]+-[a-f0-9]{8}\.(?:xlsx|json))$/);
      if(download && req.method==='GET'){
        let bytes;try{bytes=readFileSync(join(snapshotDirectory,download[1]));}catch{return send(404,{error:'Snapshot not found.'});}
        res.writeHead(200,{'Content-Type':download[1].endsWith('.xlsx')?'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':'application/json','Content-Disposition':`attachment; filename="${download[1]}"`,'X-Content-Type-Options':'nosniff'});return res.end(bytes);
      }
      if(url.pathname==='/api/customers' && req.method==='GET') {
        try {return send(200,customerSnapshot(customerPath));}
        catch {return send(503,{error:'Customer database unavailable. Check the customer-management SQLite file, then refresh.'});}
      }
      if(url.pathname.startsWith('/api/records') && ['POST','PUT','DELETE'].includes(req.method)) {
        let body=''; for await (const part of req) {body+=part; if(body.length>32000) return send(413,{error:'Record is too large.'});}
        let input;try{input=JSON.parse(body);}catch{return send(400,{error:'Invalid JSON.'});}
        if(req.method==='POST' && url.pathname==='/api/records') {
          const data=validate(input);const id=randomUUID();
          db.prepare('INSERT INTO records VALUES (?,1,?)').run(id,JSON.stringify(data));notify();return send(201,{...data,id,revision:1});
        }
        const match=url.pathname.match(/^\/api\/records\/([a-z0-9-]+)$/);
        if(!match) return send(404,{error:'Record not found.'});
        const id=match[1];const existing=db.prepare('SELECT revision FROM records WHERE id=?').get(id);
        if(!existing) return send(404,{error:'This record has already been deleted.'});
        if(existing.revision!==input.revision) return send(409,{error:'Someone changed this record. Reload the records and reopen it before saving.'});
        if(req.method==='DELETE') {db.prepare('DELETE FROM records WHERE id=?').run(id);notify();return send(200,{deleted:true});}
        const data=validate(input);const revision=existing.revision+1;
        db.prepare('UPDATE records SET data=?, revision=? WHERE id=?').run(JSON.stringify(data),revision,id);notify();return send(200,{...data,id,revision});
      }
      const files={'/':'index.html','/app.js':'app.js','/style.css':'style.css','/model.mjs':'model.mjs','/customers.js':'customers.js','/snapshots.js':'snapshots.js'};
      if(req.method!=='GET' || !files[url.pathname]) return send(404,{error:'Not found.'});
      const name=files[url.pathname];res.writeHead(200,{'Content-Type':name.endsWith('html')?'text/html; charset=utf-8':name.endsWith('css')?'text/css':'text/javascript','Cache-Control':'no-cache','X-Content-Type-Options':'nosniff'});
      res.end(readFileSync(new URL(name,import.meta.url)));
    }catch(error){send(400,{error:error.message});}
  });
  const timer=setInterval(()=>{for(const res of clients)res.write(': heartbeat\n\n');},20000);timer.unref();
  server.on('close',()=>{clearInterval(timer);db.close();});
  return server;
}
if(process.argv[1] && fileURLToPath(import.meta.url)===resolve(process.argv[1])) {
  const port=Number(process.env.PORT||3450);const host=process.env.HOST||'127.0.0.1';
  createApp().listen(port,host,()=>console.log(`SAIF results dashboard: http://${host}:${port}`));
}
