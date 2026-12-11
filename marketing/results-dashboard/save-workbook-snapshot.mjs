import {readFile,writeFile,mkdir,stat} from 'node:fs/promises';
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {resolve} from 'node:path';
import {customerResults} from './model.mjs';

export async function saveWorkbookSnapshot({sourcePath=fileURLToPath(new URL('../../customer-management/saif_customer_management.xlsx',import.meta.url)),directory=fileURLToPath(new URL('workbook-snapshots/',import.meta.url)),python=process.env.SAIF_PYTHON||'python',now=new Date()}={}) {
  const info=await stat(sourcePath),bytes=await readFile(sourcePath);
  const sha256=createHash('sha256').update(bytes).digest('hex');
  const extracted=JSON.parse(execFileSync(python,[fileURLToPath(new URL('read-workbook.py',import.meta.url))],{input:bytes,maxBuffer:10000000,windowsHide:true}).toString());
  const capturedAt=now.toISOString(),asOf=capturedAt.slice(0,10);
  const summarize=scope=>{
    const r=customerResults(extracted.records,{scope,today:asOf});
    return {accounts:r.companies.length,qualified:r.qualified,rfqs:r.rfqs.length,quotes:r.quotes.length,orders:r.orders.length,booked:r.booked,repeat:r.repeat,overdue:r.overdue};
  };
  const id=capturedAt.replace(/[:.]/g,'-')+'-'+sha256.slice(0,8);
  const snapshot={schemaVersion:1,id,capturedAt,asOf,
    source:{path:'customer-management/saif_customer_management.xlsx',modifiedAt:info.mtime.toISOString(),sha256,workbookFile:id+'.xlsx'},
    note:'Frozen saved workbook values. Formula cells without caches remain uncalculated; no Excel recalculation performed. Workbook record summaries are computed at capture, not live. Real and simulated activity remain separate. Scenario dates may be fictional future dates.',
    summaries:{real:summarize('real'),training:summarize('training')},sheets:extracted.sheets};
  await mkdir(directory,{recursive:true});
  await writeFile(resolve(directory,id+'.xlsx'),bytes,{flag:'wx'});
  await writeFile(resolve(directory,id+'.json'),JSON.stringify(snapshot,null,2)+'\n',{flag:'wx'});
  return snapshot;
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)) {
  const pythonIndex=process.argv.indexOf('--python');
  const result=await saveWorkbookSnapshot(pythonIndex<0?{}:{python:process.argv[pythonIndex+1]});
  console.log(JSON.stringify({id:result.id,capturedAt:result.capturedAt,summaries:result.summaries}));
}
