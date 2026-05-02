/* ── ApplyTrack app.js ─────────────────────────────────────────── */
const $ = id => document.getElementById(id);
const $$ = sel => document.querySelectorAll(sel);

// ── Toast ──────────────────────────────────────────────────────────
function toast(msg, type = 'info') {
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.innerHTML = `<span>${type==='success'?'✓':type==='error'?'✕':'ℹ'}</span> ${msg}`;
  $('toast-container').appendChild(el);
  setTimeout(() => el.remove(), 3200);
}

// ── Helpers ────────────────────────────────────────────────────────
function statusClass(s){ return 's-'+(s||'').toLowerCase(); }
function barClass(s)   { return 'bar-'+(s||'').toLowerCase(); }
function avatarClass(c){ const a=['av-0','av-1','av-2','av-3','av-4']; let h=0; for(let ch of (c||'')) h=(h*31+ch.charCodeAt(0))%a.length; return a[h]; }
function initials(c)   { return (c||'??').trim().slice(0,2).toUpperCase(); }
function fmtDate(d)    { if(!d)return'—'; return new Date(d+'T00:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'}); }
function todayISO()    { return new Date().toISOString().split('T')[0]; }
function ext(fn)       { return (fn||'').split('.').pop().toLowerCase(); }
function fileIcon(fn)  { const e=ext(fn); return e==='pdf'?'📄':e==='doc'||e==='docx'?'📝':'🖼️'; }

// ── State ──────────────────────────────────────────────────────────
let applications = [], currentView = 'dashboard', openAppId = null, isGridView = true;
let currentTags  = []; // tags for current add/edit modal

// ── Navigation ─────────────────────────────────────────────────────
function setView(view) {
  currentView = view;
  $$('.view').forEach(v => v.classList.remove('active'));
  $$('.nav-item').forEach(n => n.classList.remove('active'));
  const vEl = $('view-'+view), nEl = document.querySelector(`[data-view="${view}"]`);
  if(vEl) vEl.classList.add('active');
  if(nEl) nEl.classList.add('active');
  const titles = {dashboard:'Dashboard', applications:'Applications', reminders:'Reminders', settings:'Settings'};
  $('topbar-title').textContent = titles[view] || 'ApplyTrack';
  if(view==='dashboard')    loadDashboard();
  if(view==='applications') loadApplications();
  if(view==='reminders')    loadReminders();
  if(view==='settings')     loadSettings();
  if(window.innerWidth<=768) $('sidebar').classList.remove('open');
}

$$('.nav-item').forEach(n => n.addEventListener('click', e => { e.preventDefault(); setView(n.dataset.view); }));
$$('.see-all').forEach(a => a.addEventListener('click', e => { e.preventDefault(); setView(a.dataset.view||'applications'); }));
$('hamburger').addEventListener('click', () => $('sidebar').classList.toggle('open'));

// ── User Info ──────────────────────────────────────────────────────
async function loadUserInfo() {
  try {
    const res = await fetch('/api/auth/me');
    if(res.status===401){ window.location.href='/login'; return; }
    const user = await res.json();
    $('user-name').textContent   = user.name;
    $('user-email').textContent  = user.email;
    $('user-avatar').textContent = (user.name||'?').slice(0,1).toUpperCase();
    document.querySelector('.welcome-text h1').textContent = `Welcome, ${user.name.split(' ')[0]}! 👋`;
  } catch{}
}
$('btn-logout').addEventListener('click', async () => {
  await fetch('/api/auth/logout',{method:'POST'});
  window.location.href='/login';
});

// ── Dashboard ──────────────────────────────────────────────────────
async function loadDashboard() {
  try {
    const [statsRes, appsRes, remRes] = await Promise.all([
      fetch('/api/stats'), fetch('/api/applications'), fetch('/api/reminders')
    ]);
    const stats = await statsRes.json();
    applications = await appsRes.json();
    const reminders = await remRes.json();

    $('stat-total').textContent     = stats.total;
    $('stat-active').textContent    = stats.active;
    $('stat-recent').textContent    = stats.recent;
    $('stat-reminders').textContent = reminders.length;

    const badge = $('reminder-badge');
    if(reminders.length){ badge.style.display=''; badge.textContent=reminders.length; }
    else badge.style.display='none';

    // Pipeline
    const order = ['Applied','Screening','Interview','Assessment','Offer','Accepted','Rejected','Withdrawn'];
    const byStatus = {}; stats.by_status.forEach(r => byStatus[r.status]=r.cnt);
    const max = Math.max(...Object.values(byStatus), 1);
    $('pipeline').innerHTML = order.map(s=>{
      const cnt=byStatus[s]||0, pct=Math.round(cnt/max*100);
      return `<div class="pipeline-row">
        <div class="pipeline-label">${s}</div>
        <div class="pipeline-bar-wrap"><div class="pipeline-bar ${barClass(s)}" style="width:${pct}%"></div></div>
        <div class="pipeline-count">${cnt}</div>
      </div>`;
    }).join('');

    // Recent
    const recent = applications.slice(0,6);
    $('recent-list').innerHTML = recent.length
      ? recent.map(a=>`<div class="recent-item" data-id="${a.id}">
          <div class="recent-avatar ${avatarClass(a.company)}">${initials(a.company)}</div>
          <div class="recent-info"><div class="recent-company">${a.company}</div><div class="recent-role">${a.role}</div></div>
          <span class="status-chip ${statusClass(a.status)}">${a.status}</span>
        </div>`).join('')
      : '<div style="color:var(--text-muted);font-size:.88rem;text-align:center;padding:20px">No applications yet.</div>';
    $$('#recent-list .recent-item').forEach(el => el.addEventListener('click',()=>openDrawer(+el.dataset.id)));

    // Tags cloud
    const tagCloud = $('tags-cloud');
    if(stats.top_tags && stats.top_tags.length) {
      tagCloud.innerHTML = stats.top_tags.map(([tag,cnt])=>
        `<div class="tag-cloud-item" onclick="filterByTag('${tag}')">🏷️ ${tag} <span class="tag-cnt">${cnt}</span></div>`
      ).join('');
    } else {
      tagCloud.innerHTML = '<span style="color:var(--text-muted);font-size:.85rem">No tags yet — add skills to your applications!</span>';
    }
  } catch(e){ toast('Failed to load dashboard','error'); }
}

function filterByTag(tag) {
  setView('applications');
  setTimeout(()=>{ $('filter-tag').value=tag; loadApplications(); }, 100);
}

// ── Applications ───────────────────────────────────────────────────
async function loadApplications() {
  try {
    const params = new URLSearchParams();
    const status = $('filter-status').value;
    const typ    = $('filter-type').value;
    const tag    = $('filter-tag').value;
    const q      = $('search-input').value;
    if(status) params.set('status',status);
    if(typ)    params.set('type',typ);
    if(tag)    params.set('tag',tag);
    if(q)      params.set('q',q);
    const res = await fetch('/api/applications?'+params);
    applications = await res.json();
    renderApps(applications);
    populateTagFilter();
  } catch{ toast('Failed to load applications','error'); }
}

async function populateTagFilter() {
  const res   = await fetch('/api/applications');
  const apps  = await res.json();
  const tags  = new Set();
  apps.forEach(a => (a.tags||[]).forEach(t => tags.add(t)));
  const sel = $('filter-tag');
  const cur = sel.value;
  sel.innerHTML = '<option value="">All Tags</option>' + [...tags].sort().map(t=>`<option ${t===cur?'selected':''}>${t}</option>`).join('');
}

function renderApps(apps) {
  const container = $('apps-container'), empty = $('empty-state');
  if(!apps.length){ container.innerHTML=''; empty.style.display=''; return; }
  empty.style.display='none';
  container.innerHTML = apps.map((a,i)=>{
    const tagsHtml = (a.tags||[]).length ? `<div class="app-tags">${a.tags.map(t=>`<span class="app-tag">${t}</span>`).join('')}</div>` : '';
    const resumeIcon = a.resume_path ? '<span title="Resume attached" style="color:var(--green);font-size:.8rem">📎</span>' : '';
    if(!isGridView) return `<div class="app-card" data-id="${a.id}" style="animation-delay:${i*.04}s">
      <div class="app-card-top" style="margin-bottom:0;flex-shrink:0">
        <div class="app-avatar ${avatarClass(a.company)}">${initials(a.company)}</div>
      </div>
      <div class="app-card-body" style="flex:1">
        <div class="app-company">${a.company} ${resumeIcon}</div>
        <div class="app-role" style="margin-bottom:0">${a.role}</div>
        ${tagsHtml}
      </div>
      <div style="display:flex;flex-direction:column;align-items:flex-end;gap:4px;flex-shrink:0">
        <span class="status-chip ${statusClass(a.status)}">${a.status}</span>
        <span class="type-chip">${a.type}</span>
        <div style="font-size:.72rem;color:var(--text-muted)">${fmtDate(a.applied_on)}</div>
      </div>
    </div>`;

    return `<div class="app-card" data-id="${a.id}" style="animation-delay:${i*.04}s">
      <div class="app-card-top">
        <div class="app-avatar ${avatarClass(a.company)}">${initials(a.company)}</div>
        <div style="display:flex;gap:8px;align-items:flex-start">
          <div class="app-card-chips"><span class="type-chip">${a.type}</span></div>
          <div class="priority-dot p-${(a.priority||'medium').toLowerCase()}" title="${a.priority} priority"></div>
        </div>
      </div>
      <div class="app-company">${a.company} ${resumeIcon}</div>
      <div class="app-role">${a.role}</div>
      ${tagsHtml}
      <div class="app-card-footer" style="margin-top:12px">
        <span class="status-chip ${statusClass(a.status)}">${a.status}</span>
        <div class="app-meta">
          ${a.location?`<div class="app-meta-item"><svg viewBox="0 0 24 24"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0118 0z"/><circle cx="12" cy="10" r="3"/></svg>${a.location}</div>`:''}
          ${a.applied_on?`<div class="app-meta-item"><svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>${fmtDate(a.applied_on)}</div>`:''}
        </div>
      </div>
    </div>`;
  }).join('');
  $$('.app-card').forEach(el => el.addEventListener('click',()=>openDrawer(+el.dataset.id)));
}

$('view-grid-btn').addEventListener('click',()=>{ isGridView=true; $('apps-container').className='apps-container grid-view'; $('view-grid-btn').classList.add('active'); $('view-list-btn').classList.remove('active'); renderApps(applications); });
$('view-list-btn').addEventListener('click',()=>{ isGridView=false; $('apps-container').className='apps-container list-view'; $('view-list-btn').classList.add('active'); $('view-grid-btn').classList.remove('active'); renderApps(applications); });
$('filter-status').addEventListener('change',()=>loadApplications());
$('filter-type').addEventListener('change',()=>loadApplications());
$('filter-tag').addEventListener('change',()=>loadApplications());
let searchTimer;
$('search-input').addEventListener('input',()=>{ clearTimeout(searchTimer); searchTimer=setTimeout(()=>{ if(currentView==='applications') loadApplications(); else setView('applications'); },320); });
$('empty-add-btn').addEventListener('click', openAddModal);

// ── Drawer ─────────────────────────────────────────────────────────
async function openDrawer(id) {
  openAppId = id;
  try {
    const res = await fetch('/api/applications/'+id);
    const a   = await res.json();
    $('d-company').textContent = a.company;
    $('d-role').textContent    = a.role;

    const tagsHtml = (a.tags||[]).length
      ? `<div class="drawer-field"><div class="drawer-field-label">Skills / Tags</div><div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:4px">${a.tags.map(t=>`<span class="tag-pill">${t}</span>`).join('')}</div></div>` : '';

    const resumeHtml = `<div class="resume-section">
      <div class="resume-section-title">📎 Resume / CV</div>
      ${a.resume_path ? `<div class="resume-uploaded">
        <div class="resume-file-name">${fileIcon(a.resume_path)} ${a.resume_path.split('_').slice(2).join('_') || a.resume_path}</div>
        <div class="resume-actions">
          <a class="btn-resume-view" href="/static/uploads/${a.resume_path}" target="_blank">View</a>
          <button class="btn-resume-del" onclick="deleteResume(${a.id})">🗑</button>
        </div>
      </div>` : `<div class="resume-upload-area" onclick="document.getElementById('resume-file-${a.id}').click()">
        <input type="file" id="resume-file-${a.id}" accept=".pdf,.doc,.docx,.png,.jpg,.jpeg" onchange="uploadResume(${a.id},this)"/>
        <div style="font-size:1.5rem">📎</div>
        <p>Click to attach resume (PDF, DOC, DOCX, PNG, JPG)</p>
      </div>`}
    </div>`;

    $('drawer-body').innerHTML = `
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <span class="status-chip ${statusClass(a.status)}">${a.status}</span>
        <span class="type-chip" style="background:var(--bg-card2);padding:4px 10px;border-radius:99px;font-size:.72rem">${a.type}</span>
        <span style="padding:4px 10px;border-radius:99px;font-size:.72rem;background:var(--bg-card2);color:var(--text-secondary)">${a.priority} Priority</span>
      </div>
      ${field('Location',a.location)} ${field('Salary/Stipend',a.salary)}
      ${field('Applied On',fmtDate(a.applied_on))} ${field('Deadline',fmtDate(a.deadline))}
      ${a.url?`<div class="drawer-field"><div class="drawer-field-label">Job URL</div><div class="drawer-field-value"><a href="${a.url}" target="_blank" rel="noopener">View Posting ↗</a></div></div>`:''}
      ${tagsHtml}
      ${a.notes?`<div class="drawer-field"><div class="drawer-field-label">Notes</div><div class="drawer-notes">${a.notes}</div></div>`:''}
      ${resumeHtml}
      <div class="drawer-field"><div class="drawer-field-label">Last Updated</div><div class="drawer-field-value" style="color:var(--text-muted);font-size:.82rem">${new Date(a.updated_at).toLocaleString('en-IN')}</div></div>
    `;
    $('drawer-overlay').classList.add('open');
    $('detail-drawer').classList.add('open');
  } catch{ toast('Failed to load details','error'); }
}

function field(label,val) {
  if(!val||val==='—') return '';
  return `<div class="drawer-field"><div class="drawer-field-label">${label}</div><div class="drawer-field-value">${val}</div></div>`;
}
function closeDrawer(){ $('drawer-overlay').classList.remove('open'); $('detail-drawer').classList.remove('open'); }
$('drawer-close').addEventListener('click',closeDrawer);
$('drawer-overlay').addEventListener('click',closeDrawer);
$('d-edit').addEventListener('click',()=>{ closeDrawer(); openEditModal(openAppId); });
$('d-delete').addEventListener('click',async()=>{
  if(!confirm('Delete this application?')) return;
  await fetch('/api/applications/'+openAppId,{method:'DELETE'});
  closeDrawer(); toast('Application deleted','success');
  if(currentView==='dashboard') loadDashboard(); else loadApplications();
});

// ── Resume Upload ──────────────────────────────────────────────────
async function uploadResume(appId, input) {
  if(!input.files[0]) return;
  const fd = new FormData(); fd.append('resume',input.files[0]);
  try {
    const res  = await fetch(`/api/applications/${appId}/resume`,{method:'POST',body:fd});
    const data = await res.json();
    if(!res.ok){ toast(data.error||'Upload failed','error'); return; }
    toast('Resume uploaded!','success');
    openDrawer(appId);
    if(currentView==='dashboard') loadDashboard(); else loadApplications();
  } catch{ toast('Upload failed','error'); }
}

async function deleteResume(appId) {
  if(!confirm('Remove this resume?')) return;
  await fetch(`/api/applications/${appId}/resume`,{method:'DELETE'});
  toast('Resume removed','success');
  openDrawer(appId);
  if(currentView==='dashboard') loadDashboard(); else loadApplications();
}

// ── Tags Input ─────────────────────────────────────────────────────
function renderTagPills() {
  $('tags-input-tags').innerHTML = currentTags.map(t=>
    `<span class="tag-pill">${t}<button onclick="removeTag('${t}')">×</button></span>`
  ).join('');
}
function removeTag(t){ currentTags=currentTags.filter(x=>x!==t); renderTagPills(); }
function addTag(t){
  t = t.trim().replace(/,+$/,'').trim();
  if(!t||currentTags.includes(t)) return;
  currentTags.push(t); renderTagPills();
}
$('tags-input').addEventListener('keydown',e=>{
  if(e.key==='Enter'||e.key===','){ e.preventDefault(); addTag($('tags-input').value); $('tags-input').value=''; }
});
$('tags-input').addEventListener('blur',()=>{ if($('tags-input').value.trim()){ addTag($('tags-input').value); $('tags-input').value=''; } });

// ── Add/Edit Modal ─────────────────────────────────────────────────
function openAddModal() {
  $('modal-title').textContent='New Application'; $('app-id').value='';
  ['company','role','location','salary','url','notes'].forEach(f=>$('f-'+f).value='');
  $('f-type').value='Job'; $('f-status').value='Applied'; $('f-priority').value='Medium';
  $('f-applied').value=todayISO(); $('f-deadline').value='';
  currentTags=[]; renderTagPills();
  $('app-modal').classList.add('open');
}

async function openEditModal(id) {
  try {
    const res = await fetch('/api/applications/'+id);
    const a   = await res.json();
    $('modal-title').textContent='Edit Application'; $('app-id').value=a.id;
    $('f-company').value=a.company||''; $('f-role').value=a.role||'';
    $('f-type').value=a.type||'Job'; $('f-status').value=a.status||'Applied';
    $('f-priority').value=a.priority||'Medium'; $('f-location').value=a.location||'';
    $('f-salary').value=a.salary||''; $('f-applied').value=a.applied_on||'';
    $('f-deadline').value=a.deadline||''; $('f-url').value=a.url||'';
    $('f-notes').value=a.notes||'';
    currentTags=[...(a.tags||[])]; renderTagPills();
    $('app-modal').classList.add('open');
  } catch{ toast('Failed to load','error'); }
}

function closeModal(){ $('app-modal').classList.remove('open'); }
$('modal-close').addEventListener('click',closeModal);
$('btn-cancel').addEventListener('click',closeModal);
$('btn-open-add').addEventListener('click',openAddModal);
$('app-modal').addEventListener('click',e=>{ if(e.target===$('app-modal')) closeModal(); });

$('btn-save').addEventListener('click',async()=>{
  const company=$('f-company').value.trim(), role=$('f-role').value.trim();
  if(!company||!role){ toast('Company and Role are required','error'); return; }
  // Add any pending tag input
  if($('tags-input').value.trim()){ addTag($('tags-input').value); $('tags-input').value=''; }

  const payload={
    company,role, type:$('f-type').value, status:$('f-status').value,
    priority:$('f-priority').value, location:$('f-location').value.trim(),
    salary:$('f-salary').value.trim(), applied_on:$('f-applied').value,
    deadline:$('f-deadline').value, url:$('f-url').value.trim(),
    notes:$('f-notes').value.trim(), tags:currentTags
  };
  const id=$('app-id').value;
  try {
    const res=await fetch('/api/applications'+(id?'/'+id:''),{
      method:id?'PUT':'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
    });
    if(!res.ok) throw new Error();
    closeModal(); toast(id?'Application updated!':'Application added!','success');
    if(currentView==='dashboard') loadDashboard(); else loadApplications();
  } catch{ toast('Save failed','error'); }
});

// ── Reminders ──────────────────────────────────────────────────────
async function loadReminders() {
  try {
    const res      = await fetch('/api/reminders/all');
    const all      = await res.json();
    const dueRes   = await fetch('/api/reminders');
    const due      = await dueRes.json();

    const list=$('reminder-list'), empty=$('reminder-empty');
    const badge=$('reminder-badge');
    if(due.length){ badge.style.display=''; badge.textContent=due.length; }
    else badge.style.display='none';
    $('stat-reminders').textContent=due.length;

    if(!all.length){ list.innerHTML=''; empty.style.display=''; return; }
    empty.style.display='none';

    const dueIds = new Set(due.map(r=>r.id));
    const dueItems    = all.filter(r=>!r.done && dueIds.has(r.id));
    const upcoming    = all.filter(r=>!r.done && !dueIds.has(r.id));
    const doneItems   = all.filter(r=>r.done);

    function renderR(r,i){
      return `<div class="reminder-item ${r.done?'done-item':''}" style="animation-delay:${i*.05}s">
        ${!r.done?`<button class="reminder-check" data-id="${r.id}" title="Mark done">✓</button>`:'<div style="width:22px;height:22px;border-radius:50%;background:rgba(62,207,142,.15);display:grid;place-items:center;color:var(--green);font-size:.75rem">✓</div>'}
        <div class="reminder-info">
          <div class="reminder-title">${r.title}</div>
          ${r.company?`<div class="reminder-meta">${r.company} — ${r.role||''}</div>`:''}
        </div>
        <div style="display:flex;align-items:center;gap:8px">
          <div class="reminder-date">📅 ${fmtDate(r.remind_on)}</div>
          <button class="btn-resume-del" style="font-size:.75rem" onclick="deleteReminder(${r.id})">🗑</button>
        </div>
      </div>`;
    }

    let html='';
    if(dueItems.length)  html+=`<div class="reminder-section-title">⚠️ Due / Overdue</div>`+dueItems.map(renderR).join('');
    if(upcoming.length)  html+=`<div class="reminder-section-title">📅 Upcoming</div>`+upcoming.map(renderR).join('');
    if(doneItems.length) html+=`<div class="reminder-section-title">✅ Completed</div>`+doneItems.map(renderR).join('');
    list.innerHTML = html;

    $$('.reminder-check').forEach(btn=>btn.addEventListener('click',async()=>{
      await fetch('/api/reminders/'+btn.dataset.id+'/done',{method:'PUT'});
      toast('Reminder done ✓','success'); loadReminders();
    }));
  } catch{ toast('Failed to load reminders','error'); }
}

async function deleteReminder(rid){
  if(!confirm('Delete this reminder?')) return;
  await fetch('/api/reminders/'+rid,{method:'DELETE'});
  toast('Reminder deleted','success'); loadReminders();
}

async function updateReminderBadge(){
  try{
    const r=await(await fetch('/api/reminders')).json();
    const b=$('reminder-badge');
    if(r.length){b.style.display='';b.textContent=r.length;}else b.style.display='none';
    if($('stat-reminders')) $('stat-reminders').textContent=r.length;
  }catch{}
}

function openReminderModal(){
  $('r-title').value=''; $('r-date').value=todayISO();
  fetch('/api/applications').then(r=>r.json()).then(apps=>{
    $('r-app').innerHTML='<option value="">-- none --</option>'+apps.map(a=>`<option value="${a.id}">${a.company} — ${a.role}</option>`).join('');
  });
  $('reminder-modal').classList.add('open');
}
$('btn-add-reminder').addEventListener('click',openReminderModal);
$('reminder-modal-close').addEventListener('click',()=>$('reminder-modal').classList.remove('open'));
$('r-cancel').addEventListener('click',()=>$('reminder-modal').classList.remove('open'));
$('reminder-modal').addEventListener('click',e=>{ if(e.target===$('reminder-modal')) $('reminder-modal').classList.remove('open'); });
$('r-save').addEventListener('click',async()=>{
  const title=$('r-title').value.trim(), dt=$('r-date').value;
  if(!title||!dt){toast('Title and date required','error');return;}
  await fetch('/api/reminders',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({title,remind_on:dt,app_id:$('r-app').value||null})});
  $('reminder-modal').classList.remove('open');
  toast('Reminder saved!','success'); loadReminders();
});

// ── Settings ───────────────────────────────────────────────────────
async function loadSettings(){
  try{
    const res=await fetch('/api/settings');
    const s=await res.json();
    $('st-name').value=s.name||'';
    $('st-smtp-email').value=s.smtp_email||'';
    $('st-smtp-pw').value='';
    $('st-email-toggle').checked=!!s.email_reminders;
  }catch{}
}

$('btn-save-profile').addEventListener('click',async()=>{
  const name=$('st-name').value.trim();
  if(!name){toast('Name required','error');return;}
  const res=await fetch('/api/settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({name})});
  if(res.ok){toast('Profile saved!','success');loadUserInfo();}else toast('Save failed','error');
});

$('btn-save-pw').addEventListener('click',async()=>{
  const pw=$('st-pw').value, cpw=$('st-cpw').value;
  if(!pw){toast('Enter a new password','error');return;}
  if(pw!==cpw){toast('Passwords do not match','error');return;}
  const res=await fetch('/api/settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({new_password:pw})});
  if(res.ok){toast('Password updated!','success');$('st-pw').value='';$('st-cpw').value='';}else toast('Update failed','error');
});

$('btn-save-email').addEventListener('click',async()=>{
  const payload={
    smtp_email:$('st-smtp-email').value.trim(),
    smtp_password:$('st-smtp-pw').value,
    email_reminders:$('st-email-toggle').checked
  };
  const res=await fetch('/api/settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  if(res.ok) toast('Email settings saved!','success'); else toast('Save failed','error');
});

$('btn-test-email').addEventListener('click',async()=>{
  toast('Sending test email…','info');
  const res=await fetch('/api/email/test',{method:'POST'});
  const d=await res.json();
  if(d.ok) toast('Test email sent! Check your inbox.','success');
  else toast(d.error||'Failed — check SMTP settings','error');
});

// ── Init ───────────────────────────────────────────────────────────
loadUserInfo();
loadDashboard();
updateReminderBadge();
