let me = null; const views = {};
const TABS = [['discover','Discover','compass'],['post','Post Event','plus'],['teams','Teams','users'],['chat','Chat','comments'],['dashboard','Dashboard','chart-pie']];
async function boot(u) {
  if (u) me = u; else try { me = (await api('/auth/me')).user; } catch {}
  $('#nav').innerHTML = TABS.map(t => `<button class="nv" data-v="${t[0]}" onclick="go('${t[0]}')">${t[1]}</button>`).join('');
  $('#tabs').innerHTML = TABS.map(t => `<button class="nv text-center" data-v="${t[0]}" onclick="go('${t[0]}')"><i class="fa-solid fa-${t[2]}"></i><div class="text-[10px]">${t[1]}</div></button>`).join('');
  $('#auth').onclick = () => me ? act(async () => { await api('/auth/logout', 'POST'); me = null; boot(); go('discover'); })() : authModal();
  $('#auth').textContent = me ? `${me.anonymous_username} · Log out` : 'Log in';
  if (me) connectWS(); go('discover');
}
function go(v) {
  document.querySelectorAll('[data-v]').forEach(b => b.classList.toggle('on', b.dataset.v === v));
  if (!me && v !== 'discover') return authModal();
  views[v]().catch(e => toast(e.message, true));
}
function authModal() {
  modal(`<h2 class="text-xl font-bold mb-2">Log in or sign up</h2><p class="text-sm text-slate-400">Other users only ever see your anonymous handle.</p>
  <label>Email</label><input id="em" type="email"><label>Password (6+ characters)</label><input id="pw" type="password"><label>College</label><input id="co">
  <div class="flex gap-2 mt-4"><button class="btn" id="li">Log in</button><button class="btn ghost" id="su">Sign up</button></div>
  <div id="demo" class="mt-4 text-sm"></div>`);
  const send = p => async () => {
    const bs = [$('#li'), $('#su')]; bs.forEach(x => x.disabled = true); $('#' + (p == 'login' ? 'li' : 'su')).textContent = 'Please wait…';
    try { const d = await api('/auth/' + p, 'POST', {email: $('#em').value, password: $('#pw').value, college: $('#co').value}); closeModal(); toast('Welcome to HackMate'); boot(d.user); }
    catch (e) { toast(e.message, true); bs.forEach(x => x.disabled = false); $('#li').textContent = 'Log in'; $('#su').textContent = 'Sign up'; }
  };
  $('#li').onclick = send('login'); $('#su').onclick = send('register');
  api('/auth/demo-users').then(d => $('#demo').innerHTML = 'Quick switch: ' + d.users.map(u => `<button class="chip" onclick="demo(${u.id})">${esc(u.anonymous_username)}</button>`).join(''));
}
const demo = act(async id => { const d = await api('/auth/demo-users', 'POST', {user_id: id}); closeModal(); boot(d.user); });
const card = h => `<div class="glass p-4 flex flex-col gap-2"><div class="font-semibold">${esc(h.title)}</div>
  <div class="text-xs text-slate-400"><i class="fa-solid fa-location-dot"></i> ${esc(h.city)} · ${esc(h.college_name)}${h.distance_km != null ? ` · ${h.distance_km} km` : ''}</div>
  <div class="text-xs">${esc(h.event_date)} · ${esc(h.duration)} · team ${h.min_team_size}–${h.max_team_size}</div>
  <button class="btn mt-auto" onclick="details(${h.id})">View details</button></div>`;
views.discover = async () => {
  $('#view').innerHTML = `<section class="glass p-6 mb-4"><h1 class="text-3xl font-bold brand">Find a hackathon. Find your team. Stay anonymous.</h1><p class="text-slate-400 mt-1">Every participant appears only as a handle like HackMate_4821.</p></section>
  <div class="glass p-3 grid grid-cols-2 md:grid-cols-6 gap-2 mb-4"><input id="fq" placeholder="Search"><input id="fc" placeholder="College"><input id="fci" placeholder="City">
  <select id="fd"><option value="">Any date</option><option value="7days">Next 7 days</option><option value="30days">Next 30 days</option><option value="weekend">This weekend</option></select>
  <input id="fs" type="number" min="1" placeholder="Team size"><div class="flex gap-1"><select id="fm"><option value="">Any distance</option><option>25</option><option>100</option><option>500</option></select><button class="btn ghost" title="Use my location" onclick="gps()"><i class="fa-solid fa-crosshairs"></i></button></div></div><div id="grid" class="grid sm:grid-cols-2 lg:grid-cols-3 gap-3"></div>`;
  document.querySelectorAll('#view input,#view select').forEach(e => e.oninput = loadH); loadH();
};
let geo = null; const gps = () => navigator.geolocation?.getCurrentPosition(p => { geo = [p.coords.latitude, p.coords.longitude]; toast('Location set'); loadH(); }, () => toast('Location blocked; pick a city instead', true));
async function loadH() {
  const q = new URLSearchParams({q: $('#fq').value, college: $('#fc').value, city: $('#fci').value, date_filter: $('#fd').value, team_size: $('#fs').value});
  if (geo) { q.set('lat', geo[0]); q.set('lon', geo[1]); q.set('max_dist', $('#fm').value); }
  [...q].forEach(([k, v]) => !v && q.delete(k));
  const d = await api('/hackathons?' + q); $('#grid').innerHTML = d.hackathons.map(card).join('') || '<p class="text-slate-400">No hackathons match. Clear a filter or post your own.</p>';
}
const details = act(async id => {
  const h = await api('/hackathons/' + id), mine = me && me.id === h.created_by;
  modal(`<h2 class="text-xl font-bold">${esc(h.title)}</h2><p class="text-sm my-2">${esc(h.description)}</p><p class="text-xs text-slate-400">${esc(h.location)}, ${esc(h.city)}<br>Event ${esc(h.event_date)} · Register by ${esc(h.registration_deadline)}<br>Eligibility: ${esc(h.eligibility)}</p>
  <div class="flex gap-2 mt-4"><button class="btn" onclick="regModal(${id})">Register</button>${mine ? `<button class="btn ghost" onclick="editH(${id})">Edit</button><button class="btn red" onclick="delH(${id})">Delete</button>` : ''}<button class="btn ghost" onclick="closeModal()">Close</button></div>`);
});
const delH = act(async id => { if (!confirm('Delete this hackathon?')) return; await api('/hackathons/' + id, 'DELETE'); closeModal(); go('discover'); }, 'Deleted');
const editH = act(async id => { closeModal(); views.post(await api('/hackathons/' + id)); });
const F = ['title','college_name','city','location','event_date','registration_deadline','duration','min_team_size','max_team_size','eligibility','description'];
views.post = async (h = {}) => {
  $('#view').innerHTML = `<div class="glass p-5 max-w-2xl mx-auto"><div class="flex justify-between"><h2 class="text-xl font-bold">${h.id ? 'Edit' : 'Post'} hackathon</h2><button class="btn ghost" onclick="sample()">Sample City Fill</button></div>` +
    F.map(k => `<label>${k.replace(/_/g, ' ')}</label>${k == 'description' ? `<textarea id="p_${k}" rows="3">${esc(h[k])}</textarea>` : `<input id="p_${k}" ${/date|deadline/.test(k) ? 'type="date"' : /size/.test(k) ? 'type="number"' : ''} value="${esc(h[k])}">`}`).join('') +
    `<button class="btn mt-4" onclick="savePost(${h.id || 0})">${h.id ? 'Save changes' : 'Publish'}</button></div>`; window._h = h;
};
const sample = () => Object.entries({city: 'Hubballi', college_name: 'KLE Tech', location: 'KLE Tech campus', duration: '24 hours', min_team_size: 2, max_team_size: 4, eligibility: 'All college students'}).forEach(([k, v]) => $('#p_' + k).value = v);
const savePost = act(async id => {
  const b = {latitude: window._h.latitude ?? 15.3647, longitude: window._h.longitude ?? 75.124}; F.forEach(k => b[k] = $('#p_' + k).value);
  await api(id ? '/hackathons/' + id : '/hackathons', id ? 'PUT' : 'POST', b); go('discover');
}, 'Published');
views.dashboard = async () => {
  const d = await api('/user/dashboard'), s = d.stats;
  const li = (a, f) => a.map(f).join('') || '<p class="text-slate-500 text-sm">Nothing yet.</p>';
  $('#view').innerHTML = `<div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">${[['Registered Events', s.registered], ['Hosted Hackathons', s.hosted], ['Pending Invitations', s.pending_invitations], ['Active Chats', s.active_chats]].map(x => `<div class="glass p-4"><div class="text-3xl font-bold">${x[1]}</div><div class="text-xs text-slate-400">${x[0]}</div></div>`).join('')}</div>
  <div class="grid md:grid-cols-2 gap-3">
  <div class="glass p-4"><h3 class="font-semibold mb-2">Registered events & teams</h3>${li(d.registrations, r => `<p class="text-sm">${esc(r.title)} · ${esc(r.event_date)} ${r.team ? `<span class="chip">${esc(r.team.name)}</span>` : ''}</p>`)}</div>
  <div class="glass p-4"><h3 class="font-semibold mb-2">Hosted by you</h3>${li(d.hosted, h => `<p class="text-sm">${esc(h.title)} <button class="chip" onclick="details(${h.id})">open</button></p>`)}</div>
  <div class="glass p-4"><h3 class="font-semibold mb-2">Invitations</h3>${li(d.invitations, i => `<p class="text-sm">${esc(i.invited_by)} invited you to ${esc(i.team_name)} <button class="chip" onclick="resp('invitations',${i.id},'accept')">accept</button><button class="chip" onclick="resp('invitations',${i.id},'decline')">decline</button></p>`)}</div>
  <div class="glass p-4"><h3 class="font-semibold mb-2">Join requests</h3>${li(d.join_requests, i => `<p class="text-sm">${esc(i.requester)} wants to join ${esc(i.team_name)} <button class="chip" onclick="resp('join-requests',${i.id},'accept')">accept</button><button class="chip" onclick="resp('join-requests',${i.id},'decline')">decline</button></p>`)}</div>
  <div class="glass p-4"><h3 class="font-semibold mb-2">Upcoming dates</h3>${li(d.upcoming, u => `<p class="text-sm">${esc(u.event_date)} · ${esc(u.title)}</p>`)}</div>
  <div class="glass p-4"><h3 class="font-semibold"><i class="fa-solid fa-shield-halved"></i> Zero contact leakage</h3><p class="text-sm text-slate-400 mt-1">Your email and personal details never appear in rosters, chats or API responses seen by others.</p></div></div>`;
};
const resp = act(async (k, id, a) => { await api(`/${k}/${id}/respond`, 'POST', {action: a}); views.dashboard(); }, 'Updated');
