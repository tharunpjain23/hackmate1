const SUB = {A: '', B: `<label>Team name</label><input id="r_tn"><label>Teammate handles (comma separated)</label><input id="r_h" placeholder="HackMate_1234, HackMate_5678">`,
  C: `<label>Team name</label><input id="r_tn"><label>Current members</label><input id="r_cs" type="number" value="1" min="1"><label>Vacant places</label><input id="r_v" type="number" value="1" min="1"><label>Skills needed</label><input id="r_sk" placeholder="react, design">`,
  D: `<label>Team name</label><input id="r_tn"><label>Other members' handles</label><input id="r_h">`};
const OPT = {A: 'Individual, seeking teammates', B: 'I have a team (send invites)', C: 'I have a team, need more members', D: 'Complete team'};
function regModal(hid) {
  modal(`<h2 class="text-xl font-bold mb-2">Register</h2>${Object.entries(OPT).map(([k, v]) => `<label class="flex gap-2 items-center text-sm text-slate-200"><input type="radio" name="opt" value="${k}" class="!w-auto" ${k == 'A' ? 'checked' : ''}> ${v}</label>`).join('')}<div id="sub"></div>
  <div class="flex gap-2 mt-4"><button class="btn" id="rgo">Register</button><button class="btn ghost" onclick="closeModal()">Cancel</button></div>`);
  document.querySelectorAll('[name=opt]').forEach(r => r.onchange = () => $('#sub').innerHTML = SUB[r.value]);
  const list = id => ($(id)?.value || '').split(',').map(s => s.trim()).filter(Boolean);
  $('#rgo').onclick = act(async () => {
    const o = document.querySelector('[name=opt]:checked').value, d = {team_name: $('#r_tn')?.value, handles: list('#r_h'), current_size: +$('#r_cs')?.value || 1, vacancies: +$('#r_v')?.value || 1, required_skills: list('#r_sk')};
    await api(`/hackathons/${hid}/register`, 'POST', {option: o, details: d}); closeModal();
  }, 'Registered');
}
let curH = null;
views.teams = async () => {
  const regs = (await api('/user/registrations')).registrations; curH = curH || regs[0]?.hackathon_id;
  if (!regs.length) return $('#view').innerHTML = '<p class="glass p-6">Register for a hackathon on Discover to start forming a team.</p>';
  $('#view').innerHTML = `<select id="th" class="mb-3 max-w-sm">${regs.map(r => `<option value="${r.hackathon_id}" ${r.hackathon_id == curH ? 'selected' : ''}>${esc(r.title)}</option>`).join('')}</select><div id="tb"></div>`;
  $('#th').onchange = e => { curH = +e.target.value; views.teams(); };
  const [t, s, o] = await Promise.all([api(`/hackathons/${curH}/team`), api(`/hackathons/${curH}/teammate-suggestions`), api(`/hackathons/${curH}/teams`)]);
  const mine = t.team;
  $('#tb').innerHTML = `<div class="glass p-4 mb-4"><h3 class="font-semibold">Your team</h3>${mine ? `<p class="text-sm">${esc(mine.name)} · ${mine.open_slots} open ${mine.is_complete ? '· complete' : ''}</p><p>${mine.members.map(m => `<span class="chip">${esc(m.anonymous_username)} (${m.role}${m.status == 'pending' ? ', invited' : ''})</span>`).join('')}</p>` : '<p class="text-sm text-slate-400">You are not on a team yet.</p>'}</div>
  <h3 class="font-semibold mb-2">Suggested teammates</h3><div class="grid sm:grid-cols-3 gap-3 mb-4">${s.users.map(u => `<div class="glass p-3 text-sm"><b>${esc(u.anonymous_username)}</b><div>${u.skills.map(k => `<span class="chip">${esc(k)}</span>`).join('')}</div>
    <div class="flex gap-1 mt-2">${mine && mine.creator_id === me.id ? `<button class="btn" onclick="inv(${mine.id},${u.id})">Invite</button>` : ''}<button class="btn ghost" onclick="dm(${curH},${u.id})">Message</button></div></div>`).join('') || '<p class="text-slate-500 text-sm">No one is looking yet.</p>'}</div>
  <h3 class="font-semibold mb-2">Teams recruiting</h3><div class="grid sm:grid-cols-3 gap-3">${o.teams.filter(x => !mine || x.id != mine.id).map(x => `<div class="glass p-3 text-sm"><b>${esc(x.name)}</b> · ${x.open_slots} open<div>${x.required_skills.map(k => `<span class="chip">${esc(k)}</span>`).join('')}</div><button class="btn mt-2" onclick="jr(${x.id})">Request to join</button></div>`).join('') || '<p class="text-slate-500 text-sm">No open teams.</p>'}</div>`;
};
const inv = act(async (t, u) => { await api(`/teams/${t}/invite`, 'POST', {user_id: u}); views.teams(); }, 'Invite sent');
const jr = act(async t => { await api(`/teams/${t}/join-request`, 'POST'); }, 'Request sent');
