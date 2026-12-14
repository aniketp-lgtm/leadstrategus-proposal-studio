(() => {
  const card = document.querySelector('#settings .settings-card');
  if (!card) return;
  const box = document.createElement('div');
  box.className = 'account-settings-controls';
  box.innerHTML = `
    <section class="account-section" aria-labelledby="accountProfileTitle">
      <header class="account-section-heading"><h3 id="accountProfileTitle">Profile</h3><p>Your display name and picture are stored in your account.</p></header>
      <div class="account-photo-area"><img id="accountPhoto" alt="Your profile picture" hidden></div>
      <form id="profileNameForm" class="account-form"><div class="account-field"><label for="profileName">Display name</label><input id="profileName" maxlength="100" autocomplete="name"></div><div class="account-actions"><button class="secondary" type="submit">Save name</button></div></form>
      <div class="account-field account-picture"><label for="profilePhoto">Profile picture</label><p class="account-help">JPEG, PNG or WebP · maximum 1 MB</p><input type="file" id="profilePhoto" accept="image/jpeg,image/png,image/webp" hidden><div class="account-actions"><button class="secondary" type="button" id="profileUpload">Upload picture</button><button class="secondary" type="button" id="profileRemove">Remove picture</button></div></div>
    </section>
    <section class="account-section" aria-labelledby="accountPasswordTitle">
      <header class="account-section-heading"><h3 id="accountPasswordTitle">Change password</h3><p>Changing your password signs you out on all devices.</p></header>
      <form id="changePasswordForm" class="account-form"><div class="account-field"><label for="currentPassword">Current password</label><input id="currentPassword" type="password" autocomplete="current-password" required></div><div class="account-field"><label for="nextPassword">New password</label><input id="nextPassword" type="password" minlength="8" autocomplete="new-password" required aria-describedby="passwordHelp"><p id="passwordHelp" class="account-help">Use at least 8 characters.</p></div><div class="account-field"><label for="confirmPassword">Confirm new password</label><input id="confirmPassword" type="password" minlength="8" autocomplete="new-password" required></div><div class="account-actions"><button class="primary" type="submit">Change password</button></div></form>
    </section><p id="profileMessage" role="status" class="account-message"></p>`;
  const accountStyles = document.createElement('style');
  accountStyles.textContent = `
    #settings .settings-card { max-width: 720px; }
    #settings .account-section { padding: 28px 0; border-top: 1px solid var(--ls-border, #dce6e2); }
    #settings .account-section:first-child { margin-top: 22px; }
    #settings .account-section-heading { margin-bottom: 22px; }
    #settings .account-section-heading h3 { margin: 0 0 8px; font-size: 17px; }
    #settings .account-section-heading p, #settings .account-help { margin: 0; color: var(--ls-muted, #70838b); font-size: 12px; line-height: 1.55; }
    #settings .account-form { display: grid; gap: 18px; max-width: 600px; }
    #settings .account-field { min-width: 0; }
    #settings .account-field label { display: block; margin: 0 0 8px; }
    #settings .account-field input:not([type=file]) { width: 100%; min-height: 44px; }
    #settings .account-field .account-help { margin-top: 6px; }
    #settings .account-picture { margin-top: 28px; }
    #settings .account-picture > input:not([hidden]) { display: block; max-width: 100%; margin: 14px 0; color: inherit; }
    #settings .account-picture .account-actions { margin-top: 14px; }
    #settings .account-actions { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
    #settings .account-actions button { margin: 0; }
    #settings .account-photo-area img { width: 80px; height: 80px; object-fit: cover; border-radius: 50%; margin: 0 0 20px; }
    #settings .account-photo-area img[hidden] { display: none; }
    #settings .account-message:not(:empty) { margin: 12px 0 0; color: var(--ls-muted, #526b72); font-size: 13px; }
    @media (max-width: 560px) { #settings .account-section { padding: 22px 0; } #settings .account-actions button { flex: 1 1 auto; } }
  `;
  document.head.append(accountStyles);
  card.append(box);
  const el = id => document.getElementById(id);
  function addStatus(container, id) {
    const note = document.createElement('p');
    note.id = id; note.className = 'account-message'; note.setAttribute('role', 'status');
    container.append(note);
  }
  addStatus(el('profileNameForm'), 'profileNameMessage');
  addStatus(box.querySelector('.account-picture'), 'profilePhotoMessage');
  addStatus(el('changePasswordForm'), 'profilePasswordMessage');
  const message = (text, id = 'profileMessage') => { el(id).textContent = text; };
  const accountEmail = el('accountEmail');
  const sidebarPhoto = document.createElement('img');
  sidebarPhoto.alt = 'Your profile picture'; sidebarPhoto.hidden = true;
  sidebarPhoto.style.cssText = 'width:30px;height:30px;border-radius:50%;object-fit:cover;vertical-align:middle;margin-right:8px';
  if (accountEmail) accountEmail.before(sidebarPhoto);
  async function load() {
    try {
      const data = await requestJson('/api/account/profile');
      el('profileName').value = data.display_name || '';
      const image = el('accountPhoto'); image.hidden = !data.has_photo;
      if (data.has_photo) image.src = '/api/account/photo?t=' + Date.now();
      else image.removeAttribute('src');
      sidebarPhoto.hidden = !data.has_photo;
      if (data.has_photo) sidebarPhoto.src = image.src; else sidebarPhoto.removeAttribute('src');
    } catch (err) { message(err.message); }
  }
  document.querySelectorAll('[data-page="settings"]').forEach(button => button.addEventListener('click', load));
  if (accountEmail) new MutationObserver(() => { if (accountEmail.textContent.includes('@')) load(); }).observe(accountEmail, {childList:true,characterData:true,subtree:true});
  el('profileNameForm').onsubmit = async e => { e.preventDefault(); try { await requestJson('/api/account/profile','PUT',{display_name:el('profileName').value}); message('Display name saved.', 'profileNameMessage'); } catch(err) { message(err.message, 'profileNameMessage'); } };
  el('profileUpload').onclick = () => {
    message('', 'profilePhotoMessage');
    el('profilePhoto').click();
  };
  el('profilePhoto').onchange = async () => {
    const input = el('profilePhoto');
    const file = input.files[0];
    if (!file) return;
    if (file.size > 1024 * 1024) {
      message('Choose an image that is no larger than 1 MB.', 'profilePhotoMessage');
      input.value = '';
      return;
    }
    const button = el('profileUpload');
    button.disabled = true;
    message('Uploading picture...', 'profilePhotoMessage');
    try {
      const encoded = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onerror = () => reject(new Error('Could not read the image.'));
        reader.onload = () => resolve(String(reader.result).split(',')[1]);
        reader.readAsDataURL(file);
      });
      await requestJson('/api/account/photo', 'PUT', {image_base64: encoded});
      await load();
      message('Profile picture saved.', 'profilePhotoMessage');
    } catch (err) {
      message(err.message, 'profilePhotoMessage');
    } finally {
      input.value = '';
      button.disabled = false;
    }
  };
  el('profileRemove').onclick = async () => { if (!await uiConfirm('Remove your profile picture?', {title: 'Remove picture', confirmLabel: 'Remove', danger: true})) return; try { await requestJson('/api/account/photo','DELETE');await load();message('Profile picture removed.', 'profilePhotoMessage'); } catch(err) { message(err.message, 'profilePhotoMessage'); } };
  el('changePasswordForm').onsubmit = async e => {
    e.preventDefault();if(el('nextPassword').value!==el('confirmPassword').value){message('The new passwords do not match.', 'profilePasswordMessage');return;}
    const submit=e.submitter;submit.disabled=true;
    try { await requestJson('/api/account/password','POST',{current_password:el('currentPassword').value,new_password:el('nextPassword').value});e.target.reset();window.showSignIn('Password changed. Please sign in again.'); }
    catch(err){message(err.message, 'profilePasswordMessage');} finally {submit.disabled=false;}
  };
})();

/* Confirm successful saves and removals, and greet the signed-in user. */
(() => {
  const status = document.createElement('div');
  status.className = 'account-global-notice';
  status.setAttribute('role', 'status');
  status.setAttribute('aria-live', 'polite');
  status.hidden = true;
  document.body.append(status);
  const style = document.createElement('style');
  style.textContent = `
    .account-global-notice { position:fixed; top:18px; right:20px; z-index:3000; max-width:min(380px,calc(100vw - 40px)); padding:12px 16px; border-radius:9px; background:#173b2f; color:#fff; box-shadow:0 8px 24px rgba(0,0,0,.25); font-size:13px; line-height:1.4; }
    .account-global-notice[hidden] { display:none !important; }
    .account-welcome { margin:0 0 18px; color:var(--ls-ink,#142743); font-size:20px; font-weight:700; letter-spacing:-.02em; }
    .account-welcome[hidden] { display:none !important; }
  `;
  document.head.append(style);
  let timer;
  function notify(text) {
    clearTimeout(timer); status.textContent = text; status.hidden = false;
    timer = setTimeout(() => { status.hidden = true; }, 3000);
  }
  const create = document.getElementById('create');
  const welcome = document.createElement('p'); welcome.className = 'account-welcome'; welcome.hidden = true;
  if (create) create.prepend(welcome);
  const originalFetch = window.fetch.bind(window);
  let welcomeGeneration = 0;
  async function refreshWelcome() {
    const generation = ++welcomeGeneration;
    if (!productionState.user) { welcome.hidden = true; welcome.textContent = ''; return; }
    try {
      const response = await originalFetch('/api/account/profile', {credentials:'same-origin', cache:'no-store'});
      if (!response.ok) return;
      const data = await response.json();
      if (generation !== welcomeGeneration || !productionState.user) return;
      const name = typeof data.display_name === 'string' ? data.display_name.trim() : '';
      welcome.textContent = name ? 'Welcome, ' + name : 'Welcome';
      welcome.hidden = false;
      // Sidebar account label: show the display name when one is set; the email stays available as a tooltip.
      const label = document.getElementById('accountEmail'), email = productionState.user.email || '', shown = name || email;
      if (label && shown) { if (label.textContent !== shown) label.textContent = shown; label.title = email; }
    } catch (_) { /* Keep the rest of the website usable if the profile is unavailable. */ }
  }
  const accountEmail = document.getElementById('accountEmail');
  if (accountEmail) new MutationObserver(() => { refreshWelcome(); }).observe(accountEmail, {childList:true, characterData:true, subtree:true});
  document.querySelectorAll('[data-page="create"]').forEach(button => button.addEventListener('click', refreshWelcome));
  const oldSignIn = window.showSignIn;
  if (typeof oldSignIn === 'function') window.showSignIn = function (...args) {
    ++welcomeGeneration; welcome.hidden = true; welcome.textContent = '';
    return oldSignIn.apply(this,args);
  };
  window.fetch = async function (input, init) {
    const response = await originalFetch(input, init);
    if (!response.ok) return response;
    try {
      const raw = typeof input === 'string' || input instanceof URL ? input : input.url;
      const url = new URL(raw, window.location.href);
      if (url.origin !== window.location.origin) return response;
      const method = String((init && init.method) || (input && input.method) || 'GET').toUpperCase();
      const path = url.pathname;
      let text = '';
      if (method === 'PUT' && path === '/api/account/profile') { text = 'Display name saved.'; refreshWelcome(); }
      else if (method === 'PUT' && path === '/api/account/photo') text = 'Profile picture saved.';
      else if (method === 'DELETE' && path === '/api/account/photo') text = 'Profile picture removed.';
      else if (method === 'POST' && path === '/api/account/password') text = 'Password changed.';
      else if (method === 'POST' && path === '/api/reference-proposals') text = 'Reference proposal saved.';
      else if (method === 'DELETE' && /^\/api\/reference-proposals\/[^/]+$/.test(path)) text = 'Reference proposal removed.';
      else if (method === 'DELETE' && /^\/api\/proposals\/[^/]+$/.test(path)) text = 'Proposal deleted.';
      else if (method === 'PUT' && /^\/api\/(workspaces\/[^/]+\/members|proposals\/[^/]+\/shares)$/.test(path)) text = 'Access saved.';
      else if (method === 'DELETE' && /^\/api\/(workspaces\/[^/]+\/members|proposals\/[^/]+\/shares)\/[^/]+$/.test(path)) text = 'Access removed.';
      else if (method === 'POST' && path === '/api/workspaces') text = 'Workspace created.';
      else if (method === 'POST' && /^\/api\/proposals\/[^/]+\/approve$/.test(path)) text = 'Proposal approved.';
      else if (method === 'POST' && /^\/api\/proposals\/[^/]+\/restore-version$/.test(path)) text = 'Version restored.';
      if (text) notify(text);
    } catch (_) { /* Notifications must never interfere with the request. */ }
    return response;
  };
  refreshWelcome();
})();
