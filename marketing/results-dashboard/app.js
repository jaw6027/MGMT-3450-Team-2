import {totals,toCSV,metrics} from './model.mjs';
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=n=>n==null?'—':new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:2}).format(n);
const number=n=>n==null?'—':new Intl.NumberFormat('en-US',{maximumFractionDigits:0}).format(n);
let records=[],editing=null,visible=[],refreshRunning=false,refreshQueued=false;
async function api(path,method='GET',data){const res=await fetch(path,{method,headers:{'Content-Type':'application/json'},signal:AbortSignal.timeout(8000),...(data?{body:JSON.stringify(data)}:{})});const result=await res.json();if(!res.ok)throw Error(result.error||'Unable to save.');return result;}
async function refresh(){if(refreshRunning){refreshQueued=true;return;}refreshRunning=true;try{const latest=await api('/api/records');records=latest;$('updated').textContent=`Updated ${new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit'})}`;$('error').hidden=true;render();}catch(e){$('updated').textContent='STALE · last refresh failed';$('error').textContent=e.message+' Check that the dashboard server is running. Displayed results may be stale.';$('error').hidden=false;}finally{refreshRunning=false;if(refreshQueued){refreshQueued=false;refresh();}}}
function render(){
  const query=$('search').value.trim().toLowerCase();
  visible=records.filter(r=>(!$('from').value||r.date>=$('from').value)&&(!$('through').value||r.date<=$('through').value)&&(!$('channel').value||r.channel===$('channel').value)&&(!query||`${r.campaign} ${r.creative} ${r.segment||''} ${r.objective||''}`.toLowerCase().includes(query))).sort((a,b)=>b.date.localeCompare(a.date));
  const t=totals(visible);
  const cards=[['Ad spend',money(t.spend),'Reported campaign investment'],['Impressions',number(t.impressions),'Total displays · not unique reach'],['Link clicks',number(t.clicks),'Clicks to your destination'],['Inquiries',number(t.inquiries),'Buyer requests and RFQ interest'],['Qualified inquiries',number(t.qualified),'Verified automotive CNC fit'],['Click-through rate',t.ctr.value==null?'—':t.ctr.value.toFixed(2)+'%',`${t.ctr.coverage}/${visible.length} records have both inputs`],['Cost per inquiry',money(t.cpl.value),`${t.cpl.coverage}/${visible.length} records have both inputs`],['Attributed revenue',money(t.revenue),'Revenue entered by your team']];
  $('kpis').innerHTML=cards.map(([label,value,note])=>`<article class="kpi"><label>${label}</label><strong>${value}</strong><small>${note}</small></article>`).join('');
  $('count').textContent=visible.length;
  $('rows').innerHTML=visible.map(r=>`<tr><td><strong>${esc(r.campaign)}</strong><small>${esc(r.date)}${r.creative?' · '+esc(r.creative):''}${r.segment?' · '+esc(r.segment):''}</small></td><td><span class="pill ${r.channel==='LinkedIn'?'linkedin':''}">${esc(r.channel)}</span></td><td>${money(r.spend)}</td><td>${number(r.impressions)}</td><td>${number(r.clicks)}</td><td>${number(r.inquiries)}</td><td>${number(r.qualified)}</td><td>${money(r.revenue)}</td><td><button data-edit="${esc(r.id)}" aria-label="Edit ${esc(r.campaign)}">Edit</button></td></tr>`).join('');
  $('empty').hidden=visible.length>0;
  if(!visible.length) $('empty').innerHTML=records.length?'No records match these filters.<br><span>Try resetting the date, channel, or campaign filters.</span>':'Start with your first campaign record.<br><span>Add real results from LinkedIn, Instagram, or your sales team to see the totals here.</span>';
  $('coverage').textContent=`${visible.length} of ${records.length} records shown · Meetings ${number(t.meetings)} · Quotes ${number(t.quotes)} · Rates use paired inputs only.`;
  const channels=['LinkedIn','Email','Website','Instagram','Trade show','Other'];
  const stats=channels.map(channel=>({channel,t:totals(visible.filter(r=>r.channel===channel))}));
  const max=Math.max(1,...stats.map(s=>s.t.inquiries||0));
  $('channels').innerHTML=stats.map(s=>`<div class="channel-row"><div class="channel-top"><strong>${s.channel}</strong><span>${number(s.t.inquiries)} inquiries</span></div><div class="meter"><span style="width:${(s.t.inquiries||0)/max*100}%"></span></div><small>${money(s.t.spend)} spent · ${number(s.t.qualified)} qualified</small></div>`).join('');
  drawChart();
}
function drawChart(){
  const metric=$('chartMetric').value,groups=new Map();
  for(const r of visible)if(r[metric]!=null)groups.set(r.date,(groups.get(r.date)||0)+r[metric]);
  const data=[...groups].sort(([a],[b])=>a.localeCompare(b));
  if(!data.length){$('chart').innerHTML='<p class="empty"><span>No reported values in this view yet.</span></p>';return;}
  // Aggregate into calendar months when the date series is long; retain every value.
  let points=data;if(data.length>14){const months=new Map();for(const [d,v]of data)months.set(d.slice(0,7),(months.get(d.slice(0,7))||0)+v);points=[...months];}
  const W=560,H=200,left=52,right=12,top=18,bottom=34,chartH=H-top-bottom;
  const max=Math.max(1,...points.map(([,v])=>v)),step=(W-left-right)/points.length;
  let svg=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(metric)} by reporting date; hover bars for exact values"><title>${esc(metric)} by reporting date</title>`;
  for(let i=0;i<4;i++){const y=top+chartH*i/3;svg+=`<line class="grid" x1="${left}" x2="${W-right}" y1="${y}" y2="${y}"/><text x="${left-8}" y="${y+4}" text-anchor="end">${new Intl.NumberFormat('en',{notation:'compact',maximumFractionDigits:1}).format(max*(1-i/3))}</text>`;}
  points.forEach(([d,v],i)=>{const h=v/max*chartH,x=left+i*step+step*.2,y=top+chartH-h;svg+=`<rect class="bar" x="${x}" y="${y}" width="${step*.6}" height="${Math.max(h,1)}" rx="3"><title>${d}: ${metric==='spend'?money(v):number(v)}</title></rect>`;if(points.length<10||i%Math.ceil(points.length/8)===0)svg+=`<text x="${x+step*.3}" y="${H-12}" text-anchor="middle">${d.length===10?d.slice(5):d}</text>`;});
  $('chart').innerHTML=svg+'</svg>';
}
function openEditor(record=null){editing=record?{...record}:null;$('recordForm').reset();$('formError').hidden=true;$('formTitle').textContent=record?'Edit result':'Add a result';$('remove').hidden=!record;for(const key of ['date','channel','campaign','creative','notes','segment','objective',...metrics])if(record)$('recordForm').elements[key].value=record[key]??'';if(!record){const d=new Date();$('recordForm').elements.date.value=`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;}$('editor').showModal();}
$('add').onclick=()=>openEditor();$('close').onclick=$('cancel').onclick=()=>$('editor').close();
$('rows').onclick=e=>{const b=e.target.closest('[data-edit]');if(b)openEditor(records.find(r=>r.id===b.dataset.edit));};
for(const id of ['from','through','channel','search'])$(id).addEventListener('input',render);
$('chartMetric').onchange=drawChart;
$('clear').onclick=()=>{for(const id of ['from','through','channel','search'])$(id).value='';render();};
$('recordForm').onsubmit=async e=>{e.preventDefault();$('save').disabled=true;try{const data=Object.fromEntries(new FormData(e.target));if(editing)data.revision=editing.revision;await api('/api/records'+(editing?'/'+editing.id:''),editing?'PUT':'POST',data);$('editor').close();await refresh();}catch(error){$('formError').textContent=error.message;$('formError').hidden=false;}finally{$('save').disabled=false;}};
$('remove').onclick=async()=>{if(!confirm('Delete this campaign record? This removes its results from the totals.'))return;$('remove').disabled=true;try{await api('/api/records/'+editing.id,'DELETE',{revision:editing.revision});$('editor').close();await refresh();}catch(e){$('formError').textContent=e.message;$('formError').hidden=false;}finally{$('remove').disabled=false;}};
$('export').onclick=()=>{const url=URL.createObjectURL(new Blob([toCSV(visible)],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='saif-marketing-results.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
const events=new EventSource('/api/events');events.onopen=()=>{$('connection').textContent='Campaign updates connected';$('connection').classList.add('live');refresh();};events.onmessage=refresh;events.onerror=()=>{$('connection').textContent='Reconnecting…';$('connection').classList.remove('live');};
await refresh();

// Poll as a fallback for missed events and edits made outside this API.
setInterval(()=>{if(!document.hidden)refresh();},5000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
window.addEventListener('focus',refresh);
