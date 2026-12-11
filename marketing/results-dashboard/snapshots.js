const $=id=>document.getElementById(id);
const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let archive=null,lastError='';
function render(){
  if(!archive)return;
  const snapshot=archive.snapshots.find(s=>s.id===$('snapshotDate').value);
  $('snapshotContent').hidden=!snapshot;
  if(!snapshot){$('snapshotStatus').textContent='No saved workbook snapshots yet. Run the capture command in the dashboard instructions.';return;}
  const matches=archive.currentHash===snapshot.source.sha256;
  $('snapshotStatus').textContent=`FROZEN SNAPSHOT · Captured ${new Date(snapshot.capturedAt).toLocaleString()}. ${archive.currentHash?(matches?'Source workbook still matches this snapshot.':'Source workbook differs from this snapshot; capture again for a newer summary.'):'Source workbook unavailable for comparison.'} Checked ${new Date(archive.checkedAt).toLocaleTimeString()}.${lastError?' Snapshot refresh failed; archive status is stale.':''}`;
  $('snapshotStatus').classList.toggle('stale',Boolean(lastError));
  const scope=$('snapshotScope').value,r=snapshot.summaries[scope];
  const amounts=Object.entries(r.booked).map(([c,n])=>`${escape(c)} ${Number(n).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2})}`).join('<br>')||'—';
  const metrics=[['Accounts',r.accounts],['Qualified buyers',r.qualified],['RFQs',r.rfqs],['Quotes',r.quotes],['Booked orders',r.orders],['Booked value',amounts],['Repeat buyers',r.repeat],['Overdue tasks',r.overdue]];
  $('snapshotKpis').innerHTML=metrics.map(([label,value])=>`<article class="kpi"><label>${label}</label><strong>${value}</strong><small>${scope==='training'?'Training only':'Real activity only'} · saved at capture</small></article>`).join('');
  $('snapshotNote').textContent=`${snapshot.note} Overdue tasks use ${snapshot.asOf} (UTC capture date). These totals are computed from saved workbook records; they are separate from Excel formula caches and live SQLite totals.`;
  $('snapshotDownload').href='/workbook-snapshots/'+snapshot.source.workbookFile;
  $('snapshotJson').href='/workbook-snapshots/'+snapshot.id+'.json';
  $('snapshotSource').textContent=`Source: ${snapshot.source.path} · SHA-256 ${snapshot.source.sha256}`;
  $('snapshotSheets').innerHTML=snapshot.sheets.map(sheet=>`<details class="panel snapshot-sheet" ${sheet.name==='Dashboard'?'open':''}><summary>${escape(sheet.name)} — saved cells, including training labels</summary><div class="table-wrap"><table><tbody>${sheet.rows.map((row,i)=>`<tr>${row.map(cell=>{const tag=i?'td':'th',display=cell.status==='uncalculated'?'Not calculated in saved workbook':cell.value??'—';return `<${tag} class="${cell.status==='uncalculated'||cell.status==='error'?'uncalculated':''}" title="${escape(cell.cell+(cell.formula?' · '+cell.formula:''))}">${escape(display)}${cell.status==='cached'?'<small>Saved formula cache</small>':''}</${tag}>`;}).join('')}</tr>`).join('')}</tbody></table></div></details>`).join('');
}
async function refresh(){
  try{
    const res=await fetch('/api/workbook-snapshots',{signal:AbortSignal.timeout(8000)});const data=await res.json();if(!res.ok)throw Error(data.error);
    archive=data;lastError='';const selected=$('snapshotDate').value;
    $('snapshotDate').innerHTML=data.snapshots.map(s=>`<option value="${escape(s.id)}">${escape(new Date(s.capturedAt).toLocaleString())}</option>`).join('');
    if(data.snapshots.some(s=>s.id===selected))$('snapshotDate').value=selected;
    render();
  }catch(e){lastError=e.message;$('snapshotStatus').textContent=lastError+' Previously loaded snapshots, if shown, remain frozen; source-match status is stale.';$('snapshotStatus').classList.add('stale');}
}
$('snapshotDate').onchange=$('snapshotScope').onchange=render;
$('snapshotRefresh').onclick=refresh;
document.addEventListener('dashboard-view',e=>{if(e.detail==='snapshots')refresh();});
setInterval(()=>{if(!$('snapshotView').hidden&&!document.hidden)refresh();},5000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!$('snapshotView').hidden)refresh();});
