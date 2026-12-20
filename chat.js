let ws = null, cur = null;
function connectWS() {
  if (ws) { ws.onclose = null; ws.close(); }
  ws = new WebSocket((location.protocol == 'https:' ? 'wss://' : 'ws://') + location.host + '/api/chat/ws');
  ws.onmessage = e => { const d = JSON.parse(e.data);
    if (d.type == 'message') { if (cur == d.message.conversation_id) openChat(cur); else toast('New message from ' + d.message.sender); }
    if (d.type == 'typing' && cur == d.conversation_id) { const t = $('#typ'); if (t) { t.textContent = 'typing…'; setTimeout(() => t.textContent = '', 1500); } }
    if (d.type == 'team_updated') toast('Team updated');
    if (d.type == 'error') toast(d.error, true); };
  ws.onclose = () => me && setTimeout(connectWS, 3000);
}
const dm = act(async (hid, uid) => { const c = await api('/conversations', 'POST', {hackathon_id: hid, user_id: uid}); cur = c.id; go('chat'); });
views.chat = async () => {
  const cs = (await api('/conversations')).conversations;
  $('#view').innerHTML = `<div class="glass grid md:grid-cols-[280px_1fr] h-[70vh] overflow-hidden"><div class="border-r border-white/10 p-2 overflow-auto"><input id="cq" placeholder="Search chats" class="mb-2">
  <div id="cl">${cs.map(c => `<button class="w-full text-left p-2 rounded-lg hover:bg-white/10 cq" data-n="${esc(c.other.anonymous_username)}" onclick="openChat(${c.id})"><span class="${c.online ? 'pulse' : ''}"></span> <b class="text-sm">${esc(c.other.anonymous_username)}</b>${c.unread ? `<span class="chip ml-1">${c.unread}</span>` : ''}<div class="text-xs text-slate-400 truncate">${esc(c.last)}</div></button>`).join('') || '<p class="text-sm text-slate-500 p-2">No chats yet. Message a suggested teammate.</p>'}</div></div><div id="cm" class="flex flex-col p-3"><p class="text-slate-500 m-auto">Select a conversation</p></div></div>`;
  $('#cq').oninput = e => document.querySelectorAll('.cq').forEach(b => b.style.display = b.dataset.n.toLowerCase().includes(e.target.value.toLowerCase()) ? '' : 'none');
  window._cs = cs; if (cur) openChat(cur);
};
async function openChat(id) {
  cur = id; const c = (window._cs || []).find(x => x.id == id), ms = (await api(`/conversations/${id}/messages`)).messages;
  $('#cm').innerHTML = `<div class="flex items-center gap-2 pb-2 border-b border-white/10"><b>${esc(c?.other.anonymous_username || 'Chat')}</b><span id="typ" class="text-xs text-slate-400 flex-1"></span>
  <button class="btn ghost" onclick="rep(${c?.other.id})">Report</button><button class="btn red" onclick="blk(${c?.other.id})">Block</button></div>
  <div class="text-xs text-indigo-300 bg-indigo-500/10 rounded-lg p-2 my-2"><i class="fa-solid fa-lock"></i> Anonymous chat. Don't share contact details.</div>
  <div id="ms" class="flex-1 overflow-auto flex flex-col">${ms.map(m => `<div class="bub ${m.mine ? 'me' : 'th'}">${esc(m.text)}</div>`).join('')}</div>
  <div class="flex gap-2 mt-2"><input id="mi" placeholder="Write a message"><button class="btn" onclick="sendMsg()">Send</button></div>`;
  $('#mi').oninput = () => ws?.readyState == 1 && ws.send(JSON.stringify({type: 'typing', conversation_id: id}));
  $('#mi').onkeydown = e => e.key == 'Enter' && sendMsg(); $('#ms').scrollTop = 1e9;
}
function sendMsg() { const t = $('#mi').value.trim(); if (!t) return; if (ws?.readyState == 1) ws.send(JSON.stringify({type: 'send_message', conversation_id: cur, text: t})); else act(async () => { await api(`/conversations/${cur}/messages`, 'POST', {text: t}); openChat(cur); })(); $('#mi').value = ''; }
const blk = act(async id => { if (!confirm('Block this user?')) return; await api(`/users/${id}/block`, 'POST'); views.chat(); }, 'User blocked');
const rep = act(async id => { const r = prompt('What happened?'); if (r) await api(`/users/${id}/report`, 'POST', {reason: r}); }, 'Report sent');
