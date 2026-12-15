/* Account, workspace and sharing controls for the production staging UI. */
(() => {
 const app=document.querySelector('.app'),screen=$('authScreen');
 let passwordOnly=false;
 const field=(id)=>document.getElementById(id);
 function card(title,subtitle,content){
  screen.hidden=false;app.setAttribute('inert','');
  screen.innerHTML=`<div class="auth-card"><div class="auth-brand"><img class="mark brand-symbol" src="/symbol.png" alt="LeadStrategus logo"><strong>LeadStrategus</strong></div><p class="step">PROPOSAL STUDIO</p><h1>${title}</h1><p class="small">${subtitle}</p>${content}<p id="authMessage" class="auth-message" role="status"></p></div>`;
 }
 function message(text){field('authMessage').textContent=text;}
 function wirePasswordToggle(){
  const input=field('authPassword'),button=field('togglePassword');
  button.onclick=()=>{
   const visible=input.type==='password';
   input.type=visible?'text':'password';
   button.textContent=visible?'Hide password':'Show password';
   button.setAttribute('aria-pressed',String(visible));
  };
 }
 function loginForm(note=''){
  card('Sign in',passwordOnly?'Use your LeadStrategus company email and password.':'Use your verified LeadStrategus company email.',`<form id="authForm"><label for="authEmail">Email</label><input id="authEmail" type="email" autocomplete="username" required maxlength="254"><label for="authPassword">Password</label><input id="authPassword" type="password" autocomplete="current-password" required maxlength="1024"><button class="secondary" id="togglePassword" type="button" aria-controls="authPassword" aria-pressed="false">Show password</button><button class="primary full" type="submit">Sign in</button></form><div class="auth-links"><button id="showSignup" type="button">Create an account</button>${passwordOnly?'':'<button id="showReset" type="button">Forgot password?</button><button id="showVerification" type="button">Resend verification email</button>'}</div>`);
  wirePasswordToggle();message(note);field('showSignup').onclick=signupForm;if(!passwordOnly){field('showReset').onclick=()=>emailForm('reset-request');field('showVerification').onclick=()=>emailForm('verification-request');}
  field('authForm').onsubmit=async e=>{e.preventDefault();const button=e.submitter;button.disabled=true;
   try{await requestJson('/api/auth/login','POST',{email:field('authEmail').value.trim(),password:field('authPassword').value});await startSession();}
   catch(err){message(err.message)}finally{button.disabled=false;}};
 }
 function signupForm(){
  card('Create your account',passwordOnly?'Use your @leadstrategus.com email.':'Only verified @leadstrategus.com addresses can join.',`<form id="authForm"><label for="authEmail">Company email</label><input id="authEmail" type="email" autocomplete="username" required maxlength="254"><label for="authPassword">Password</label><input id="authPassword" type="password" autocomplete="new-password" minlength="8" required maxlength="1024"><button class="secondary" id="togglePassword" type="button" aria-controls="authPassword" aria-pressed="false">Show password</button><p class="footnote">Use at least 8 characters.</p><button class="primary full" type="submit">${passwordOnly?'Create account':'Send verification email'}</button></form><div class="auth-links"><button id="showLogin" type="button">Back to sign in</button></div>`);
  wirePasswordToggle();field('showLogin').onclick=()=>loginForm();field('authForm').onsubmit=async e=>{e.preventDefault();e.submitter.disabled=true;
   try{const x=await requestJson('/api/auth/signup','POST',{email:field('authEmail').value.trim(),password:field('authPassword').value});message(x.message);field('authPassword').value='';}catch(err){message(err.message)}finally{e.submitter.disabled=false;}};
 }
 function emailForm(kind){
  const reset=kind==='reset-request';card(reset?'Reset password':'Resend verification',reset?'Enter your company email to request a reset link.':'Enter your company email to request a verification link.',`<form id="authForm"><label for="authEmail">Company email</label><input id="authEmail" type="email" autocomplete="username" required maxlength="254"><button class="primary full" type="submit">Send email</button></form><div class="auth-links"><button id="showLogin" type="button">Back to sign in</button></div>`);
  field('showLogin').onclick=()=>loginForm();field('authForm').onsubmit=async e=>{e.preventDefault();e.submitter.disabled=true;
   try{const x=await requestJson('/api/auth/'+kind,'POST',{email:field('authEmail').value.trim()});message(x.message)}catch(err){message(err.message)}finally{e.submitter.disabled=false;}};
 }
 function resetForm(token){
  card('Choose a new password','Your reset link can be used once.',`<form id="authForm"><label for="newPassword">New password</label><input id="newPassword" type="password" autocomplete="new-password" minlength="8" maxlength="1024" required><label for="confirmPassword">Confirm password</label><input id="confirmPassword" type="password" autocomplete="new-password" minlength="8" maxlength="1024" required><button class="primary full" type="submit">Reset password</button></form><div class="auth-links"><button id="showLogin" type="button">Back to sign in</button></div>`);
  field('showLogin').onclick=()=>loginForm();field('authForm').onsubmit=async e=>{e.preventDefault();if(field('newPassword').value!==field('confirmPassword').value)return message('Passwords do not match.');e.submitter.disabled=true;
   try{await requestJson('/api/auth/reset','POST',{token,password:field('newPassword').value});loginForm('Password reset. Sign in with your new password.')}catch(err){message(err.message)}finally{e.submitter.disabled=false;}};
 }
 window.showSignIn=function(note){
  productionState.user=null;productionState.workspaces=[];productionState.workspaceId=null;current=null;dirty=false;
  sessionStorage.removeItem('leadstrategus_active_job');field('body').value='';field('preview').replaceChildren();field('instructions').value='';field('client').value='';field('notes').value='';field('files').value='';field('proposalList').replaceChildren();page('create');loginForm(note||'');
 };
 async function loadWorkspaces(preferred){
  const data=await requestJson('/api/workspaces');productionState.workspaces=data.workspaces;
  const select=field('workspaceSelect');select.replaceChildren();
  if(!data.workspaces.length){const o=document.createElement('option');o.value='';o.textContent='Create a workspace';select.append(o);productionState.workspaceId=null;}
  else{for(const w of data.workspaces){const o=document.createElement('option');o.value=w.id;o.textContent=w.name+' · '+w.role;select.append(o)}
   const wanted=preferred||productionState.workspaceId||localStorage.getItem('lead_workspace');productionState.workspaceId=data.workspaces.some(w=>w.id===wanted)?wanted:data.workspaces[0].id;select.value=productionState.workspaceId;localStorage.setItem('lead_workspace',productionState.workspaceId);}
  updateWorkspaceControls();
 }
 function selectedWorkspace(){return productionState.workspaces.find(w=>w.id===productionState.workspaceId)}
 /* First run: an account with no workspace sees one clear step instead of a form that cannot be submitted. */
 function syncFirstRun(){
  const create=field('create'),none=Boolean(productionState.user)&&!productionState.workspaces.length;let card=field('lsFirstRun');
  create.classList.toggle('ls-no-workspace',none);
  if(!none){if(card)card.remove();return}
  if(card)return;
  card=document.createElement('form');card.id='lsFirstRun';card.className='card ls-first-run';card.noValidate=true;
  card.innerHTML='<p class="step">START HERE</p><h3>First, name your workspace</h3><p class="small">A workspace is where your team\u2019s proposals are kept. Create one to start your first proposal \u2014 you can add more workspaces or share access later.</p><label for="lsFirstRunName">Workspace name</label><input id="lsFirstRunName" maxlength="120" autocomplete="off" value="My workspace"><button class="primary" type="submit">Create workspace <span>\u2192</span></button><ol class="ls-first-run-steps" aria-label="What happens next"><li class="is-current"><b>1</b>Name your workspace</li><li><b>2</b>Describe the client</li><li><b>3</b>Generate the proposal</li></ol>';
  card.onsubmit=async e=>{e.preventDefault();const name=field('lsFirstRunName').value.trim();if(!name){toast('Enter a workspace name.');field('lsFirstRunName').focus();return}
   e.submitter.disabled=true;try{const w=await requestJson('/api/workspaces','POST',{name});await loadWorkspaces(w.id);toast('Workspace created. Now tell us about the client.');field('client').focus()}catch(err){toast(err.message)}finally{e.submitter.disabled=false}};
  (create.querySelector('.two-col')||create.firstChild).before(card);
 }
 function updateWorkspaceControls(){syncFirstRun();const w=selectedWorkspace();field('shareWorkspace').disabled=!w||w.role!=='owner';$('generate').disabled=!w||w.role==='viewer';$('generate').title=!w?'Create a workspace first.':w.role==='viewer'?'An editor or owner must create proposals.':'';}
 async function startSession(){
  const me=await requestJson('/api/auth/me');productionState.user=me.user;await loadWorkspaces();
  field('accountEmail').textContent=me.user.email;field('accountDetail').textContent='Signed in as '+me.user.email;screen.hidden=true;screen.replaceChildren();app.removeAttribute('inert');
  if(window.refreshReferences)await window.refreshReferences();
  const pending=sessionStorage.getItem('leadstrategus_active_job');if(pending)followJob(pending);
 }
 field('workspaceSelect').onchange=e=>{productionState.workspaceId=e.target.value||null;if(productionState.workspaceId)localStorage.setItem('lead_workspace',productionState.workspaceId);updateWorkspaceControls();};
 field('createWorkspace').onclick=async()=>{const name=await uiPrompt('Name your new workspace:',{title:'New workspace',placeholder:'e.g. Enterprise team',confirmLabel:'Create workspace'});if(name===null)return;if(!name.trim())return toast('Enter a workspace name.');
  try{const w=await requestJson('/api/workspaces','POST',{name:name.trim()});await loadWorkspaces(w.id);toast('Workspace created.')}catch(err){toast(err.message)}};
 field('logout').onclick=async()=>{if(dirty&&!await uiConfirm('You have unsaved changes. Log out anyway?',{title:'Unsaved changes',confirmLabel:'Log out anyway',cancelLabel:'Stay signed in',danger:true}))return;
  try{await requestJson('/api/auth/logout','POST',{});window.showSignIn('You have signed out.')}catch(err){toast(err.message)}};

 // Every saved proposal is also checked by the server; these controls simply
 // make viewer permissions clear in the interface.
 const fileCard=document.createElement('div');fileCard.className='card';fileCard.innerHTML='<p class="step">CLIENT DOCUMENTS</p><h3>Uploaded files</h3><div id="proposalFiles" class="small">Open a proposal to see its files.</div>';
 document.querySelector('.review-panel').append(fileCard);
 async function loadProposalFiles(id){
  const box=field('proposalFiles');box.textContent='Loading files...';
  try{const data=await requestJson('/api/proposals/'+encodeURIComponent(id)+'/files');if(!current||current.id!==id)return;box.replaceChildren();
   if(!data.files.length){box.textContent='No original files saved for this proposal.';return;}
   for(const f of data.files){const row=document.createElement('div');row.className='file-download-row';const a=document.createElement('a');a.href='/api/proposals/'+encodeURIComponent(id)+'/files/'+encodeURIComponent(f.id);a.textContent=f.filename;a.setAttribute('download','');row.append(a);box.append(row);}
  }catch(err){if(current&&current.id===id)box.textContent='Could not load files: '+err.message;}
 }
 const jobCard=document.createElement('div');jobCard.className='card';jobCard.innerHTML='<p class="step">GENERATION</p><h3>Pending review</h3><div id="proposalJobs" class="small"></div>';document.querySelector('.review-panel').append(jobCard);
 async function loadProposalJobs(id){
  const box=field('proposalJobs');box.textContent='Checking saved jobs...';
  try{const data=await requestJson('/api/proposals/'+encodeURIComponent(id)+'/jobs');if(!current||current.id!==id)return;box.replaceChildren();
   const pending=data.jobs.filter(j=>j.status==='awaiting_review');if(!pending.length){box.textContent='No analysis awaiting review.';return;}
   for(const job of pending){const row=document.createElement('div');row.className='file-download-row';const label=document.createElement('span');label.textContent='Analysis ready for review. ';row.append(label);
    if(current.role!=='viewer'){const b=document.createElement('button');b.className='secondary';b.type='button';b.textContent='Review analysis';b.onclick=()=>followJob(job.id);row.append(b);}box.append(row);}
  }catch(err){if(current&&current.id===id)box.textContent='Could not load jobs: '+err.message;}
 }
 const baseOpen=openProposal;openProposal=function(p){baseOpen(p);applyRole();loadProposalFiles(p.id);loadProposalJobs(p.id);};
 const basePreview=preview;preview=function(){basePreview();applyRole();};
 function applyRole(){
  if(!current)return;const viewer=current.role==='viewer';field('body').readOnly=viewer;
  for(const id of ['saveDraft','approve','revise','applyCategory'])field(id).disabled=viewer;
  field('shareProposal').disabled=current.role!=='owner';
  document.querySelectorAll('[data-edit-only] button,[data-edit-only] select,[data-edit-only] textarea,.editor-toolbar button,.editor-toolbar select').forEach(node=>node.disabled=viewer);
  if(viewer)document.querySelectorAll('#preview [contenteditable]').forEach(node=>{node.contentEditable='false'});
  if(viewer)field('editStatus').textContent=(current.approved?'Approved · ':'Draft · ')+'view-only access';
 }
  const dlg=document.createElement('dialog');dlg.className='share-dialog';dlg.innerHTML=`<form method="dialog" class="share-top"><h3 id="shareTitle">Manage access</h3><button class="secondary" aria-label="Close">×</button></form><p class="small" id="shareHelp"></p><form id="shareForm"><label for="shareEmail">Company email</label><input id="shareEmail" type="email" required placeholder="colleague@leadstrategus.com"><label for="shareRole">Access</label><select id="shareRole"><option value="viewer">Viewer</option><option value="editor">Editor</option></select><button class="primary" type="submit">Share</button></form><p id="shareMessage" class="small" role="status"></p><div id="shareList"></div>`;document.body.append(dlg);
 let shareScope=null;
 async function drawShares(){
  const data = await requestJson(shareScope.path);
  const rows = data.members || data.shares || [];

  field('shareList').replaceChildren();

  for (const member of rows) {
    const row = document.createElement('div');
    row.className = 'share-row';

    const info = document.createElement('span');
    info.textContent = member.email;
    row.append(info);

    if (member.role === 'owner') {
      const label = document.createElement('span');
      label.textContent = 'Owner';
      row.append(label);
    } else {
      const role = document.createElement('select');
      role.className = 'share-role-select';
      role.setAttribute('aria-label', 'Access for ' + member.email);

      for (const value of ['viewer', 'editor']) {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = value === 'viewer' ? 'Viewer' : 'Editor';
        role.append(option);
      }

      role.value = member.role;

      role.onchange = async () => {
        const previous = member.role;
        role.disabled = true;
        field('shareMessage').textContent = 'Updating access...';

        try {
          await requestJson(shareScope.path, 'PUT', {
            email: member.email,
            role: role.value
          });

          field('shareMessage').textContent = 'Access updated.';
          await drawShares();
        } catch (err) {
          role.value = previous;
          field('shareMessage').textContent = err.message;
        } finally {
          role.disabled = false;
        }
      };

      const remove = document.createElement('button');
      remove.className = 'secondary';
      remove.type = 'button';
      remove.textContent = 'Remove';

      remove.onclick = async () => {
        const confirmed = await uiConfirm(
          'Are you sure you want to remove ' + member.email +
          ' from this sharing list? They may still have access through another share.',
          {title: 'Remove access', confirmLabel: 'Remove', danger: true}
        );
        if (!confirmed) return;
        remove.disabled = true;
        try {
          await requestJson(
            shareScope.path + '/' + encodeURIComponent(member.id),
            'DELETE'
          );
          await drawShares();
        } catch (err) {
          field('shareMessage').textContent = err.message;
          remove.disabled = false;
        }
      };

      row.append(role, remove);
    }

    field('shareList').append(row);
  }
}
 async function showShare(scope){
  if(scope==='workspace'){const w=selectedWorkspace();if(!w||w.role!=='owner')return;shareScope={path:'/api/workspaces/'+encodeURIComponent(w.id)+'/members'};field('shareTitle').textContent='Share workspace';field('shareHelp').textContent='Members can see every proposal in this workspace.';}
  else{if(!current||current.role!=='owner')return;shareScope={path:'/api/proposals/'+encodeURIComponent(current.id)+'/shares'};field('shareTitle').textContent='Share proposal';field('shareHelp').textContent='Only this proposal and its attached files are shared; workspace access is separate.';}
  field('shareMessage').textContent='';field('shareEmail').value='';dlg.showModal();try{await drawShares()}catch(err){field('shareMessage').textContent=err.message}
 }
 field('shareWorkspace').onclick=()=>showShare('workspace');field('shareProposal').onclick=()=>showShare('proposal');
 field('shareForm').onsubmit=async e=>{e.preventDefault();e.submitter.disabled=true;try{await requestJson(shareScope.path,'PUT',{email:field('shareEmail').value.trim(),role:field('shareRole').value});field('shareEmail').value='';field('shareMessage').textContent='Access updated.';await drawShares()}catch(err){field('shareMessage').textContent=err.message}finally{e.submitter.disabled=false;}};
 async function boot(){
  const locationPath=window.location.pathname,token=new URLSearchParams(location.search).get('token');
  if((locationPath==='/verify-email'||locationPath==='/reset-password')&&token){history.replaceState(null,'','/');
   if(locationPath==='/reset-password')return resetForm(token);
   card('Verifying your email','Please wait while we verify your account.','');
   try{await requestJson('/api/auth/verify','POST',{token});loginForm('Email verified. You can sign in now.')}catch(err){loginForm(err.message)}return;
  }
  try{await startSession()}catch{window.showSignIn()}
 }
 (async()=>{try{const r=await fetch('/api/auth/config',{cache:'no-store'});if(r.ok)passwordOnly=Boolean((await r.json()).password_only);}catch{}app.setAttribute('inert','');boot();})();
})();
