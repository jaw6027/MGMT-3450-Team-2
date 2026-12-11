import {readFileSync,readdirSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
export function workbookSnapshots(directory,workbookPath){
  if(directory instanceof URL)directory=fileURLToPath(directory);
  const names=readdirSync(directory).filter(n=>/^[\dTZ.-]+-[a-f0-9]{8}\.json$/.test(n)).sort().reverse();
  const snapshots=names.map(n=>JSON.parse(readFileSync(join(directory,n),'utf8')));
  let currentHash=null;
  try{currentHash=createHash('sha256').update(readFileSync(workbookPath)).digest('hex');}catch{}
  return {snapshots,currentHash,checkedAt:new Date().toISOString()};
}
