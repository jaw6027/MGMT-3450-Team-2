import {customerResults} from './model.mjs';
const $=id=>document.getElementById(id);
const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let snapshot=null,view='marketing',loading=false;
function switchView(next){
  view=next;
  $('marketingView').hidden=view!=='marketing';$('customerView').hidden=view!=='customers';
  for(const [id,active]of [['marketingTab',view==='marketing'],['customersTab',view==='customers']]){
    $(id).classList.toggle('active',active);$(id).setAttribute('aria-pressed',String(active));
  }
  if(view==='customers')refresh();
}
$('marketingTab').onclick=()=>switchView('marketing');$('customersTab').onclick=()=>switchView('customers');
function render(){
  if(!snapshot)return;
  const d=new Date(),today=`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
  const result=customerResults(snapshot,{scope:$('customerScope').value,stage:$('customerStage').value,search:$('customerSearch').value.trim(),today});
  const {companies,rfqs,quotes,orders,booked,qualified,repeat,overdue}=result;
  const money=Object.entries(booked).map(([currency,value])=>`${escape(currency)} ${new Intl.NumberFormat('en-US',{maximumFractionDigits:2,minimumFractionDigits:2}).format(value)}`).join('<br>')||'—';
  const cards=[['Accounts in view',companies.length,'Prospects and customers'],['Qualified buyers',qualified,'All three fit gates confirmed'],['RFQs received',rfqs.length,'Linked drawing requests'],['Quotes',quotes.length,'Excludes replaced / withdrawn'],['Booked orders',orders.length,'Includes shipped · excludes cancelled'],['Booked value',money,'All-time order value, by currency'],['Repeat buyers',repeat,'Unique accounts with repeat orders'],['Overdue follow-ups',overdue,'Open tasks before today']];
  $('customerKpis').innerHTML=cards.map(([label,value,note])=>`<article class="kpi"><label>${label}</label><strong>${value}</strong><small>${note}</small></article>`).join('');
  $('customerCount').textContent=`(${companies.length})`;
  const stages=new Map();for(const c of companies){const stage=c.stage||'Prospect';stages.set(stage,(stages.get(stage)||0)+1);}
  $('customerFunnel').innerHTML=[...stages].map(([stage,n])=>`<div class="channel-row"><div class="channel-top"><strong>${escape(stage)}</strong><span>${n} accounts</span></div><div class="meter"><span style="width:${n/Math.max(1,companies.length)*100}%"></span></div></div>`).join('')||'<p class="form-help">No accounts in this view.</p>';
  $('customerRows').innerHTML=companies.map(c=>{
    const tasks=result.followups.filter(f=>f.company_id===c.company_id).sort((a,b)=>a.due_date.localeCompare(b.due_date));
    const task=tasks[0],due=task?.due_date||c.next_action_date;
    return `<tr><td><strong>${escape(c.company_name)}</strong><small>${escape([c.city,c.state].filter(Boolean).join(', ')||'Location unconfirmed')}</small></td><td><span class="pill">${escape(c.stage||'Prospect')}</span><small>${escape(c.verification_status)}</small></td><td>${escape(c.potential_cnc_work||'Discovery needed')}</td><td>${escape(c.owner||'Unassigned')}<small>${escape(task?.task||c.next_action||'Confirm buyer and CNC requirement')}</small></td><td class="${due&&due<today?'overdue':''}">${escape(due||'Not scheduled')}</td></tr>`;
  }).join('');
  $('customerEmpty').hidden=companies.length>0;
  $('customerStatus').textContent=`${$('customerScope').value==='training'?'TRAINING ONLY · fictional sales and customer outcomes.':'Real activity · simulated accounts and transactions excluded. Prospects remain unverified unless recorded otherwise.'} All-time results; independent of marketing filters. Read ${new Date(snapshot.readAt).toLocaleTimeString()}.`;
}
async function refresh(){
  if(loading)return;loading=true;
  try{
    const response=await fetch('/api/customers');const data=await response.json();if(!response.ok)throw Error(data.error);
    snapshot=data;
    const selected=$('customerStage').value;
    $('customerStage').innerHTML='<option value="">All stages</option>'+[...new Set(snapshot.companies.map(c=>c.stage||'Prospect'))].sort().map(s=>`<option>${escape(s)}</option>`).join('');
    $('customerStage').value=selected;render();
  }catch(e){$('customerStatus').textContent=e.message+' Previously loaded results, if shown, are stale.';}
  finally{loading=false;}
}
for(const id of ['customerScope','customerStage','customerSearch'])$(id).addEventListener('input',render);
$('customerRefresh').onclick=refresh;
setInterval(()=>{if(view==='customers'&&!document.hidden)refresh();},15000);
