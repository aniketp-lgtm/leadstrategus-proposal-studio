const $ = id => document.getElementById(id);
let current = null, dirty = false, toastTimer;
const categories={abm:'Account-based lead generation',event:'Event or tradeshow lead generation',combined:'Combined ABM and event lead generation',advisory:'Account intelligence and ongoing advisory',intelligence:'One-time account intelligence and data delivery'};
const titles = {create:'Create a proposal',library:'Saved proposals',settings:'Account',editor:'Proposal workspace'};
function toast(message){$('toast').textContent=message;$('toast').classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.remove('show'),6000)}
function busy(on,title,text){$('busy').classList.toggle('hidden',!on);if(title)$('busyTitle').textContent=title;if(text)$('busyText').textContent=text;const steps=$('lsBusySteps');if(steps)steps.classList.add('hidden')}
/* Generation stepper: maps the status message the server already sends on each poll to one of four stages. */
let busyStepIndex=0;
function busyStage(message,status){
 const m=String(message||'').toLowerCase();
 if(status==='completed'||m.includes('ready for review'))return 4;
 if(status==='awaiting_review'||/writ|draft/.test(m))return 3;
 if(m.includes('research'))return 2;
 if(m.includes('analys'))return 1;
 if(/read|waiting to start|starting/.test(m))return 0;
 return -1;
}
function busySteps(message,status){
 const list=$('lsBusySteps');if(!list)return;
 const next=busyStage(message,status);if(next>=0)busyStepIndex=next;
 const researchOff=sessionStorage.getItem('leadstrategus_active_job_research')==='0';
 [...list.children].forEach((item,i)=>{
  const skipped=researchOff&&i===2&&busyStepIndex!==2;
  item.classList.toggle('is-done',i<busyStepIndex&&!skipped);
  item.classList.toggle('is-current',i===busyStepIndex);
  item.classList.toggle('is-skipped',skipped);
  if(i===busyStepIndex)item.setAttribute('aria-current','step');else item.removeAttribute('aria-current');
  const note=item.querySelector('small');if(note)note.textContent=skipped?'Switched off':i<busyStepIndex?'Done':i===busyStepIndex?'In progress':'';
 });
 list.classList.remove('hidden');
}
const productionState={user:null,workspaces:[],workspaceId:null};
// On-page replacements for the browser's confirm() and prompt() boxes.
// uiConfirm resolves true/false; uiPrompt resolves the entered text, or null when cancelled.
// Escape and the Cancel button behave like Cancel in the native boxes.
const uiDialog=(()=>{
 let queue=Promise.resolve();
 function body(container,message,sections){
  for(const block of String(message||'').split('\n\n')){
   if(!block.trim())continue;const lines=block.split('\n');
   if(lines.every(x=>/^[✓!] /.test(x))){const list=document.createElement('ul');list.className='ls-dialog-checks';
    for(const line of lines){const item=document.createElement('li');item.className=line[0]==='✓'?'ok':'warn';item.textContent=line.slice(2);list.append(item)}container.append(list);continue;}
   const labelled=sections&&block.match(/^([A-Z][^:\n]{1,38}):\s?([\s\S]+)$/);
   if(labelled){const row=document.createElement('div');row.className='ls-dialog-row';const key=document.createElement('strong');key.textContent=labelled[1];const value=document.createElement('div');value.textContent=labelled[2].trim();row.append(key,value);container.append(row);continue;}
   const p=document.createElement('p');p.textContent=block;container.append(p);
  }
 }
 function open(options){
  return new Promise(resolve=>{
   const input=options.input!==undefined;
   if(typeof HTMLDialogElement!=='function'||!HTMLDialogElement.prototype.showModal){
    return resolve(input?window.prompt(options.message,options.input||''):window.confirm(options.message));
   }
   const dialog=document.createElement('dialog');dialog.className='ls-dialog'+(options.danger?' ls-dialog-danger':'');
   const form=document.createElement('form');form.method='dialog';form.noValidate=true;
   const kicker=document.createElement('p');kicker.className='step';kicker.textContent=options.kicker||(input?'YOUR INPUT':'PLEASE CONFIRM');
   const title=document.createElement('h3');title.textContent=options.title||'Are you sure?';title.id='lsDialogTitle';dialog.setAttribute('aria-labelledby','lsDialogTitle');
   const content=document.createElement('div');content.className='ls-dialog-body';content.id='lsDialogBody';body(content,options.message,options.sections);
   const collect=typeof options.build==='function'?options.build(content):null;
   if(!input)dialog.setAttribute('aria-describedby','lsDialogBody');
   form.append(kicker,title,content);
   let field=null;
   if(input){field=document.createElement('input');field.type=options.inputType||'text';field.value=options.input||'';field.placeholder=options.placeholder||'';field.maxLength=options.maxLength||2000;field.setAttribute('aria-labelledby','lsDialogBody');field.autocomplete='off';form.append(field);}
   const actions=document.createElement('div');actions.className='ls-dialog-actions';
   const cancel=document.createElement('button');cancel.type='button';cancel.className='secondary';cancel.textContent=options.cancelLabel||'Cancel';
   const accept=document.createElement('button');accept.type='submit';accept.className='primary';accept.textContent=options.confirmLabel||'OK';
   actions.append(cancel,accept);form.append(actions);dialog.append(form);document.body.append(dialog);
   let settled=false;
   const finish=value=>{if(settled)return;settled=true;if(dialog.open)dialog.close();dialog.remove();resolve(value);};
   form.addEventListener('submit',event=>{event.preventDefault();finish(input?field.value:collect?collect():true);});
   cancel.addEventListener('click',()=>finish(input?null:false));
   dialog.addEventListener('cancel',event=>{event.preventDefault();finish(input?null:false);});
   dialog.addEventListener('close',()=>finish(input?null:false));
   dialog.showModal();
   (input?field:options.danger?cancel:accept).focus();
  });
 }
 return options=>{const next=queue.then(()=>open(options));queue=next.catch(()=>{});return next;};
})();
// The questions a consultant answers before drafting: currency, price per service, what was agreed and open decisions.
function reviewQuestions(a){
 const services={abm:['abm'],event:['event'],combined:['abm','event'],advisory:['advisory'],intelligence:['intelligence']}[a.category_id]||[];
 const labels={abm:'Account-based lead generation',event:'Event or tradeshow lead generation',advisory:'Account intelligence and advisory',intelligence:'One-time data delivery'};
 const list=v=>Array.isArray(v)?v.filter(x=>typeof x==='string'&&x.trim()).slice(0,30):[];
 return container=>{
  const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  const box=el('section','ls-confirm');box.append(el('p','step','CONFIRM BEFORE DRAFTING'),el('p','ls-confirm-hint','Claude uses only what is in your notes or confirmed here. Leave a price blank and the proposal shows it as [TO CONFIRM].'));
  const field=(label,control)=>{const wrap=el('label','ls-confirm-field');wrap.append(el('span','',label),control);box.append(wrap);return control;};
  const currency=el('select');for(const c of ['','USD','INR','EUR','GBP','AED','AUD','SGD']){const o=el('option','',c||'Not decided yet');o.value=c;currency.append(o);}
  const stated=String(a.stated_currency||'').toUpperCase();currency.value=[...currency.options].some(o=>o.value&&stated.includes(o.value))?[...currency.options].find(o=>o.value&&stated.includes(o.value)).value:'';
  field('Currency for the whole proposal',currency);
  const prices={};for(const s of services){const input=el('input');input.type='text';input.maxLength=500;input.placeholder=s==='event'?'e.g. 5,500 per event':s==='intelligence'?'e.g. 1,00,000 for 300 accounts':'e.g. 3,000 per month for 3 months';prices[s]=field('Agreed price and duration: '+labels[s],input);}
  const ticks=[];const discussed=list(a.discussed_not_agreed);
  if(discussed.length){box.append(el('p','ls-confirm-label','Discussed but not agreed. Tick anything that was agreed.'));
   for(const item of discussed){const wrap=el('label','ls-confirm-tick');const cb=el('input');cb.type='checkbox';wrap.append(cb,el('span','',item));box.append(wrap);ticks.push([cb,item]);}}
  const answers=[];const open=list(a.open_decisions);
  if(open.length){box.append(el('p','ls-confirm-label','Open decisions. Answer any you can; the rest stay open.'));
   for(const q of open){const input=el('input');input.type='text';input.maxLength=1000;input.placeholder='Your decision (optional)';answers.push([field(q,input),q]);}}
  const notes=el('textarea');notes.rows=2;notes.maxLength=4000;notes.placeholder='Optional';field('Anything else Claude should know',notes);
  container.append(box);
  return()=>{const pricing={};for(const s in prices)if(prices[s].value.trim())pricing[s]=prices[s].value.trim();
   return {currency:currency.value,pricing,agreed:ticks.filter(t=>t[0].checked).map(t=>t[1]),decisions:answers.filter(x=>x[0].value.trim()).map(x=>({question:x[1].slice(0,500),answer:x[0].value.trim()})),notes:notes.value.trim()};};
 };
}
function uiConfirm(message,options={}){return uiDialog({...options,message});}
function uiPrompt(message,options={}){return uiDialog({...options,message,input:options.input||''});}

async function requestJson(path,method='GET',body){
 const response=await fetch(path,{method,credentials:'same-origin',cache:'no-store',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
 let value;try{value=await response.json()}catch{throw new Error('The application returned an unreadable response.')}
 if(!response.ok){if(response.status===401 && productionState.user && window.showSignIn)window.showSignIn('Your session has ended. Sign in again.');let message=value.detail||value.error||'Request failed.';if(typeof message!=='string')message='Please check your input and try again.';throw new Error(message)}
 return value;
}
async function waitForRevision(id){
 for(;;){const job=await requestJson('/api/jobs/'+encodeURIComponent(id));$('busyText').textContent=job.message||'Working on the proposal...';
  if(job.status==='completed')return requestJson('/api/proposals/'+encodeURIComponent(job.proposal_id));
  if(job.status==='failed')throw new Error(job.error||'Revision failed. The saved draft has not been overwritten.');
  await new Promise(resolve=>setTimeout(resolve,1500));
 }
}
async function api(path,body){
 if(path==='/api/generate'){
  if(!productionState.workspaceId)throw new Error('Create or select a workspace before generating.');
  return requestJson('/api/workspaces/'+encodeURIComponent(productionState.workspaceId)+'/generate','POST',body);
 }
 if(path==='/api/reference-proposals' && body===undefined)return (await requestJson(path)).references;
 if(path==='/api/proposals' && body===undefined){const x=await requestJson(path);return x.proposals.map(p=>({...p,updated:p.updated_at}));}
 const m=path.match(/^\/api\/proposal\/([0-9a-fA-F-]+)(?:\/(save|autosave|approve|revise|category|revise-section|versions|restore-version))?$/);
 if(!m)return requestJson(path,body===undefined?'GET':'POST',body);
 const id=m[1],action=m[2]||'',base='/api/proposals/'+encodeURIComponent(id);
 if(!action)return requestJson(base);
 if(action==='versions')return (await requestJson(base+'/versions')).versions.map(v=>({...v,created:v.created_at}));
 if(!current||current.id!==id)throw new Error('Reopen this proposal before making changes.');
 if(action==='save'||action==='autosave'){
  if(action==='autosave' && body.expected_body!==current.body)throw new Error('This proposal changed elsewhere. Copy your edits and reload.');
  if(body.body===current.body){const fresh=await requestJson(base);if(fresh.version!==current.version)throw new Error('This proposal changed elsewhere. Copy your edits and reload.');return action==='save'?fresh:{approved:fresh.approved};}
  const result=await requestJson(base+'/draft','PUT',{body:body.body,version:current.version});
  current.version=result.version;
  if(action==='autosave')return {approved:false};
  return requestJson(base);
 }
 if(action==='approve'){await requestJson(base+'/approve','POST',{version:current.version});return requestJson(base)}
 if(action==='restore-version'){await requestJson(base+'/restore-version','POST',{version:current.version,version_id:body.version_id});return requestJson(base)}
 const type={revise:'revision',category:'category_change','revise-section':'section_revision'}[action];
 if(type){const job=await requestJson(base+'/revision-jobs/'+type,'POST',{version:current.version,instructions:body.instructions||'',section:body.section||'',category:body.category||''});return waitForRevision(job.job_id)}
 throw new Error('Unsupported action.');
}
function page(name){if(dirty && name!=='editor'){uiConfirm('You have unsaved changes. Leave this proposal without saving?',{title:'Unsaved changes',confirmLabel:'Leave without saving',cancelLabel:'Stay here',danger:true}).then(leave=>{if(leave){dirty=false;page(name)}});return}dirty=false;document.querySelectorAll('.page').forEach(x=>x.classList.toggle('active',x.id===name));document.querySelectorAll('.nav').forEach(x=>x.classList.toggle('active',x.dataset.page===name));$('pageTitle').textContent=titles[name];if(name==='library')loadList();window.scrollTo(0,0)}
document.querySelectorAll('.nav').forEach(x=>x.onclick=()=>page(x.dataset.page));
async function loadSettings(){try{let s=await api('/api/settings');$('model').value=s.model;$('keyStatus').textContent=`Claude: ${s.claude_configured?'configured':'not configured'}  ·  SerpApi: ${s.serpapi_configured?'configured':'not configured'}`;}catch(e){toast(e.message)}}
$('saveSettings').onclick=async()=>{try{await api('/api/settings',{anthropic_key:$('claudeKey').value,serpapi_key:$('serpKey').value,model:$('model').value});$('claudeKey').value='';$('serpKey').value='';await loadSettings();toast('Settings saved on this computer.')}catch(e){toast(e.message)}};
/* Notes box: compact when empty, grows with the text up to its CSS max-height, then scrolls inside. */
(()=>{
 const box=$('notes');if(!box)return;
 function fit(){
  const style=getComputedStyle(box),min=parseFloat(style.minHeight)||0,max=parseFloat(style.maxHeight)||Infinity,before=box.offsetHeight,scroll=box.scrollTop;
  box.style.transition='none';box.style.height='0px';
  const target=Math.round(Math.min(max,Math.max(min,box.scrollHeight+box.offsetHeight-box.clientHeight)));
  box.style.height=before+'px';void box.offsetHeight;box.style.transition='';box.style.height=target+'px';box.scrollTop=scroll;
 }
 ['input','change','focus'].forEach(name=>box.addEventListener(name,fit));
 window.addEventListener('resize',fit);
 fit();
})();
/* Supporting documents: one row per file with size and a remove button; oversize files are flagged before Generate. */
(()=>{
 const input=$('files'),box=$('fileNames'),LIMIT=8*1024*1024,MAX=10;let picked=[];
 const canSet=(()=>{try{return !!new DataTransfer().items}catch(e){return false}})();
 const key=f=>f.name+'|'+f.size+'|'+f.lastModified;
 const size=n=>n<1024?n+' B':n<1048576?(n/1024).toFixed(n<10240?1:0)+' KB':(n/1048576).toFixed(1)+' MB';
 function sync(){if(!canSet)return;const data=new DataTransfer();picked.forEach(f=>data.items.add(f));input.files=data.files}
 function render(){
  box.textContent='';box.classList.toggle('ls-files-on',picked.length>0);if(!picked.length)return;
  const over=picked.filter(f=>f.size>LIMIT).length,extra=Math.max(0,picked.length-MAX);
  const head=document.createElement('p');head.className='ls-files-head';
  head.textContent=picked.length+(picked.length===1?' file':' files')+' · '+size(picked.reduce((sum,f)=>sum+f.size,0));
  const list=document.createElement('ul');list.className='ls-files';
  picked.forEach(file=>{
   const row=document.createElement('li'),name=document.createElement('span'),meta=document.createElement('span');
   const big=file.size>LIMIT;if(big)row.className='is-over';
   name.className='ls-file-name';name.textContent=file.name;
   meta.className='ls-file-size';meta.textContent=size(file.size)+(big?' · over 8 MB':'');
   row.append(name,meta);
   if(canSet){const remove=document.createElement('button');remove.type='button';remove.className='ls-file-remove';remove.textContent='×';remove.title='Remove';remove.setAttribute('aria-label','Remove '+file.name);
    remove.onclick=()=>{picked=picked.filter(f=>f!==file);sync();render()};row.append(remove)}
   list.append(row);
  });
  box.append(head,list);
  if(over||extra){const note=document.createElement('p');note.className='ls-files-note';note.setAttribute('role','alert');
   note.textContent=[over?(over===1?'1 file is':over+' files are')+' larger than 8 MB and cannot be uploaded.':'',extra?'Up to 10 files are allowed — remove '+extra+'.':''].filter(Boolean).join(' ')+(canSet?'':' Choose your files again without '+(over?'the large ones':'the extras')+'.');
   box.append(note)}
 }
 input.onchange=()=>{
  const chosen=[...input.files];
  if(canSet){const seen=new Set(picked.map(key));chosen.forEach(f=>{if(!seen.has(key(f))){seen.add(key(f));picked.push(f)}})}else picked=chosen;
  sync();render();
 };
})();
function readFile(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve({name:file.name,data:reader.result.split(',')[1]});reader.onerror=()=>reject(new Error(`Could not read ${file.name}.`));reader.readAsDataURL(file)})}
async function followJob(jobId){
 sessionStorage.setItem('leadstrategus_active_job',jobId);
 busy(true,'Preparing your proposal','Your proposal is being processed. You can refresh this page to reconnect to the job.');busySteps();
 try{
  for(;;){
   const job=await api('/api/jobs/'+encodeURIComponent(jobId));
   $('busyText').textContent=job.message||'Processing your proposal...';busySteps(job.message,job.status);
   if(job.status==='awaiting_review'){
    const review=await requestJson('/api/jobs/'+encodeURIComponent(jobId)+'/review');
    const a=review.analysis||{};const refs=(review.references||[]).map(r=>'• '+r.name+' — '+r.reason).join('\n');
    const details=['Client objective: '+(a.client_objective||'Not identified'),'Target market: '+(a.target_market||'Not identified'),
     'Proposed category: '+(categories[a.category_id]||a.category_id||'Not identified'),
     'Services: '+(Array.isArray(a.desired_services)?a.desired_services.join(', '):a.desired_services||'Not identified'),
     'Agreed points: '+(Array.isArray(a.agreed_points)&&a.agreed_points.length?a.agreed_points.join('; '):'None identified'),
     'Items to check: '+(Array.isArray(a.uncertainties_and_conflicts)?a.uncertainties_and_conflicts.join('; '):a.uncertainties_and_conflicts||'None identified'),
     'Reference proposals:\n'+(refs||'None saved for this category. The draft will be written without an example.'),
     'Research: '+((review.research||[]).map(x=>({market:'Market',accounts:'Sample accounts',events:'Events'}[x.purpose]||'Search')+' — '+x.query+' ('+(x.sources||[]).length+' sources)').join('\n')||'No external sources returned.'),
     'Research notes: '+((review.warnings||[]).join('; ')||'None.')].join('\n\n');
    busy(false);
    const proceed=await uiConfirm('Review Claude’s analysis and selected references:\n\n'+details,{kicker:'ANALYSIS READY',title:'Review Claude’s analysis',sections:true,confirmLabel:'Continue drafting',cancelLabel:'Cancel drafting',build:reviewQuestions(a)});
    busy(true,proceed?'Continuing your proposal':'Saving your analysis','Please wait...');if(proceed)busySteps('Waiting to draft');
    await requestJson('/api/jobs/'+encodeURIComponent(jobId)+(proceed?'/continue':'/cancel'),'POST',proceed&&typeof proceed==='object'?proceed:{});
    if(!proceed){sessionStorage.removeItem('leadstrategus_active_job');const p=await api('/api/proposal/'+encodeURIComponent(job.proposal_id));openProposal(p);toast('Drafting cancelled. Your input and analysis were saved.');return;}
    continue;
   }
   if(job.status==='cancelled'){sessionStorage.removeItem('leadstrategus_active_job');throw new Error('Drafting was cancelled; your input and analysis were saved.');}
   if(job.status==='completed'){
    sessionStorage.removeItem('leadstrategus_active_job');
    const p=await api('/api/proposal/'+encodeURIComponent(job.proposal_id));
    openProposal(p);toast('Your draft is ready for review.');return;
   }
   if(job.status==='failed'){
    sessionStorage.removeItem('leadstrategus_active_job');
    throw new Error(job.error||'Proposal generation failed.');
   }
   await new Promise(resolve=>setTimeout(resolve,1500));
  }
 }catch(e){toast(e.message+' If the application is still running, refresh to reconnect.');}
 finally{busy(false)}
}
$('generate').onclick=async()=>{
 let client=$('client').value.trim(),notes=$('notes').value.trim(),files=[...$('files').files];
 if(!client||(!notes&&!files.length))return toast('Enter a client name and add notes or a document.');
 if(files.length>10||files.some(x=>x.size>8*1024*1024))return toast('Upload up to 10 files, each no larger than 8 MB.');
 if(sessionStorage.getItem('leadstrategus_active_job'))return toast('A proposal job is already running in this browser. Refresh to reconnect.');
 sessionStorage.setItem('leadstrategus_active_job_research',$('research').checked?'1':'0');
 busy(true,'Starting your proposal','Reading your input and starting the workflow...');busySteps('Reading client material');
 try{
  let uploaded=await Promise.all(files.map(readFile));
  const result=await api('/api/generate',{client,notes,files:uploaded,research:$('research').checked,category:$('category').value});
  await followJob(result.job_id);
 }catch(e){toast(e.message);busy(false)}
};

function openProposal(p){current=p;dirty=false;renderCategory();$('editClient').textContent=p.client+' proposal';$('body').value=p.body;$('instructions').value='';renderReview();updateApproval();document.querySelectorAll('.tab').forEach(x=>x.classList.toggle('active',x.dataset.tab==='write'));document.querySelectorAll('.pane').forEach(x=>x.classList.toggle('active',x.id==='write'));page('editor')}
function renderCategory(){let id=current?.analysis?.category_id||'abm';$('categoryName').textContent=categories[id]||categories.abm;$('categoryReason').textContent=current?.analysis?.category_reason||'Older proposal: using the ABM layout until you choose another category.';$('editCategory').value=id}
function updateApproval(){let approved=Boolean(current?.approved)&&!dirty;$('editStatus').textContent=approved?'Approved for export':'Draft · review before exporting';$('docx').disabled=!approved;$('pdf').disabled=!approved;$('approve').textContent=approved?'Approved ✓':'Review & approve'}
$('body').addEventListener('input',()=>{dirty=true;updateApproval()});
function addReview(title,text){let box=document.createElement('div');box.className='review-item';let heading=document.createElement('strong');heading.textContent=title;box.append(heading);let body=document.createElement('div');body.textContent=text;box.append(body);$('review').append(box);return box}
function renderReview(){$('review').replaceChildren();const plan=current.analysis||{};if(plan.processing)addReview('Transcript processing',plan.processing+(plan.input_token_estimate?` Approximately ${plan.input_token_estimate.toLocaleString()} input tokens.`:''));if(plan.client_objective)addReview('Client objective',plan.client_objective);if(plan.target_market)addReview('Target market',plan.target_market);let uncertainties=Array.isArray(plan.uncertainties_and_conflicts)?plan.uncertainties_and_conflicts:[];if(uncertainties.length)addReview('Items to confirm',uncertainties.join('\n• '));for(const warning of current.warnings||[])addReview('Research note',warning);for(const r of current.research||[]){let box=addReview('Search: '+r.query,`Retrieved ${new Date(r.retrieved_at||Date.now()).toLocaleString()}. Review the original sources before relying on the result.`);for(const s of r.sources||[]){try{const u=new URL(s.url);if(!['https:','http:'].includes(u.protocol))continue;let a=document.createElement('a');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';a.textContent=s.title||s.url;box.append(a)}catch{}}if(!r.sources?.length){let p=document.createElement('span');p.textContent=' No source links returned.';box.append(p)}}if(!$('review').children.length)addReview('Review','Check all facts, scope, pricing and terms before approval.')}
async function save(){if(!current)return;current=await api(`/api/proposal/${current.id}/save`,{body:$('body').value});dirty=false;updateApproval();return current}
$('saveDraft').onclick=async()=>{try{await save();toast('Draft saved.')}catch(e){toast(e.message)}};
$('approve').onclick=async()=>{if(!current)return;if(!await uiConfirm('Have you reviewed the full proposal, including its facts, deliverables, pricing and terms? Internal review notes are excluded from exports.',{title:'Approve for export',confirmLabel:'Approve'}))return;try{current=await api(`/api/proposal/${current.id}/approve`,{body:$('body').value,confirmed:true});dirty=false;updateApproval();toast('Proposal approved for export.')}catch(e){toast(e.message)}};
$('revise').onclick=async()=>{let instructions=$('instructions').value.trim();if(!instructions)return toast('Describe the changes you want first.');busy(true,'Revising your proposal','Claude is applying your requested changes. Your previous saved draft remains available if the revision fails.');try{current=await api(`/api/proposal/${current.id}/revise`,{body:$('body').value,instructions});$('body').value=current.body;$('instructions').value='';dirty=false;updateApproval();toast('Revision saved. Please review and approve again.')}catch(e){toast(e.message)}finally{busy(false)}};
$('applyCategory').onclick=async()=>{if(!current)return;const selected=$('editCategory').value;if(selected===(current.analysis.category_id||'abm'))return toast('This category is already selected.');busy(true,'Adapting your proposal','Claude is reorganising the draft using the selected category. This may take a few minutes.');try{current=await api(`/api/proposal/${current.id}/category`,{body:$('body').value,category:selected});$('body').value=current.body;dirty=false;renderCategory();renderReview();updateApproval();toast('Category updated. Review and approve the revised draft.')}catch(e){toast(e.message)}finally{busy(false)}};
$('docx').onclick=()=>{if(current&&!dirty)window.location=`/api/proposals/${current.id}/export/docx`};$('pdf').onclick=()=>{if(current&&!dirty)window.location=`/api/proposals/${current.id}/export/pdf`};
/* Search, filter and sort for the saved lists. Works on rows already in the page, so no extra requests are made.
   Rows carry data-name, data-status, data-status-label and data-time, set where each list is drawn. */
function listTools(list,config){
 const state={query:'',filter:'all',sort:config.sorts[0][0]};
 const make=(tag,cls,text)=>{const node=document.createElement(tag);if(cls)node.className=cls;if(text)node.textContent=text;return node};
 const bar=make('div','ls-listbar');bar.setAttribute('role','search');
 const input=make('input','ls-listbar-search');input.type='search';input.placeholder=config.placeholder;input.setAttribute('aria-label',config.placeholder);input.autocomplete='off';
 const filters=make('div','ls-listbar-filters');
 const sort=make('select','ls-listbar-sort');sort.setAttribute('aria-label','Sort '+config.noun[1]);config.sorts.forEach(([value,label])=>sort.add(new Option(label,value)));
 const count=make('p','ls-listbar-count');count.setAttribute('role','status');
 const none=make('div','ls-listbar-none'),noneText=make('p'),clear=make('button','secondary','Clear search');clear.type='button';none.append(noneText,clear);
 bar.append(input,sort,filters,count);
 const rows=()=>[...list.children].filter(node=>node.classList.contains('list-row'));
 const time=row=>{const value=Date.parse(row.dataset.time||'');return Number.isNaN(value)?null:value};
 const order={
  new:(a,b)=>{const x=time(a),y=time(b);return x!==null&&y!==null&&x!==y?y-x:a.dataset.index-b.dataset.index},
  old:(a,b)=>{const x=time(a),y=time(b);return x!==null&&y!==null&&x!==y?x-y:b.dataset.index-a.dataset.index},
  name:(a,b)=>(a.dataset.name||'').localeCompare(b.dataset.name||'',undefined,{sensitivity:'base'})||a.dataset.index-b.dataset.index
 };
 function mark(row,query){
  const title=row.querySelector('strong'),name=row.dataset.name||'';if(!title)return;
  const at=query?name.toLowerCase().indexOf(query):-1;
  if(at<0){if(title.childElementCount||title.textContent!==name)title.textContent=name;return}
  const hit=make('mark','',name.slice(at,at+query.length));title.replaceChildren(name.slice(0,at),hit,name.slice(at+query.length));
 }
 function drawFilters(all){
  const seen=new Map();all.forEach(row=>{const key=row.dataset.status||'';if(!key)return;const item=seen.get(key)||{label:row.dataset.statusLabel||key,count:0};item.count++;seen.set(key,item)});
  if(state.filter!=='all'&&!seen.has(state.filter))state.filter='all';
  const options=[['all',config.allLabel||'All',all.length],...[...seen].map(([key,item])=>[key,item.label,item.count])];
  const focused=filters.contains(document.activeElement);filters.replaceChildren();
  if(config.filterStyle==='select'){
   const select=make('select','ls-listbar-sort');select.setAttribute('aria-label','Filter '+config.noun[1]);
   options.forEach(([value,label,total])=>select.add(new Option(label+' ('+total+')',value)));select.value=state.filter;
   select.onchange=()=>{state.filter=select.value;apply()};filters.append(select);if(focused)select.focus();
  }else options.forEach(([value,label,total])=>{
   const chip=make('button','ls-chip');chip.type='button';chip.setAttribute('aria-pressed',String(state.filter===value));chip.append(label+' ',make('b','',String(total)));
   chip.onclick=()=>{state.filter=value;apply()};filters.append(chip);if(focused&&state.filter===value)chip.focus();
  });
 }
 function apply(){
  if(!productionState.user&&(state.query||state.filter!=='all')){state.query='';state.filter='all';input.value=''}
  const all=rows();
  if(!all.length){bar.remove();none.remove();observer.takeRecords();return}
  all.forEach((row,index)=>{if(row.dataset.index===undefined)row.dataset.index=index});
  drawFilters(all);
  const query=state.query.trim().toLowerCase();let shown=0;
  all.forEach(row=>{const match=(state.filter==='all'||row.dataset.status===state.filter)&&(!query||(row.dataset.name||'').toLowerCase().includes(query));row.hidden=!match;if(match)shown++;mark(row,match?query:'')});
  [...all].sort(order[state.sort]||order.new).forEach(row=>list.append(row));
  if(list.firstChild!==bar){const typing=document.activeElement===input;list.prepend(bar);if(typing)input.focus()}
  const narrowed=query||state.filter!=='all';
  count.textContent=(narrowed?shown+' of '+all.length:all.length)+' '+config.noun[all.length===1&&!narrowed?0:1];
  if(shown)none.remove();else{noneText.textContent=query?'No '+config.noun[1]+' match “'+state.query.trim()+'”.':'No '+config.noun[1]+' in this filter.';clear.textContent=query?'Clear search':'Show all';list.append(none)}
  observer.takeRecords();
 }
 const reset=()=>{state.query='';state.filter='all';input.value='';apply()};
 const observer=new MutationObserver(apply);observer.observe(list,{childList:true});
 input.addEventListener('input',()=>{state.query=input.value;apply()});
 input.addEventListener('keydown',event=>{if(event.key==='Escape'&&input.value){event.preventDefault();state.query='';input.value='';apply()}});
 sort.addEventListener('change',()=>{state.sort=sort.value;apply()});
 clear.addEventListener('click',()=>{reset();input.focus()});
 document.addEventListener('keydown',event=>{
  if(event.key!=='/'||event.ctrlKey||event.metaKey||event.altKey||!bar.isConnected)return;
  const target=event.target,section=list.closest('.page');
  if(!section||!section.classList.contains('active')||document.querySelector('dialog[open]'))return;
  if(target instanceof Element&&(target.closest('input,textarea,select,[contenteditable="true"]')))return;
  event.preventDefault();input.focus();input.select();
 });
 apply();
 return {reset};
}
async function loadList(){try{let list=await api('/api/proposals');$('proposalList').replaceChildren();if(!list.length){let e=document.createElement('div');e.className='empty';e.textContent='No saved proposals yet. Create your first draft to get started.';$('proposalList').append(e);return}for(const p of list){let row=document.createElement('div');row.className='list-row';let info=document.createElement('div'),title=document.createElement('strong'),sub=document.createElement('small'),button=document.createElement('button');row.dataset.name=p.client||'';row.dataset.status=p.approved?'approved':'draft';row.dataset.statusLabel=p.approved?'Approved':'Drafts';row.dataset.time=p.updated||'';title.textContent=p.client;sub.textContent=`${p.approved?'Approved':'Draft'} · Updated ${new Date(p.updated).toLocaleString()}`;button.className='secondary';button.textContent='Open proposal';button.onclick=async()=>{try{openProposal(await api('/api/proposal/'+p.id))}catch(e){toast(e.message)}};info.append(title,sub);row.append(info,button);if(p.role==='owner'){let remove=document.createElement('button');remove.type='button';remove.className='secondary';remove.textContent='Delete';remove.onclick=async()=>{if(!await uiConfirm('Permanently delete the proposal for '+p.client+'? Its versions, uploaded files and sharing access will also be deleted for everyone. A separate learned reference, if present, will remain in Reference proposals. This cannot be undone.',{title:'Delete proposal',confirmLabel:'Delete permanently',danger:true}))return;remove.disabled=true;try{await requestJson('/api/proposals/'+encodeURIComponent(p.id),'DELETE');if(current&&current.id===p.id){current=null;dirty=false}await loadList();toast('Proposal deleted.')}catch(e){toast(e.message);remove.disabled=false}};row.append(remove)}$('proposalList').append(row)}}catch(e){toast(e.message)}}$('refresh').onclick=loadList;
{const tools=listTools($('proposalList'),{placeholder:'Search by client name',noun:['proposal','proposals'],sorts:[['new','Recently updated'],['old','Oldest first'],['name','Client A–Z']]});const workspace=$('workspaceSelect');if(workspace)workspace.addEventListener('change',tools.reset)}
function clean(s){return s.replace(/\*\*|__|`/g,'').replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g,'$1 ($2)')}
function preview(){let target=$('preview');target.replaceChildren();target.className='pane proposal-preview active category-'+(current?.analysis?.category_id||'abm');let logo=document.createElement('img');logo.src='/logo.jpg';logo.alt='LeadStrategus';logo.className='preview-logo';target.append(logo);let lines=$('body').value.split('\n');for(let i=0;i<lines.length;i++){let line=lines[i].trim();if(!line)continue;let heading=line.match(/^(#{1,4})\s+(.*)/);if(heading){let el=document.createElement('h'+Math.min(3,heading[1].length));el.textContent=clean(heading[2]);target.append(el);continue}if(line.startsWith('|') && i+1<lines.length && /^\s*\|?\s*:?-{3,}/.test(lines[i+1])){let table=document.createElement('table'),rows=[line];i++;while(i+1<lines.length&&lines[i+1].trim().startsWith('|'))rows.push(lines[++i].trim());rows.forEach((r,j)=>{let tr=document.createElement('tr');r.replace(/^\||\|$/g,'').split('|').forEach(x=>{let cell=document.createElement(j?'td':'th');cell.textContent=clean(x.trim());tr.append(cell)});table.append(tr)});target.append(table);continue}let bullet=line.match(/^[-*]\s+(.*)/);if(bullet){let el=document.createElement('p');el.textContent='• '+clean(bullet[1]);target.append(el);continue}let p=document.createElement('p');p.textContent=clean(line);target.append(p)}}
document.querySelectorAll('.tab').forEach(x=>x.onclick=()=>{document.querySelectorAll('.tab').forEach(y=>y.classList.toggle('active',y===x));document.querySelectorAll('.pane').forEach(y=>y.classList.toggle('active',y.id===x.dataset.tab));if(x.dataset.tab==='preview')preview()});
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});

// Settings page may already include the test button from the previous update.
if($('testKeys') && $('keyTestResults')){
 $('testKeys').onclick=async()=>{
  const box=$('keyTestResults');box.textContent='Testing Claude and SerpApi...';$('testKeys').disabled=true;
  try{const results=await api('/api/test-keys');box.textContent=`${results.claude.ok?'✓':'✗'} ${results.claude.message}\n\n${results.serpapi.ok?'✓':'✗'} ${results.serpapi.message}`}
  catch(e){box.textContent='Could not run the API checks: '+e.message}
  finally{$('testKeys').disabled=false}
 };
}


// Reference proposal library and example selection.
(() => {
  const create=document.querySelector('#create .two-col > .card') || document.querySelector('#create');
  const main=document.querySelector('main');
  const savedNav=document.querySelector('.nav[data-page="library"]');
  if (!create || !main || !savedNav || window.__referenceLibraryInstalled) return;
  window.__referenceLibraryInstalled=true;
  const section=document.createElement('section');section.id='references';section.className='page';
  section.innerHTML=`<div class="card"><p class="step">EXAMPLE LIBRARY</p><h3>Reference proposals</h3>
   <p class="small">Save previous proposals for future drafts. Claude uses their structure and approach as examples. It does not retrain the model. Do not include material you are not permitted to reuse.</p>
   <label for="refTitle">Reference name <span class="muted">· optional</span></label><input id="refTitle" placeholder="e.g. US technology ABM proposal">
   <label for="refCategory">Proposal category</label><select id="refCategory"></select>
   <label for="refFile">Proposal file</label><input id="refFile" type="file" accept=".pdf,.docx,.txt,.md">
   <p class="footnote">Text-based PDF, Word, TXT or Markdown; up to 8 MB. Choose the best matching category so the automatic selector can find it.</p>
   <button class="primary" id="refAdd" type="button" style="margin-top:16px">Add reference proposal</button>
   <div id="refMessage" role="status" class="small" style="margin-top:12px"></div>
   <div class="section-head" style="margin-top:25px"><div><h3>Saved references</h3><p class="small">These references are shared with verified LeadStrategus users.</p></div><button class="secondary" type="button" id="refRefresh">Refresh</button></div>
   <div id="refList"></div></div>`;
  main.append(section);
  const nav=document.createElement('button');nav.className='nav';nav.type='button';nav.dataset.page='references';nav.innerHTML='<span>▤</span> Reference proposals';savedNav.after(nav);titles.references='Reference proposals';nav.onclick=()=>page('references');
  const choice=document.createElement('div');choice.className='reference-picker';
  choice.style.cssText='background:#f6faf8;border:1px solid #dce6e2;border-radius:10px;padding:14px;margin:0 0 20px';
  choice.innerHTML=`<p class="step">PROPOSAL EXAMPLES</p><h3>Choose proposal references</h3>
   <label for="refMode">How should examples be selected?</label>
   <select id="refMode"><option value="automatic">Use existing reference database automatically</option><option value="specific">Choose one or more specific proposals</option></select>
   <div id="specificRefBox" hidden>
     <p class="small" style="margin:12px 0 6px">Select the saved proposals to use as examples:</p>
     <div id="refSelected" role="group" aria-label="Select reference proposals" style="max-height:220px;overflow:auto"></div>
     <label for="visualRef">Word layout reference</label><select id="visualRef"></select>
     <p class="footnote">Select a Word or PDF example to approximate its visual style in the Word export. PDF is created from the same Word layout using Aspose. Older examples may need to be re-uploaded for layout analysis.</p>
   </div>
   <p class="footnote">Automatic mode selects up to two saved examples from the proposal’s category; if that category has none, the draft is written without an example. Specific mode uses only your checked examples. Client notes and enabled research are used in both modes. <button id="openReferences" type="button" style="border:0;background:none;color:#176e63;text-decoration:underline;cursor:pointer;padding:0">Add or manage proposals</button></p>`;
  const heading=create.querySelector('.section-head');if(heading)heading.after(choice);else create.prepend(choice);
  const categorySelect=$('refCategory');Object.entries(categories).forEach(([id,label])=>{const option=document.createElement('option');option.value=id;option.textContent=label;categorySelect.append(option)});
  let refs=[];const selected=new Set();
  function updateVisualSelector(){
    const select=$('visualRef'),previous=select.value;select.replaceChildren();
    const blank=document.createElement('option');blank.value='';blank.textContent='Use existing category layout';select.append(blank);
    for(const ref of refs.filter(r=>selected.has(r.id)&&r.visual_available)){
      const o=document.createElement('option');o.value=ref.id;o.textContent=ref.name;select.append(o);
    }
    select.value=[...select.options].some(o=>o.value===previous)?previous:'';
  }
  function updateSelector(){
    const list=$('refSelected');list.replaceChildren();
    for(const id of [...selected])if(!refs.some(r=>r.id===id))selected.delete(id);
    if(!refs.length){const p=document.createElement('p');p.className='small';p.textContent='No uploaded proposals yet. Add one in Reference proposals.';list.append(p);updateVisualSelector();return;}
    for(const ref of refs){
      const label=document.createElement('label');label.className='check-row';label.style.cssText='margin:8px 0;align-items:flex-start';
      const check=document.createElement('input');check.type='checkbox';check.value=ref.id;check.checked=selected.has(ref.id);
      const labelText=document.createElement('span');labelText.textContent=ref.name+' — '+(categories[ref.category]||ref.category)+(ref.visual_available?'':' (text only; re-upload PDF/Word for layout)');
      check.addEventListener('change',()=>{if(check.checked)selected.add(ref.id);else selected.delete(ref.id);updateVisualSelector();});
      label.append(check,labelText);list.append(label);
    }
    updateVisualSelector();
  }
  function renderList(){
    const list=$('refList');list.replaceChildren();
    if(!refs.length){const empty=document.createElement('p');empty.className='small';empty.textContent='No saved references yet. Automatic drafts are written without an example until you add one for the category.';list.append(empty);return;}
    for(const ref of refs){
      const row=document.createElement('div');row.className='list-row';const info=document.createElement('div');const title=document.createElement('strong');title.textContent=ref.name;row.dataset.name=ref.name||'';row.dataset.status=ref.category||'';row.dataset.statusLabel=categories[ref.category]||ref.category||'';row.dataset.time=ref.created_at||'';const sub=document.createElement('small');sub.textContent=(categories[ref.category]||ref.category)+' · '+Number(ref.characters).toLocaleString()+' characters';info.append(title,sub);
      const remove=document.createElement('button');remove.type='button';remove.className='secondary';remove.textContent='Remove';
      remove.onclick=async()=>{if(!await uiConfirm('Remove this saved reference? Existing drafts keep the example snapshot used when they were generated.',{title:'Remove reference',confirmLabel:'Remove',danger:true}))return;
        try{const response=await fetch('/api/reference-proposals/'+encodeURIComponent(ref.id),{method:'DELETE'});const value=await response.json();if(!response.ok)throw new Error(value.error||'Could not remove reference.');await loadReferences();toast('Reference removed.');}catch(e){toast(e.message)}};
      if(ref.original_available){const download=document.createElement('a');download.className='secondary';download.textContent='Download original';download.href='/api/reference-proposals/'+encodeURIComponent(ref.id)+'/file';download.setAttribute('download','');row.append(info,download,remove);}else row.append(info,remove);list.append(row);
    }
  }
  async function loadReferences(){try{refs=await api('/api/reference-proposals');updateSelector();renderList();$('refMessage').textContent='';}catch(e){$('refMessage').textContent='Could not load references: '+e.message;toast('Could not load reference proposals. Check that the updated backend is running.');}}
  $('refMode').addEventListener('change',()=>$('specificRefBox').hidden=$('refMode').value!=='specific');
  $('openReferences').onclick=()=>page('references');$('refRefresh').onclick=loadReferences;
  listTools($('refList'),{placeholder:'Search by reference name',noun:['reference','references'],allLabel:'All categories',filterStyle:'select',sorts:[['new','Newest first'],['old','Oldest first'],['name','Name A–Z']]});
  $('refAdd').onclick=async()=>{
    const file=$('refFile').files[0];if(!file)return toast('Choose a proposal file first.');
    if(file.size>8*1024*1024)return toast('The reference file must be 8 MB or less.');
    $('refAdd').disabled=true;$('refMessage').textContent='Reading and saving the proposal...';
    try{const uploaded=await readFile(file);const added=await api('/api/reference-proposals',{file:uploaded,title:$('refTitle').value.trim(),category:$('refCategory').value});$('refFile').value='';$('refTitle').value='';await loadReferences();selected.add(added.id);updateSelector();$('refMessage').textContent=added.upgraded?'Visual layout added to the existing reference.':'Reference saved. You can now select it for a new proposal.';toast('Reference proposal saved.');}
    catch(e){$('refMessage').textContent=e.message;toast(e.message);}finally{$('refAdd').disabled=false;}
  };
  const previousPage=page;page=function(name){previousPage(name);if(name==='references' && $('references').classList.contains('active'))loadReferences();};
  const previousApi=api;api=async function(path,body){
    if(path==='/api/generate' && body){const mode=$('refMode').value;const ids=[...selected];if(mode==='specific'&&!ids.length)throw new Error('Add and select at least one reference proposal first.');body={...body,reference_mode:mode,reference_ids:mode==='specific'?ids:[],visual_reference_id:mode==='specific'?$('visualRef').value:null};}
    return previousApi(path,body);
  };
  const previousReview=renderReview;renderReview=function(){previousReview();const sources=current?.analysis?.reference_sources;if(Array.isArray(sources)&&sources.length)addReview('Reference examples used',sources.map(s=>s.name).join('\n'));else if(current?.analysis?.reference_note)addReview('Reference examples used',current.analysis.reference_note);const qc=current?.analysis?.quality_check;if(qc){const items=Array.isArray(qc.findings)?qc.findings:[];const text=qc.error||(!items.length?'No issues found in the last AI-written version.':items.map(f=>(f.severity==='must_fix'?'Fix: ':'Check: ')+f.issue+(f.quote?'\n   “'+f.quote+'”':'')).join('\n'));const box=addReview('Quality check'+(qc.checked?' · '+qc.checked:''),text);box.classList.add('ls-quality');if(items.some(f=>f.severity==='must_fix')||qc.error)box.classList.add('has-issues');box.querySelector('div').style.whiteSpace='pre-wrap';}const visual=current?.inputs?.visual_reference;if(visual?.name)addReview('Word layout reference',visual.name+' (approximate; PDF is converted from Word)');};
  window.refreshReferences=loadReferences;
})();

// ============================================================
// EDITABLE PREVIEW, CLIENT VARIABLES AND TO-CONFIRM NAVIGATION
// Add this block at the END of static/app.js, only once.
// ============================================================
(() => {
  const style = document.createElement('style');
  style.textContent = `
    .editor-layout { grid-template-columns: minmax(255px, 0.65fr) minmax(0, 1.8fr); }
    .editor-layout > .review-panel { grid-column: 1; grid-row: 1; }
    .editor-layout > .editor-main { grid-column: 2; grid-row: 1; min-width: 0; }
    #preview.active { padding: 0; overflow: visible; }
    .proposal-scroll { max-height: min(65vh, 640px); overflow-y: auto; overflow-x: auto; overscroll-behavior: contain; padding: 28px; }
    .proposal-scroll:focus { outline: 2px solid #4d9d89; outline-offset: -2px; }
    #body { min-height: 420px !important; height: min(65vh, 700px); max-height: 760px; overflow-y: auto; }
    .editor-toolbar { display:flex; flex-wrap:wrap; align-items:center; gap:6px; padding:10px 14px; background:#f5faf7; border-bottom:1px solid #dce6e2; }
    .editor-toolbar button { border:1px solid #cbdcd5; background:#fff; border-radius:6px; min-width:38px; padding:7px 9px; font-size:14px; cursor:pointer; color:#18394a; }
    .editor-toolbar button:hover { background:#e7f3ec; } .editor-toolbar select { width:auto; max-width:165px; padding:7px; font-size:12px; }
    .editor-toolbar .tool-sep { width:1px; height:25px; background:#d2e1db; margin:0 3px; }
    .editor-toolbar .tool-label { font-size:11px; color:#55776e; }
    .editable-proposal { min-height: 600px; outline: none; overflow-wrap: anywhere; }
    .editable-proposal:focus { outline: 2px solid #a6d6bf; outline-offset: 6px; }
    .editable-hint { color: #55776e; background: #eff8f2; border-radius: 7px; padding: 10px 12px; font-size: 12px; margin-bottom: 18px; }
    .preview-mark { background: #ffe58c; color: #493500; border-radius: 3px; padding: 1px 2px; }
    .variable-list { display: grid; gap: 10px; max-height: 460px; overflow: auto; }
    .variable-item { font-size: 12px; line-height: 1.5; overflow-wrap: anywhere; }
    .variable-item strong { display: block; color: #2d5551; }
    .variable-item div { white-space: pre-wrap; color: #60777d; }
    .confirm-list { display: grid; gap: 8px; max-height: 350px; overflow: auto; }
    .confirm-link { width: 100%; text-align: left; cursor: pointer; background: #fffaf0; border: 1px solid #efdbac; border-radius: 6px; padding: 9px; color: #6b4b19; line-height: 1.4; font-size: 12px; overflow-wrap: anywhere; }
    .confirm-link:hover { background: #fff1cf; }
    @media (max-width: 900px) {
      .editor-layout { grid-template-columns: 1fr; }
      .editor-layout > .review-panel, .editor-layout > .editor-main { grid-column: auto; grid-row: auto; }
      .editor-layout > .review-panel { order: 0; }
      .editor-layout > .editor-main { order: 1; }
    }
  `;
  document.head.append(style);

  const previewTabLabel=document.querySelector('.tab[data-tab="preview"]');
  if(previewTabLabel) previewTabLabel.textContent='Preview & format';
  const tabTip=document.querySelector('.tab-tip');
  if(tabTip) tabTip.textContent='Use Preview & format to edit visually';

  const editorPanel = document.querySelector('.review-panel');
  if (!editorPanel) return;

  const variablesCard = document.createElement('div');
  variablesCard.className = 'card';
  variablesCard.innerHTML = '<p class="step">CLIENT BRIEF</p><h3>Variables used</h3><p class="small">Values extracted when the proposal was generated. Review them against the source.</p><div id="proposalVariables" class="variable-list"></div>';

  const confirmCard = document.createElement('div');
  confirmCard.className = 'card';
  confirmCard.innerHTML = '<p class="step">NEEDS YOUR INPUT</p><h3>To confirm <span id="confirmCount">0</span></h3><p class="small">Select an item to jump to it and replace the highlighted text.</p><div id="confirmList" class="confirm-list"></div>';
  editorPanel.prepend(variablesCard);
  editorPanel.prepend(confirmCard);

  const labels = {
    client_name: 'Client name',
    client_objective: 'Client objective',
    offerings: 'Client offerings',
    target_market: 'Target market',
    desired_services: 'Requested services',
    relevant_deliverable_ideas: 'Suggested deliverables',
    known_commercial_details: 'Commercial details discussed',
    uncertainties_and_conflicts: 'Uncertainties and conflicts',
    category_id: 'Proposal category',
    category_reason: 'Why this category was selected',
    research_queries: 'Planned research searches',
    processing: 'Transcript processing',
    input_token_estimate: 'Estimated input tokens'
  };

  function showValue(value) {
    if (value === null || value === undefined || value === '') return 'Not provided';
    if (Array.isArray(value)) return value.length ? value.map(showValue).join('\n• ') : 'Not provided';
    if (typeof value === 'object') return JSON.stringify(value, null, 2);
    return String(value);
  }

  function updateVariables() {
    const container = $('proposalVariables');
    if (!container) return;
    container.replaceChildren();
    if (!current) return;
    const fields = { client_name: current.client, ...(current.analysis || {}) };
    delete fields.extracted_notes;
    for (const [key, raw] of Object.entries(fields)) {
      const item = document.createElement('div');
      item.className = 'variable-item';
      const title = document.createElement('strong');
      title.textContent = labels[key] || key.replace(/_/g, ' ');
      const value = document.createElement('div');
      if (key === 'category_id' && categories[raw]) value.textContent = categories[raw];
      else value.textContent = showValue(raw);
      item.append(title, value);
      container.append(item);
    }
    const filenames = current.inputs?.filenames;
    if (Array.isArray(filenames) && filenames.length) {
      const item = document.createElement('div');
      item.className = 'variable-item';
      const title = document.createElement('strong'); title.textContent = 'Client documents';
      const value = document.createElement('div'); value.textContent = filenames.join('\n');
      item.append(title, value); container.append(item);
    }
  }

  // Render common inline Markdown without inserting untrusted HTML.
  function appendMarkdown(parent, raw) {
    const pattern = /(\*\*[^*]+\*\*|__[^_]+__|\[[^\]]+\]\(https?:\/\/[^\s)]+\)|`[^`]+`|(?<!\*)\*[^*]+\*(?!\*)|(?<!_)_[^_]+_(?!_))/g;
    let pos = 0;
    for (const match of raw.matchAll(pattern)) {
      parent.append(document.createTextNode(raw.slice(pos, match.index)));
      const token = match[0];
      let node;
      if (token.startsWith('**') || token.startsWith('__')) {
        node = document.createElement('strong'); node.textContent = token.slice(2, -2);
      } else if (token.startsWith('`')) {
        node = document.createElement('code'); node.textContent = token.slice(1, -1);
      } else if (token.startsWith('[')) {
        const found = token.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
        node = document.createElement('a'); node.textContent = found[1]; node.href = found[2];
        node.setAttribute('target', '_blank'); node.setAttribute('rel', 'noopener noreferrer');
      } else {
        node = document.createElement('em'); node.textContent = token.slice(1, -1);
      }
      parent.append(node); pos = match.index + token.length;
    }
    parent.append(document.createTextNode(raw.slice(pos)));
  }

  // Inline formatting tags use an allowlist and are never interpreted as HTML.
  const sizeNames = {1:8,2:10,3:12,4:14,5:18,6:24,7:36};
  const fontNames = ['Arial', 'Times New Roman', 'Courier New'];
  const tagPattern = /\[\[(\/)?(B|I|U|FONT|SIZE)(?:=([^\]]+))?\]\]/gi;
  function appendInline(parent, raw) {
    const stack = [{element:parent, tag:''}]; let pos = 0;
    for (const m of raw.matchAll(tagPattern)) {
      appendMarkdown(stack[stack.length-1].element, raw.slice(pos, m.index));
      const tag = m[2].toUpperCase(), closing = !!m[1];
      if (closing) {
        if (stack.length > 1 && stack[stack.length-1].tag === tag) stack.pop();
        else stack[stack.length-1].element.append(document.createTextNode(m[0]));
      } else if ((tag !== 'FONT' || fontNames.includes(m[3])) && (tag !== 'SIZE' || Object.values(sizeNames).includes(Number(m[3])))) {
        const el = document.createElement(({B:'strong', I:'em', U:'u', FONT:'span', SIZE:'span'})[tag]);
        if(tag === 'FONT') { el.dataset.lsFont=m[3]; el.style.fontFamily=m[3]; }
        if(tag === 'SIZE') { el.dataset.lsSize=m[3]; el.style.fontSize=m[3]+'pt'; }
        stack[stack.length-1].element.append(el); stack.push({element:el, tag});
      } else stack[stack.length-1].element.append(document.createTextNode(m[0]));
      pos=m.index+m[0].length;
    }
    appendMarkdown(stack[stack.length-1].element, raw.slice(pos));
  }

  function cells(line) {
    return line.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(x => x.trim().replace(/\\\|/g, '|'));
  }

  function renderMarkdown(container, markdown) {
    const lines = markdown.replace(/\r\n/g, '\n').split('\n');
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (!line.trim()) continue;
      const heading = line.match(/^\s*(#{1,6})\s+(.*)$/);
      if (heading) {
        const el = document.createElement('h' + heading[1].length);
        appendInline(el, heading[2]); container.append(el); continue;
      }
      if (/^\s*```/.test(line)) {
        const lang = line.trim().slice(3); const codeLines = [];
        while (++i < lines.length && !/^\s*```/.test(lines[i])) codeLines.push(lines[i]);
        const pre = document.createElement('pre'); const code = document.createElement('code');
        pre.dataset.language = lang; code.textContent = codeLines.join('\n'); pre.append(code); container.append(pre); continue;
      }
      if (line.trim().startsWith('|') && i + 1 < lines.length && /^\s*\|?\s*:?-{3,}/.test(lines[i + 1])) {
        const table = document.createElement('table');
        const rows = [cells(line)]; i++;
        while (i + 1 < lines.length && lines[i + 1].trim().startsWith('|')) rows.push(cells(lines[++i]));
        rows.forEach((row, index) => {
          const tr = document.createElement('tr');
          row.forEach(text => { const cell = document.createElement(index === 0 ? 'th' : 'td'); appendInline(cell, text); tr.append(cell); });
          table.append(tr);
        });
        container.append(table); continue;
      }
      const listMatch = line.match(/^\s*([-*+]\s+|\d+[.)]\s+)(.*)$/);
      if (listMatch) {
        const numbered = /^\d/.test(listMatch[1]);
        const list = document.createElement(numbered ? 'ol' : 'ul');
        if (numbered) list.setAttribute('start', parseInt(listMatch[1], 10));
        let match = listMatch;
        while (match) {
          const item = document.createElement('li'); appendInline(item, match[2]); list.append(item);
          const next = i + 1 < lines.length ? lines[i + 1].match(/^\s*([-*+]\s+|\d+[.)]\s+)(.*)$/) : null;
          if (!next || /^\d/.test(next[1]) !== numbered) break;
          i++; match = next;
        }
        container.append(list); continue;
      }
      if (/^\s*---\s*$/.test(line)) { container.append(document.createElement('hr')); continue; }
      const p = document.createElement('p'); appendInline(p, line); container.append(p);
    }
  }

  function inlineMarkdown(node) {
    if (node.nodeType === Node.TEXT_NODE) return node.nodeValue.replace(/\u00a0/g, ' ');
    if (node.nodeType !== Node.ELEMENT_NODE) return '';
    const tag = node.tagName.toLowerCase();
    const inner = [...node.childNodes].map(inlineMarkdown).join('');
    if (tag === 'br') return '\n';
    if (tag === 'div' || tag === 'p') return inner + '\n';
    if (tag === 'strong' || tag === 'b') return inner ? '[[B]]' + inner + '[[/B]]' : '';
    if (tag === 'em' || tag === 'i') return inner ? '[[I]]' + inner + '[[/I]]' : '';
    if (tag === 'u') return inner ? '[[U]]' + inner + '[[/U]]' : '';
    if (tag === 'font' || tag === 'span') {
      const face = (node.dataset.lsFont || node.getAttribute('face') || node.style.fontFamily || '').replace(/["']/g, '').split(',')[0].trim();
      const font = fontNames.find(x => x.toLowerCase() === face.toLowerCase());
      let result=inner;
      if (node.style.fontWeight === 'bold' || Number(node.style.fontWeight) >= 600) result='[[B]]'+result+'[[/B]]';
      if (node.style.fontStyle === 'italic') result='[[I]]'+result+'[[/I]]';
      if ((node.style.textDecoration || '').includes('underline')) result='[[U]]'+result+'[[/U]]';
      const explicit = node.dataset.lsSize || (node.style.fontSize || '').match(/^(8|10|12|14|18|24|36)pt$/)?.[1];
      const legacy = tag === 'font' ? sizeNames[node.getAttribute('size')] : null;
      const pointSize = Number(explicit || legacy);
      if (Object.values(sizeNames).includes(pointSize) && result) result='[[SIZE='+pointSize+']]'+result+'[[/SIZE]]';
      return font && result ? '[[FONT='+font+']]'+result+'[[/FONT]]' : result;
    }
    if (tag === 'code') return '`' + inner + '`';
    if (tag === 'a') {
      const href = node.getAttribute('href') || '';
      return /^https?:\/\//i.test(href) ? '[' + inner + '](' + href + ')' : inner;
    }
    return inner;
  }

  function serializeEditable(container) {
    const blocks = [];
    for (const node of container.childNodes) {
      if (node.nodeType === Node.TEXT_NODE) {
        if (node.nodeValue.trim()) blocks.push(node.nodeValue);
        continue;
      }
      if (node.nodeType !== Node.ELEMENT_NODE) continue;
      const tag = node.tagName.toLowerCase();
      if (/^h[1-6]$/.test(tag)) {
        blocks.push('#'.repeat(Number(tag[1])) + ' ' + inlineMarkdown(node).trim());
      } else if (tag === 'ul' || tag === 'ol') {
        let number = parseInt(node.getAttribute('start') || '1', 10);
        blocks.push([...node.children].filter(x => x.tagName.toLowerCase() === 'li').map(item => {
          const prefix = tag === 'ol' ? (number++) + '. ' : '- ';
          return prefix + inlineMarkdown(item).trim();
        }).join('\n'));
      } else if (tag === 'table') {
        const rows = [...node.querySelectorAll('tr')].map(tr => [...tr.children].filter(x => ['td','th'].includes(x.tagName.toLowerCase())).map(cell => inlineMarkdown(cell).replace(/\n/g, ' ').replace(/\|/g, '\\|').trim()));
        if (rows.length && rows[0].length) {
          const width = Math.max(...rows.map(r => r.length));
          const line = row => '| ' + [...row, ...Array(width - row.length).fill('')].join(' | ') + ' |';
          blocks.push([line(rows[0]), line(Array(width).fill('---')), ...rows.slice(1).map(line)].join('\n'));
        }
      } else if (tag === 'pre') {
        blocks.push('```' + (node.dataset.language || '') + '\n' + node.textContent + '\n```');
      } else if (tag === 'hr') {
        blocks.push('---');
      } else {
        blocks.push(inlineMarkdown(node).trim());
      }
    }
    return blocks.filter(x => x !== '').join('\n\n');
  }

  function findConfirmations() {
    return [...$('body').value.matchAll(/\[\s*TO\s+CONFIRM\s*\]|\bTO\s+CONFIRM\b/gi)];
  }

  function updateConfirmations() {
    const list = $('confirmList'); const counter = $('confirmCount');
    if (!list || !counter) return;
    list.replaceChildren(); const text = $('body').value; const matches = findConfirmations();
    counter.textContent = String(matches.length);
    if (!matches.length) { const p = document.createElement('p'); p.className = 'small'; p.textContent = 'No TO CONFIRM markers found.'; list.append(p); return; }
    matches.forEach((match, index) => {
      const start = text.lastIndexOf('\n', match.index - 1) + 1;
      let end = text.indexOf('\n', match.index); if (end < 0) end = text.length;
      const snippet = text.slice(start, end).replace(/\[\[(?:\/?(?:B|I|U|FONT|SIZE)|(?:FONT|SIZE)=[^\]]+)\]\]/gi, '').trim();
      const headings=[...text.slice(0,match.index).matchAll(/^#{1,6}\s+(.+)$/gm)];
      const section=headings.length ? headings[headings.length-1][1].replace(/\[\[[^\]]+\]\]/g,'').replace(/[\*`_]/g,'') : 'Proposal introduction';
      const button = document.createElement('button'); button.type = 'button'; button.className = 'confirm-link';
      const title=document.createElement('strong');title.textContent=(index+1)+'. '+section;
      const context=document.createElement('span');context.style.display='block';context.style.marginTop='5px';context.textContent=snippet;
      button.append(title,context);
      button.addEventListener('click', () => goToConfirmation(index)); list.append(button);
    });
  }

  function highlightMarkers(container) {
    const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
    const nodes = []; while (walker.nextNode()) nodes.push(walker.currentNode);
    const re = /\[\s*TO\s+CONFIRM\s*\]|\bTO\s+CONFIRM\b/gi;
    for (const textNode of nodes) {
      const text = textNode.nodeValue; const matches = [...text.matchAll(re)]; if (!matches.length) continue;
      const fragment = document.createDocumentFragment(); let pos = 0;
      for (const m of matches) {
        fragment.append(document.createTextNode(text.slice(pos, m.index)));
        const mark = document.createElement('mark'); mark.className = 'preview-mark'; mark.textContent = m[0]; fragment.append(mark);
        pos = m.index + m[0].length;
      }
      fragment.append(document.createTextNode(text.slice(pos))); textNode.replaceWith(fragment);
    }
  }

  const history = {id:null, values:[], position:-1, restoring:false};
  function recordHistory(value) {
    if (!current || history.restoring) return;
    if (history.id !== current.id) { history.id=current.id; history.values=[]; history.position=-1; }
    if (history.values[history.position] === value) return;
    history.values=history.values.slice(0,history.position+1); history.values.push(value);
    if (history.values.length > 200) history.values.shift();
    history.position=history.values.length-1;
  }
  function changeHistory(delta) {
    const next=history.position+delta;
    if(next<0 || next>=history.values.length) { toast(delta<0?'Nothing more to undo.':'Nothing more to redo.'); return; }
    history.position=next; history.restoring=true;
    $('body').value=history.values[next];
    $('body').dispatchEvent(new Event('input',{bubbles:true}));
    preview(); history.restoring=false;
    document.querySelector('.editable-proposal')?.focus();
  }
  const openBeforeHistory=openProposal;
  openProposal=function(p){history.id=p.id;history.values=[p.body];history.position=0;openBeforeHistory(p);document.querySelector('.tab[data-tab="preview"]')?.click();};
  $('body').addEventListener('input',()=>recordHistory($('body').value));

  function makeToolbar(editable) {
    const bar=document.createElement('div'); bar.className='editor-toolbar'; bar.setAttribute('role','toolbar'); bar.setAttribute('aria-label','Proposal formatting');
    let savedRange=null;
    function remember() { const selection=window.getSelection(); if(selection && selection.rangeCount && editable.contains(selection.anchorNode) && editable.contains(selection.focusNode)) savedRange=selection.getRangeAt(0).cloneRange(); }
    editable.addEventListener('mouseup',remember); editable.addEventListener('keyup',remember);
    function restore() { editable.focus(); if(savedRange && editable.contains(savedRange.commonAncestorContainer)){const sel=window.getSelection();sel.removeAllRanges();sel.addRange(savedRange);} }
    function command(name,value=null) { restore(); document.execCommand('styleWithCSS',false,false); document.execCommand(name,false,value); remember(); updateMarkdownFromPreview(editable); editable.dispatchEvent(new Event('input',{bubbles:true})); }
    function addButton(label,title,run,styling) {
      const b=document.createElement('button');b.type='button';b.textContent=label;b.title=title;b.setAttribute('aria-label',title);
      if(styling)b.style.cssText=styling; b.addEventListener('mousedown',e=>e.preventDefault());b.addEventListener('click',run);bar.append(b);
    }
    addButton('↶','Undo (Ctrl+Z)',()=>changeHistory(-1));
    addButton('↷','Redo (Ctrl+Y)',()=>changeHistory(1));
    const font=document.createElement('select');font.setAttribute('aria-label','Font family');
    const def=document.createElement('option');def.textContent='Font';def.value='';font.append(def);
    fontNames.forEach(name=>{const o=document.createElement('option');o.value=name;o.textContent=name;font.append(o);});
    font.addEventListener('mousedown',remember);font.addEventListener('change',()=>{if(font.value)command('fontName',font.value);font.value='';});bar.append(font);
    const size=document.createElement('select');size.setAttribute('aria-label','Font size');
    const sizeDefault=document.createElement('option');sizeDefault.value='';sizeDefault.textContent='Size';size.append(sizeDefault);
    for(const [key,points] of Object.entries(sizeNames)){const o=document.createElement('option');o.value=key;o.textContent=points+' pt';size.append(o);}
    size.addEventListener('mousedown',remember);size.addEventListener('change',()=>{if(size.value)command('fontSize',size.value);size.value='';});bar.append(size);
    addButton('B','Bold',()=>command('bold'), 'font-weight:700');
    addButton('I','Italic',()=>command('italic'), 'font-style:italic');
    addButton('U','Underline',()=>command('underline'), 'text-decoration:underline');
    const block=document.createElement('select');block.setAttribute('aria-label','Paragraph style');
    for(const [value,label] of [['','Paragraph style'],['p','Normal'],['h1','Heading 1'],['h2','Heading 2'],['h3','Heading 3']]){const o=document.createElement('option');o.value=value;o.textContent=label;block.append(o)}
    block.addEventListener('mousedown',remember);block.addEventListener('change',()=>{if(block.value)command('formatBlock',block.value);block.value='';});bar.append(block);
    addButton('• List','Bulleted list',()=>command('insertUnorderedList'));
    addButton('1. List','Numbered list',()=>command('insertOrderedList'));
    addButton('Link','Insert link',async()=>{remember();const url=await uiPrompt('Enter a complete URL beginning with https:// or http://',{title:'Insert link',placeholder:'https://',confirmLabel:'Insert link'});if(url===null)return;try{const u=new URL(url);if(!['http:','https:'].includes(u.protocol))throw new Error();command('createLink',u.href)}catch(e){toast('Enter a valid http or https URL.')}});
    addButton('Table','Insert a two-column table',()=>command('insertHTML','<table><tr><th>Heading 1</th><th>Heading 2</th></tr><tr><td>Cell 1</td><td>Cell 2</td></tr></table><p><br></p>'));
    const tip=document.createElement('span');tip.className='tool-label';tip.textContent='Select text, then choose a format';bar.append(tip);
    return bar;
  }

  function updateMarkdownFromPreview(editable) {
    $('body').value = serializeEditable(editable);
    recordHistory($('body').value);
    dirty = true; updateApproval(); updateConfirmations();
  }

  // This overrides the earlier preview() used by the existing Preview tab.
  preview = function () {
    const target = $('preview'); recordHistory($('body').value); target.replaceChildren();
    target.className = 'pane proposal-preview active category-' + (current?.analysis?.category_id || 'abm');
    const editable = document.createElement('div'); editable.className = 'editable-proposal';
    target.append(makeToolbar(editable));
    const viewport = document.createElement('div'); viewport.className='proposal-scroll'; viewport.tabIndex=0; viewport.setAttribute('aria-label','Scrollable proposal preview');
    const logo = document.createElement('img'); logo.src = '/logo.jpg'; logo.alt = 'LeadStrategus'; logo.className = 'preview-logo'; viewport.append(logo);
    const hint = document.createElement('div'); hint.className = 'editable-hint';
    hint.textContent = 'Edit the proposal below. Select text to format it. The proposal scrolls within this panel.'; viewport.append(hint);
    editable.contentEditable = 'true'; editable.setAttribute('role', 'textbox'); editable.setAttribute('aria-label', 'Editable proposal preview'); editable.setAttribute('aria-multiline', 'true');
    renderMarkdown(editable, $('body').value); highlightMarkers(editable);
    editable.addEventListener('input', () => updateMarkdownFromPreview(editable));
    editable.addEventListener('keydown', event => {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && (event.key.toLowerCase()==='z' || event.key.toLowerCase()==='y')) {
        event.preventDefault(); changeHistory(event.key.toLowerCase()==='y' || event.shiftKey ? 1 : -1);
      }
    });
    // Paste as plain text so pasted HTML cannot inject scripts or distort the draft.
    editable.addEventListener('paste', event => {
      event.preventDefault();
      const value = event.clipboardData?.getData('text/plain') || '';
      let inserted = false;
      try { inserted = document.execCommand('insertText', false, value); } catch (_) { /* use the selection fallback */ }
      if (!inserted) {
        const selection = window.getSelection();
        if (selection && selection.rangeCount) {
          const range = selection.getRangeAt(0); range.deleteContents();
          const text = document.createTextNode(value); range.insertNode(text);
          range.setStartAfter(text); range.collapse(true); selection.removeAllRanges(); selection.addRange(range);
        }
      }
      updateMarkdownFromPreview(editable);
    });
    viewport.append(editable); target.append(viewport);
  };

  function goToConfirmation(index) {
    const previewTab = document.querySelector('.tab[data-tab="preview"]');
    if (previewTab) previewTab.click();
    const editable = document.querySelector('.editable-proposal');
    const mark = editable?.querySelectorAll('.preview-mark')[index];
    if (!mark) { toast('This item could not be located in the preview. Check it in Edit proposal.'); return; }
    editable.focus(); mark.scrollIntoView({ behavior: 'smooth', block: 'center' });
    const selection = window.getSelection(); const range = document.createRange();
    range.selectNodeContents(mark); selection.removeAllRanges(); selection.addRange(range);
  }

  const originalRenderReview = renderReview;
  renderReview = function () { originalRenderReview(); updateVariables(); updateConfirmations(); };
  $('body').addEventListener('input', updateConfirmations);

  // Claude revisions and category changes replace the Markdown programmatically.
  // Refresh the preview and confirmation list after those operations finish.
  for (const id of ['revise', 'applyCategory']) {
    const button = $(id); const original = button.onclick;
    if (typeof original === 'function') {
      button.onclick = async function (event) {
        await original.call(this, event);
        updateVariables(); updateConfirmations();
        if ($('preview').classList.contains('active')) preview();
      };
    }
  }
  if (current) { updateVariables(); updateConfirmations(); }
})();

// ============================================================
// USER-FRIENDLY PROPOSAL WORKSPACE (append once to app.js)
// Requires ux_features.py installed in proposal_backend.py.
// ============================================================
(() => {
  if (window.__leadstrategusUxInstalled) return;
  window.__leadstrategusUxInstalled = true;

  const panel = document.querySelector('.review-panel');
  const changes = document.querySelector('.changes');
  if (!panel || !changes) return;

  const style = document.createElement('style');
  style.textContent = `
   .ux-card { background:white; border:1px solid #dce6e2; border-radius:13px; padding:20px; }
   .ux-card p { margin:0 0 9px; } .ux-small { font-size:12px; color:#70838b; line-height:1.5; }
   .ux-row { border-top:1px solid #edf1ef; padding-top:10px; margin-top:10px; }
   .ux-row input, .ux-row select, .ux-row textarea { width:100%; margin:6px 0; }
   .ux-row button { margin-top:5px; }
   .ux-context { padding:10px; margin:8px 0; background:#f5f8f6; border-radius:7px; font-size:13px; line-height:1.55; color:#263f49; white-space:pre-wrap; overflow-wrap:anywhere; }
   .ux-context mark { background:#ffe393; padding:1px 3px; border-radius:3px; color:#493500; }
   .ux-field-title { font-size:13px; font-weight:700; color:#18394a; }
   .ux-meta { font-size:12px; color:#526b72; margin-top:4px; overflow-wrap:anywhere; }
   .ux-jump { margin-left:6px; }
   .ux-row label { margin:10px 0 4px; color:#355856; }
   .ux-scroll { max-height:320px; overflow:auto; }
   .ux-status { padding:8px 10px; border-radius:7px; background:#eef7f2; color:#345f52; font-size:12px; margin-top:10px; white-space:pre-wrap; }
   .ux-warning { background:#fff7e7; color:#775416; }
   .ux-error { background:#fff0ee; color:#8b352d; }
   .ux-check { padding:7px 0; border-bottom:1px solid #edf1ef; white-space:pre-wrap; overflow-wrap:anywhere; }
   .ux-alert { margin:0 0 16px; padding:14px; border:1px solid #ecc5ba; border-radius:9px; background:#fff2ee; color:#7d342b; white-space:pre-wrap; }
  `;
  document.head.append(style);

  function card(title, subtitle) {
    const node = document.createElement('div'); node.className = 'ux-card';
    const heading = document.createElement('h3'); heading.textContent = title; node.append(heading);
    if (subtitle) { const p = document.createElement('p'); p.className = 'ux-small'; p.textContent = subtitle; node.append(p); }
    return node;
  }
  function button(label, primary=false) {
    const node=document.createElement('button');node.type='button';node.className=primary?'primary':'secondary';node.textContent=label;return node;
  }
  function text(node, value) { node.textContent = value; }

  const readiness = card('Proposal readiness', 'Automatic checks are prompts for review, not a guarantee of accuracy.');
  const checkList = document.createElement('div'); readiness.append(checkList);
  const history = card('Version history', 'Restore a previous saved version. Restoring requires approval again.');
  const historyButton = button('Show saved versions'); const historyList=document.createElement('div'); historyList.className='ux-scroll';
  history.append(historyButton,historyList);
  panel.append(readiness);
  panel.append(history);

  const editCard=card('Edit one section with Claude', 'Choose a heading and describe the change. Only that section is replaced.');
  editCard.dataset.editOnly='true';
  const select=document.createElement('select');select.setAttribute('aria-label','Proposal section');
  const sectionPrompt=document.createElement('textarea');sectionPrompt.rows=3;sectionPrompt.placeholder='e.g. Explain the deliverables in more detail.';
  const sectionButton=button('Revise selected section',true);editCard.append(select,sectionPrompt,sectionButton);changes.after(editCard);

  const saveStatus=document.createElement('div');saveStatus.className='ux-status';saveStatus.textContent='Autosave is ready.';
  document.querySelector('.editor-header').after(saveStatus);
  const alertBox=document.createElement('div');alertBox.className='ux-alert';alertBox.hidden=true;
  document.querySelector('#create').prepend(alertBox);
  const originalToast=toast;
  toast=function(message){originalToast(message);if(/failed|error|rejected|limit|could not|exceeded|timed out|not found|unavailable|denied|missing|stopped/i.test(message)){alertBox.hidden=false;alertBox.textContent=message;}};

  // Save only if the database still matches the version this editor opened.
  const sync = { id:null, base:'', timer:null, inflight:null, conflict:false };
  let saveNoticeTimer = null;

function showSave(message, type = '') {
  clearTimeout(saveNoticeTimer);

  saveStatus.className = 'ux-status' + (type ? ' ux-' + type : '');
  saveStatus.textContent = message;
  saveStatus.hidden = false;

  const isSuccess =
    /^(Saved\.|All changes autosaved\.|Approved and saved\.)$/.test(message);

  if (type !== 'error' && isSuccess) {
    saveNoticeTimer = setTimeout(() => {
      saveStatus.hidden = true;
    }, 2500);
  }
}
  function resetSync(p) {clearTimeout(sync.timer);sync.id=p.id;sync.base=p.body;sync.conflict=false;sync.inflight=null;showSave('Saved.');}
  const oldOpen = openProposal;
  openProposal=function(p){oldOpen(p);resetSync(p);refreshAll();};

  async function flushAutosave(forceCheck=false) {
    clearTimeout(sync.timer);
    if (!current || sync.id!==current.id) return true;
    if (sync.conflict) {showSave('Autosave stopped: this proposal changed elsewhere. Copy your edits before reopening it.','error');return false;}
    if (sync.inflight) {await sync.inflight;return sync.conflict ? false : flushAutosave(forceCheck);}
    const value=$('body').value;
    if(value===sync.base && !forceCheck){if(dirty){dirty=false;updateApproval();}return true;}
    const id=sync.id, expected=sync.base; showSave('Saving...');
    const task=(async()=>{
      try {
        const saved=await api(`/api/proposal/${id}/autosave`,{body:value,expected_body:expected});
        if(sync.id!==id)return;
        sync.base=value; current.body=value; current.approved=saved.approved;
        if($('body').value===value){dirty=false;updateApproval();showSave('All changes autosaved.');}
        else showSave('Saving newer changes...');
      } catch(e) {
        if(sync.id!==id)return;
        sync.conflict=true;showSave(e.message,'error');
      }
    })();
    sync.inflight=task; await task;
    if(sync.inflight===task)sync.inflight=null;
    if(sync.id!==id)return false;
    if(sync.conflict)return false;
    if(sync.id===id && $('body').value!==sync.base)return flushAutosave();
    return true;
  }
  function scheduleSave() {
    if (!current || sync.id!==current.id)return;
    if(sync.conflict){showSave('Autosave stopped. Copy your edits before reopening the proposal.','error');return;}
    showSave('Unsaved changes — autosave pending.');clearTimeout(sync.timer);
    sync.timer=setTimeout(()=>{flushAutosave();},1200);
  }
  $('body').addEventListener('input',()=>{scheduleSave();refreshAll();});
  $('preview').addEventListener('input',()=>{scheduleSave();refreshAll();});

  function applyText(value) {
    $('body').value=value;
    $('body').dispatchEvent(new Event('input',{bubbles:true}));
    if($('preview').classList.contains('active'))preview();
    refreshAll();
  }
  function matches() {return [...$('body').value.matchAll(/\[\s*TO\s+CONFIRM\s*\]|\bTO\s+CONFIRM\b/gi)];}

  function findings() {
    const body=$('body').value,found=matches();const results=[];
    results.push({ok:found.length===0,label:found.length?`${found.length} TO CONFIRM item(s) remain.`:'No TO CONFIRM placeholders found.'});
    const draftTerms=/\bDRAFT\s*[-—–:]?\s*subject to approval\b/i.test(body);
    results.push({ok:!draftTerms,label:draftTerms?'Draft pricing or terms are marked for approval. Review them before export.':'Review all pricing, commitments and terms before approval.'});
    const warnings=(current?.warnings||[]).filter(x=>/failed|error|unverified|missing/i.test(x));
    if(warnings.length)results.push({ok:false,label:'Research needs attention: '+warnings.join(' ')});
    const count=(current?.research||[]).reduce((n,r)=>n+(r.sources||[]).length,0);
    results.push({ok:count>0,label:count?`${count} research source link(s) recorded. Verify relevant claims and dates.`:'No external research links recorded. Verify any external claims that require sources.'});
    const amountPattern=/\b(?:USD|US\$|INR|EUR|GBP|\$|₹)\s*[\d,]+(?:\.\d+)?\s*(?:per|\/)\s*month\b/gi;
    const amounts=[...new Set((body.match(amountPattern)||[]).map(x=>x.toLowerCase().replace(/\s+/g,' ')))];
    if(amounts.length>1)results.push({ok:false,label:'Multiple monthly prices found: '+amounts.join('; ')+'. Check whether they refer to different services.'});
    else results.push({ok:true,label:'Check quantities, timelines and meeting targets for consistency across the document.'});
    // LeadStrategus rules that can be checked from the text itself. Internal review notes are not sent to clients, so they are skipped.
    const client=body.split(/^#{1,6}\s+INTERNAL REVIEW\b/im)[0];
    const money=[['USD',/\bUSD\b|US\$|\$\s?\d/],['INR',/\bINR\b|₹|\bRs\.?\s?\d/],['EUR',/\bEUR\b|€/],['GBP',/\bGBP\b|£/],['AED',/\bAED\b/],['AUD',/\bAUD\b|A\$/],['SGD',/\bSGD\b|S\$/]].filter(x=>x[1].test(client)).map(x=>x[0]);
    const usd=money.filter(x=>!(x==='USD'&&(money.includes('AUD')||money.includes('SGD'))&&!/\bUSD\b|US\$/.test(client)));
    if(usd.length>1)results.push({ok:false,label:'More than one currency appears: '+usd.join(', ')+'. Use one currency throughout.'});
    else if(usd.length===1)results.push({ok:true,label:'One currency used throughout: '+usd[0]+'.'});
    const model=client.match(/performance[- ]based|outcome[- ]linked|pay[- ]per[- ](?:lead|meeting)|per[- ](?:lead|meeting) (?:fee|price|pricing)|cost per (?:lead|meeting)|success fee/i);
    if(model)results.push({ok:false,label:'Performance-based or per-result pricing wording found (“'+model[0]+'”). LeadStrategus does not offer this model.'});
    const trial=client.match(/\b(?:pilot|trial|experimental|experiment|proof of concept)\b/i);
    if(trial)results.push({ok:false,label:'The word “'+trial[0]+'” appears. Remove it unless this engagement really is a pilot.'});
    const known=new Set((current?.research||[]).flatMap(r=>(r.sources||[]).map(s=>String(s.url||'').replace(/\/+$/,'').toLowerCase())));
    const links=[...new Set((client.match(/https?:\/\/[^\s)<>\]]+/g)||[]).map(u=>u.replace(/[.,;:!?'"*_]+$/,'')))];
    const unknown=links.filter(u=>!known.has(u.replace(/\/+$/,'').toLowerCase()));
    if(unknown.length)results.push({ok:false,label:unknown.length+' link(s) in the proposal are not among the recorded research sources. Open each one to confirm it is real: '+unknown.slice(0,3).join(' , ')+(unknown.length>3?' …':'')});
    else if(links.length)results.push({ok:true,label:links.length+' link(s) in the proposal all come from the recorded research.'});
    if(count>0&&!/^#{1,6}\s+.*research sources/im.test(client))results.push({ok:false,label:'Research was used but the proposal has no “Research sources” list for the client.'});
    const qc=current?.analysis?.quality_check;
    if(qc?.error)results.push({ok:false,label:qc.error});
    else if(qc&&Array.isArray(qc.findings)){
      const must=qc.findings.filter(f=>f.severity==='must_fix'),rest=qc.findings.length-must.length;
      for(const f of must.slice(0,6))results.push({ok:false,label:'Quality check: '+f.issue});
      if(must.length>6)results.push({ok:false,label:(must.length-6)+' more quality-check issue(s) are listed under Research & checks.'});
      if(rest)results.push({ok:false,label:rest+' point(s) to double-check are listed under Research & checks.'});
      if(!qc.findings.length)results.push({ok:true,label:'The automatic quality check found no issues in the last AI-written version.'});
    }
    return results;
  }
  function refreshReadiness(){checkList.replaceChildren();for(const item of findings()){const row=document.createElement('div');row.className='ux-small ux-check';row.textContent=(item.ok?'✓ ':'! ')+item.label;checkList.append(row);}}

  function headings() {
    const body=$('body').value;const found=[...body.matchAll(/^(#{1,6})\s+(.+)$/gm)];
    return found.map((m,i)=>{
      const end=i+1<found.length ? found[i+1].index : body.length;
      return {start:m.index,end,heading:m[0],level:m[1].length};
    });
  }
  function refreshSections(){
    const previous=select.value;select.replaceChildren();const hs=headings();
    if(!hs.length){const option=document.createElement('option');option.value='';option.textContent='No headings found';select.append(option);return;}
    hs.forEach((h,i)=>{const option=document.createElement('option');option.value=String(i);option.textContent='— '.repeat(h.level-1)+h.heading.replace(/^#+\s*/,'');select.append(option);});
    if([...select.options].some(x=>x.value===previous))select.value=previous;
  }
  function refreshAll(){if(!current)return;refreshReadiness();refreshSections();}

  sectionButton.onclick=async()=>{
    if(!current)return;const instructions=sectionPrompt.value.trim();if(!instructions)return toast('Describe the section change first.');
    if(!await flushAutosave(true))return;
    const h=headings()[Number(select.value)];if(!h)return toast('Choose a section.');
    const original=$('body').value;const section=original.slice(h.start,h.end).trimEnd();
    busy(true,'Revising selected section','Claude is rewriting only the selected section.');sectionButton.disabled=true;
    try{
      const result=await api(`/api/proposal/${current.id}/revise-section`,{section,instructions});
      if($('body').value!==original)throw new Error('The draft changed while the section was being revised. Reopen it to see the saved version.');
      openProposal(result);sectionPrompt.value='';
      toast('Section updated. Review your changes.');
    }catch(e){toast(e.message);}finally{sectionButton.disabled=false;busy(false);}
  };

  historyButton.onclick=async()=>{
    if(!current)return;if(!await flushAutosave(true))return;
    try{
      const list=await api(`/api/proposal/${current.id}/versions`);historyList.replaceChildren();
      if(!list.length){historyList.textContent='No versions saved yet.';return;}
      list.forEach(version=>{
        const row=document.createElement('div');row.className='ux-row';
        const description=document.createElement('div');description.className='ux-small';
        description.textContent=version.event+' · '+new Date(version.created).toLocaleString()+'\n'+(version.excerpt||'').replace(/\s+/g,' ').slice(0,110);
        const restore=button('Restore');restore.disabled=current?.role==='viewer';restore.onclick=async()=>{
          if(!await flushAutosave(true))return;
          if(!await uiConfirm('Restore this version? The current version will remain in history and the restored proposal must be approved again.',{title:'Restore version',confirmLabel:'Restore'}))return;
          try{const p=await api(`/api/proposal/${current.id}/restore-version`,{version_id:version.id,expected_body:sync.base});openProposal(p);toast('Version restored.');}
          catch(e){showSave(e.message,'error');}
        };
        row.append(description,restore);historyList.append(row);
      });
    }catch(e){toast(e.message);}
  };

  // Wait for autosave before operations which replace or approve the draft.
  for(const id of ['saveDraft','revise','applyCategory']){
    const node=$(id),original=node.onclick;if(typeof original!=='function')continue;
    node.onclick=async function(event){if(!await flushAutosave(true))return;await original.call(this,event);if(current){sync.base=current.body;sync.id=current.id;refreshAll();}};
  }
  $('approve').onclick=async()=>{
    if(!current||!await flushAutosave(true))return;
    const summary=findings().map(x=>(x.ok?'✓ ':'! ')+x.label).join('\n');
    if(!await uiConfirm('Readiness check:\n\n'+summary+'\n\nHave you reviewed the entire proposal, including pricing and terms? Approve it for export and add its client-facing content to the shared reference library?',{kicker:'REVIEW & APPROVE',title:'Approve for export',confirmLabel:'Approve'}))return;
    try{current=await api(`/api/proposal/${current.id}/approve`,{body:$('body').value,confirmed:true});dirty=false;sync.base=current.body;updateApproval();showSave('Approved and saved.');toast('Proposal approved for export.');}
    catch(e){toast(e.message);}
  };

  // Recheck readiness before each export, including previously approved drafts.
  for(const id of ['docx', 'pdf']){
    const node=$(id), original=node.onclick;
    if(typeof original!=='function')continue;
    node.onclick=async function(event){
      if(!current || !await flushAutosave(true))return;
      const summary=findings().map(x=>(x.ok?'✓ ':'! ')+x.label).join('\n');
      if(!await uiConfirm('Before exporting, review these checks:\n\n'+summary+'\n\nExport this proposal?',{kicker:'DOWNLOAD',title:'Export proposal',confirmLabel:'Export'}))return;
      return original.call(this,event);
    };
  }

  if(current){resetSync(current);refreshAll();}
})();
// Collapsible proposal review sections. Append this block only once.
(() => {
      const panel = document.querySelector('#editor .review-panel');
      if (!panel || panel.dataset.reviewMenuInstalled === 'true') return;
      panel.dataset.reviewMenuInstalled = 'true';
      const style = document.createElement('style');
      style.textContent = `
    /* Review sections open individually and keep long contents contained. */
    #editor .review-panel .ls-review-menu > summary {
      cursor: pointer;
      list-style: none;
      position: relative;
      padding-right: 24px;
      color: inherit;
    }
    #editor .review-panel .ls-review-menu > summary::-webkit-details-marker { display: none; }
    #editor .review-panel .ls-review-menu > summary::after {
      content: "▾";
      position: absolute;
      top: 2px;
      right: 0;
      font-size: 16px;
    }
    #editor .review-panel .ls-review-menu[open] > summary::after { content: "▴"; }
    #editor .review-panel .ls-review-menu > summary:focus-visible {
      outline: 2px solid var(--ls-blue, #254d9f);
      outline-offset: 4px;
      border-radius: 3px;
    }
    #editor .review-panel .ls-review-menu > summary h3 { margin-bottom: 0; }
    #editor .review-panel .ls-review-content {
      max-height: min(40vh, 320px);
      overflow-y: auto;
      overscroll-behavior: contain;
      margin-top: 14px;
      padding-right: 4px;
      scrollbar-width: thin;
    }
    #editor .review-panel .ls-review-content .confirm-list,
    #editor .review-panel .ls-review-content .variable-list,
    #editor .review-panel .ls-review-content .ux-scroll {
      max-height: none;
      overflow: visible;
    }
  `;
      document.head.append(style);

      function makeMenu(card) {
        if (!card.matches('.card, .ux-card') || card.dataset.reviewMenu === 'true') return;
        const heading = Array.from(card.children).find(child => child.tagName === 'H3');
        if (!heading) return;
        card.dataset.reviewMenu = 'true';
        const step = Array.from(card.children).find(child => child.classList.contains('step'));
        const menu = document.createElement('details');
        menu.className = 'ls-review-menu';
        const summary = document.createElement('summary');
        if (step) summary.append(step);
        summary.append(heading);
        const contents = document.createElement('div');
        contents.className = 'ls-review-content';
        contents.tabIndex = 0;
        while (card.firstChild) contents.append(card.firstChild);
        menu.append(summary, contents);
        card.append(menu);
      }

      Array.from(panel.children).forEach(makeMenu);
      new MutationObserver(records => {
        for (const record of records) {
          for (const node of record.addedNodes) {
            if (node.nodeType === Node.ELEMENT_NODE) makeMenu(node);
          }
        }
      }).observe(panel, { childList: true });
    })();
// Organise the existing proposal toolbar and show active text formatting.
// Append this block once at the end of app.js.
(() => {
  const preview = document.getElementById('preview');
  if (!preview || preview.dataset.toolbarPolishInstalled === 'true') return;
  preview.dataset.toolbarPolishInstalled = 'true';

  const style = document.createElement('style');
  style.textContent = `
    #editor .editor-toolbar { align-items: flex-start; gap: 10px 14px; }
    #editor .editor-toolbar .ls-toolbar-group { display: flex; flex-direction: column; gap: 5px; }
    #editor .editor-toolbar .ls-toolbar-group-label { color: var(--ls-muted, #617089); font-size: 10px; font-weight: 700; letter-spacing: .04em; }
    #editor .editor-toolbar .ls-toolbar-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 5px; }
    #editor .editor-toolbar button[aria-pressed="true"] { background: #d8e6ff; border-color: #365e9e; color: #142d5b; }
    html[data-theme="dark"] #editor .editor-toolbar button[aria-pressed="true"] { background: #385276; border-color: #a7c7ff; color: #fff; }
    #editor .editor-toolbar button:focus-visible, #editor .editor-toolbar select:focus-visible { outline: 2px solid #5881c6; outline-offset: 2px; }
    #editor .editor-toolbar .tool-label { flex-basis: 100%; }
  `;
  document.head.append(style);

  const definitions = [
    ['History', ['Undo (Ctrl+Z)', 'Redo (Ctrl+Y)']],
    ['Font', ['Font family', 'Font size']],
    ['Text', ['Bold', 'Italic', 'Underline']],
    ['Paragraph', ['Paragraph style', 'Bulleted list', 'Numbered list']],
    ['Insert', ['Insert link', 'Insert a two-column table']]
  ];
  const commands = { Bold: 'bold', Italic: 'italic', Underline: 'underline' };

  function updateFormatting() {
    const toolbar = preview.querySelector('.editor-toolbar');
    const editable = preview.querySelector('.editable-proposal');
    if (!toolbar || !editable) return;
    const selection = window.getSelection();
    const inEditor = Boolean(selection && selection.rangeCount &&
      editable.contains(selection.anchorNode) && editable.contains(selection.focusNode));
    for (const [label, command] of Object.entries(commands)) {
      const button = toolbar.querySelector(`button[aria-label="${label}"]`);
      if (!button) continue;
      let active = false;
      if (inEditor && typeof document.queryCommandState === 'function') {
        try { active = Boolean(document.queryCommandState(command)); } catch (_) {}
      }
      button.setAttribute('aria-pressed', String(active));
    }
  }

  function organiseToolbar() {
    const bar = preview.querySelector('.editor-toolbar');
    if (!bar || bar.dataset.toolbarPolished === 'true') return;
    const controls = new Map();
    for (const node of bar.querySelectorAll('button[aria-label], select[aria-label]')) {
      controls.set(node.getAttribute('aria-label'), node);
    }
    // Leave an unfamiliar toolbar unchanged rather than moving the wrong controls.
    if (!definitions.every(([, names]) => names.every(name => controls.has(name)))) return;
    bar.dataset.toolbarPolished = 'true';
    const hint = bar.querySelector('.tool-label');
    for (const [label, names] of definitions) {
      const group = document.createElement('div');
      group.className = 'ls-toolbar-group';
      group.setAttribute('role', 'group');
      group.setAttribute('aria-label', label);
      const caption = document.createElement('span');
      caption.className = 'ls-toolbar-group-label';
      caption.setAttribute('aria-hidden', 'true');
      caption.textContent = label;
      const row = document.createElement('div');
      row.className = 'ls-toolbar-controls';
      for (const name of names) {
        const control = controls.get(name);
        if (!control.title) control.title = name;
        row.append(control);
      }
      group.append(caption, row);
      bar.append(group);
    }
    if (hint) bar.append(hint);
    bar.addEventListener('click', updateFormatting);
    updateFormatting();
  }

  document.addEventListener('selectionchange', updateFormatting);
  new MutationObserver(organiseToolbar).observe(preview, { childList: true });
  organiseToolbar();
})();
