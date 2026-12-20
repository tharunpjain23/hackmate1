import json, math, re, random, os, datetime as dt, sqlite3
import tornado.ioloop, tornado.web, tornado.websocket
from database import conn, init, hash_pw, check_pw
from seed_data import seed

class Err(Exception):
    def __init__(s, msg, code=400): super().__init__(msg); s.code = code
ROUTES = []; SOCKS = {}
def route(m, p):
    def d(f): ROUTES.append((m, re.compile('^/api' + p + '$'), f)); return f
    return d
def need(h):
    v = h.get_secure_cookie('uid')
    if not v: raise Err('Please log in', 401)
    return int(v)
def pub(r): return {'id': r['id'], 'anonymous_username': r['anonymous_username'], 'college': r['college'], 'skills': json.loads(r['skills'] or '[]'), 'bio': r['bio']}
def user(c, uid): return c.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
def by_handle(c, h):
    r = c.execute('SELECT * FROM users WHERE anonymous_username=?', (h.strip(),)).fetchone()
    if not r: raise Err(f'Unknown handle {h}', 404)
    return r
def blocked(c, a, b): return c.execute('SELECT 1 FROM blocks WHERE (blocker_id=? AND blocked_id=?) OR (blocker_id=? AND blocked_id=?)', (a, b, b, a)).fetchone() is not None
def hack(c, hid):
    r = c.execute('SELECT * FROM hackathons WHERE id=?', (hid,)).fetchone()
    if not r: raise Err('Hackathon not found', 404)
    return dict(r)
def hav(a, b, c_, d):
    p = math.pi / 180; x = math.sin((c_ - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c_ * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))
def refresh_complete(c, tid):
    t = c.execute('SELECT max_size FROM teams WHERE id=?', (tid,)).fetchone()
    n = c.execute("SELECT COUNT(*) FROM team_members WHERE team_id=? AND status='accepted'", (tid,)).fetchone()[0]
    c.execute('UPDATE teams SET is_complete=? WHERE id=?', (1 if n >= t['max_size'] else 0, tid))
def team_view(c, tid):
    t = dict(c.execute('SELECT * FROM teams WHERE id=?', (tid,)).fetchone()); t['required_skills'] = json.loads(t['required_skills'] or '[]')
    t['members'] = [{'anonymous_username': r['anonymous_username'], 'user_id': r['user_id'], 'role': r['role'], 'status': r['status'], 'id': r['id']} for r in c.execute(
        "SELECT m.*,u.anonymous_username FROM team_members m JOIN users u ON u.id=m.user_id WHERE team_id=? AND status IN('accepted','pending')", (tid,))]
    t['open_slots'] = max(0, t['max_size'] - sum(1 for m in t['members'] if m['status'] == 'accepted')); return t
def push(uids, msg):
    for u in uids:
        for s in list(SOCKS.get(u, [])): s.write_message(json.dumps(msg))
def reg_insert(c, hid, uid, opt, det):
    c.execute('INSERT INTO registrations(hackathon_id,user_id,team_status_option,team_status_details) VALUES(?,?,?,?)', (hid, uid, opt, json.dumps(det)))
def my_team(c, hid, uid):
    return c.execute("SELECT t.id FROM teams t JOIN team_members m ON m.team_id=t.id WHERE t.hackathon_id=? AND m.user_id=? AND m.status='accepted'", (hid, uid)).fetchone()

# ---------- auth ----------
def login(h, c, u):
    h.set_secure_cookie('uid', str(u['id']), httponly=True, samesite='Lax'); return {'user': pub(u) | {'email_hidden': True}}
@route('POST', '/auth/register')
def register(h, c, b):
    em, pw = (b.get('email') or '').strip().lower(), b.get('password') or ''
    if '@' not in em or len(pw) < 6: raise Err('Valid email and 6+ character password required')
    if c.execute('SELECT 1 FROM users WHERE email=?', (em,)).fetchone(): raise Err('Email already registered', 409)
    for _ in range(50):
        hd = f'HackMate_{random.randint(1000, 9999)}'
        if not c.execute('SELECT 1 FROM users WHERE anonymous_username=?', (hd,)).fetchone(): break
    uid = c.execute('INSERT INTO users(email,password_hash,anonymous_username,college,skills,bio) VALUES(?,?,?,?,?,?)',
        (em, hash_pw(pw), hd, b.get('college', ''), json.dumps(b.get('skills', [])), b.get('bio', ''))).lastrowid
    c.commit(); return login(h, c, user(c, uid))
@route('POST', '/auth/login')
def do_login(h, c, b):
    u = c.execute('SELECT * FROM users WHERE email=?', ((b.get('email') or '').lower(),)).fetchone()
    if not u or not check_pw(b.get('password') or '', u['password_hash']): raise Err('Wrong email or password', 401)
    return login(h, c, u)
@route('POST', '/auth/logout')
def logout(h, c, b): h.clear_cookie('uid'); return {'ok': True}
@route('GET', '/auth/me')
def me(h, c, b): return {'user': pub(user(c, need(h)))}
@route('GET', '/auth/demo-users')
def demo_list(h, c, b): return {'users': [pub(r) for r in c.execute("SELECT * FROM users WHERE email LIKE '%@demo.hackmate'")]}
@route('POST', '/auth/demo-users')
def demo_login(h, c, b):
    u = c.execute("SELECT * FROM users WHERE id=? AND email LIKE '%@demo.hackmate'", (b.get('user_id'),)).fetchone()
    if not u: raise Err('Demo user not found', 404)
    return login(h, c, u)

# ---------- hackathons ----------
def validate_h(b):
    for k in ('title', 'event_date', 'registration_deadline'):
        if not b.get(k): raise Err(f'{k} is required')
    mn, mx = int(b.get('min_team_size') or 1), int(b.get('max_team_size') or 4)
    if mn < 1 or mn > mx: raise Err('Team sizes invalid: need 1 <= min <= max')
    if b['registration_deadline'] > b['event_date']: raise Err('Registration deadline must be on or before the event date')
    return mn, mx
HF = ['title', 'description', 'college_name', 'location', 'city', 'latitude', 'longitude', 'event_date', 'duration', 'registration_deadline', 'eligibility', 'poster_url', 'instructions']
@route('GET', '/hackathons')
def list_h(h, c, b):
    g = lambda k: h.get_argument(k, '')
    sql, p = 'SELECT * FROM hackathons WHERE 1=1', []
    if g('q'): sql += ' AND (title LIKE ? OR description LIKE ?)'; p += [f'%{g("q")}%'] * 2
    if g('college'): sql += ' AND college_name LIKE ?'; p.append(f'%{g("college")}%')
    if g('city'): sql += ' AND city LIKE ?'; p.append(f'%{g("city")}%')
    if g('team_size'): sql += ' AND min_team_size<=? AND max_team_size>=?'; p += [int(g('team_size'))] * 2
    t = dt.date.today(); f = g('date_filter')
    if f in ('7days', '30days'): sql += ' AND event_date BETWEEN ? AND ?'; p += [t.isoformat(), (t + dt.timedelta(days=7 if f == '7days' else 30)).isoformat()]
    if f == 'weekend':
        sat = t + dt.timedelta(days=(5 - t.weekday()) % 7); sql += ' AND event_date BETWEEN ? AND ?'; p += [sat.isoformat(), (sat + dt.timedelta(days=1)).isoformat()]
    rows = [dict(r) for r in c.execute(sql + ' ORDER BY event_date', p)]
    if g('lat') and g('lon'):
        la, lo = float(g('lat')), float(g('lon'))
        for r in rows: r['distance_km'] = round(hav(la, lo, r['latitude'], r['longitude']), 1) if r['latitude'] is not None else None
        if g('max_dist'): rows = [r for r in rows if r['distance_km'] is not None and r['distance_km'] <= float(g('max_dist'))]
        rows.sort(key=lambda r: (r['distance_km'] is None, r['distance_km']))
    return {'hackathons': rows}
@route('POST', '/hackathons')
def create_h(h, c, b):
    uid = need(h); mn, mx = validate_h(b)
    cur = c.execute(f'INSERT INTO hackathons({",".join(HF)},min_team_size,max_team_size,created_by) VALUES({",".join("?" * (len(HF) + 3))})',
        [b.get(k) for k in HF] + [mn, mx, uid]); return {'id': cur.lastrowid}
@route('GET', r'/hackathons/(\d+)')
def get_h(h, c, b, hid): return hack(c, hid)
@route('PUT', r'/hackathons/(\d+)')
def put_h(h, c, b, hid):
    uid = need(h)
    if hack(c, hid)['created_by'] != uid: raise Err('Only the organizer can edit', 403)
    mn, mx = validate_h(b)
    c.execute(f'UPDATE hackathons SET {",".join(k + "=?" for k in HF)},min_team_size=?,max_team_size=? WHERE id=?', [b.get(k) for k in HF] + [mn, mx, hid]); return {'ok': True}
@route('DELETE', r'/hackathons/(\d+)')
def del_h(h, c, b, hid):
    if hack(c, hid)['created_by'] != need(h): raise Err('Only the organizer can delete', 403)
    c.execute('DELETE FROM hackathons WHERE id=?', (hid,)); return {'ok': True}

# ---------- registration & teams ----------
def mk_team(c, hid, uid, name, max_size, skills=()):
    if not name: raise Err('Team name required')
    try: tid = c.execute('INSERT INTO teams(hackathon_id,name,creator_id,required_skills,max_size) VALUES(?,?,?,?,?)', (hid, name, uid, json.dumps(list(skills)), max_size)).lastrowid
    except sqlite3.IntegrityError: raise Err('Team name already taken for this event', 409)
    c.execute("INSERT INTO team_members(team_id,user_id,role,status) VALUES(?,?, 'leader','accepted')", (tid, uid)); return tid
@route('GET', r'/hackathons/(\d+)/register')
def reg_get(h, c, b, hid):
    r = c.execute('SELECT * FROM registrations WHERE hackathon_id=? AND user_id=?', (hid, need(h))).fetchone()
    return {'registration': dict(r) if r else None}
@route('POST', r'/hackathons/(\d+)/register')
def reg_post(h, c, b, hid):
    uid = need(h); hk = hack(c, hid); opt = b.get('option'); det = b.get('details') or {}
    if opt not in ('A', 'B', 'C', 'D'): raise Err('Choose option A, B, C or D')
    if dt.date.today().isoformat() > hk['registration_deadline']: raise Err('Registration has closed')
    if c.execute('SELECT 1 FROM registrations WHERE hackathon_id=? AND user_id=?', (hid, uid)).fetchone(): raise Err('Already registered', 409)
    reg_insert(c, hid, uid, opt, det); tid = None; mx = hk['max_team_size']
    if opt in ('B', 'D'):
        tid = mk_team(c, hid, uid, det.get('team_name'), mx)
        for hd in det.get('handles', []):
            o = by_handle(c, hd)
            if o['id'] == uid or blocked(c, uid, o['id']): continue
            if opt == 'D':
                if not c.execute('SELECT 1 FROM registrations WHERE hackathon_id=? AND user_id=?', (hid, o['id'])).fetchone(): reg_insert(c, hid, o['id'], 'D', det)
                c.execute("INSERT OR IGNORE INTO team_members(team_id,user_id,status) VALUES(?,?, 'accepted')", (tid, o['id']))
            else: c.execute("INSERT OR IGNORE INTO team_members(team_id,user_id,status) VALUES(?,?, 'pending')", (tid, o['id']))
        n = c.execute("SELECT COUNT(*) FROM team_members WHERE team_id=? AND status='accepted'", (tid,)).fetchone()[0]
        if n > mx: raise Err(f'Team exceeds max size of {mx}')
        if opt == 'D': c.execute('UPDATE teams SET is_complete=1 WHERE id=?', (tid,))
    elif opt == 'C':
        have = int(det.get('current_size', 1)); vac = int(det.get('vacancies', 1))
        if vac < 1 or have + vac > mx: raise Err(f'Team size must stay within {mx}')
        tid = mk_team(c, hid, uid, det.get('team_name'), have + vac, det.get('required_skills', []))
    refresh_complete(c, tid) if tid and opt != 'D' else None
    return {'ok': True, 'team_id': tid}
@route('GET', r'/hackathons/(\d+)/teammate-suggestions')
def suggest(h, c, b, hid):
    uid = need(h); out = []
    for r in c.execute("SELECT u.* FROM users u JOIN registrations g ON g.user_id=u.id WHERE g.hackathon_id=? AND u.id!=? AND g.team_status_option IN('A','C')", (hid, uid)):
        if my_team(c, hid, r['id']) and c.execute("SELECT t.is_complete FROM teams t JOIN team_members m ON m.team_id=t.id WHERE t.hackathon_id=? AND m.user_id=? AND m.status='accepted'", (hid, r['id'])).fetchone()[0]: continue
        if not blocked(c, uid, r['id']): out.append(pub(r))
    return {'users': out}
@route('GET', r'/hackathons/(\d+)/team')
def team_get(h, c, b, hid):
    t = my_team(c, hid, need(h)); return {'team': team_view(c, t['id']) if t else None}
@route('POST', r'/hackathons/(\d+)/team')
def team_update(h, c, b, hid):
    uid = need(h); t = my_team(c, hid, uid)
    if not t or team_view(c, t['id'])['creator_id'] != uid: raise Err('Only the team leader can update the team', 403)
    if 'required_skills' in b: c.execute('UPDATE teams SET required_skills=? WHERE id=?', (json.dumps(b['required_skills']), t['id']))
    if b.get('max_size'): c.execute('UPDATE teams SET max_size=? WHERE id=?', (int(b['max_size']), t['id']))
    refresh_complete(c, t['id']); return {'team': team_view(c, t['id'])}
@route('GET', r'/hackathons/(\d+)/teams')
def open_teams(h, c, b, hid):
    return {'teams': [team_view(c, r['id']) | {'creator_id': None} for r in c.execute('SELECT id FROM teams WHERE hackathon_id=? AND is_complete=0', (hid,))]}
@route('POST', r'/teams/(\d+)/invite')
def invite(h, c, b, tid):
    uid = need(h); t = team_view(c, tid)
    if t['creator_id'] != uid: raise Err('Only the leader can invite', 403)
    if t['is_complete']: raise Err('Team is already complete')
    o = by_handle(c, b['handle']) if b.get('handle') else user(c, b.get('user_id'))
    if not o or blocked(c, uid, o['id']): raise Err('Cannot invite this user', 403)
    if my_team(c, t['hackathon_id'], o['id']): raise Err('User is already on a team')
    try: c.execute("INSERT INTO team_members(team_id,user_id,status) VALUES(?,?, 'pending')", (tid, o['id']))
    except sqlite3.IntegrityError: raise Err('Already invited or requested', 409)
    push([o['id']], {'type': 'team_updated', 'team_id': tid}); return {'ok': True}
@route('POST', r'/teams/(\d+)/join-request')
def join_req(h, c, b, tid):
    uid = need(h); t = team_view(c, tid)
    if t['is_complete']: raise Err('Team is already complete')
    if not c.execute('SELECT 1 FROM registrations WHERE hackathon_id=? AND user_id=?', (t['hackathon_id'], uid)).fetchone(): raise Err('Register for the hackathon first')
    if my_team(c, t['hackathon_id'], uid): raise Err('You are already on a team')
    if blocked(c, uid, t['creator_id']): raise Err('Not allowed', 403)
    try: c.execute("INSERT INTO team_members(team_id,user_id,status) VALUES(?,?, 'join_request')", (tid, uid))
    except sqlite3.IntegrityError: raise Err('Already invited or requested', 409)
    push([t['creator_id']], {'type': 'team_updated', 'team_id': tid}); return {'ok': True}
def accept(c, m, t):
    c.execute("UPDATE team_members SET status='accepted' WHERE id=?", (m['id'],))
    c.execute("UPDATE team_members SET status='rejected' WHERE user_id=? AND id!=? AND status IN('pending','join_request') AND team_id IN(SELECT id FROM teams WHERE hackathon_id=?)", (m['user_id'], m['id'], t['hackathon_id']))
    refresh_complete(c, t['id'])
    push([m['user_id'], t['creator_id']], {'type': 'team_updated', 'team_id': t['id']})
def respond(h, c, b, mid, kind, who):
    uid = need(h); m = c.execute('SELECT * FROM team_members WHERE id=? AND status=?', (mid, kind)).fetchone()
    if not m: raise Err('Not found or already answered', 404)
    t = team_view(c, m['team_id'])
    if (m['user_id'] if who == 'user' else t['creator_id']) != uid: raise Err('Not allowed', 403)
    if b.get('action') not in ('accept', 'decline'): raise Err('action must be accept or decline')
    if b['action'] == 'accept':
        if t['is_complete']: raise Err('Team is already complete')
        if my_team(c, t['hackathon_id'], m['user_id']): raise Err('User is already on a team')
        if not c.execute('SELECT 1 FROM registrations WHERE hackathon_id=? AND user_id=?', (t['hackathon_id'], m['user_id'])).fetchone(): reg_insert(c, t['hackathon_id'], m['user_id'], 'A', {})
        accept(c, m, t)
    else: c.execute("UPDATE team_members SET status='rejected' WHERE id=?", (mid,))
    return {'ok': True}
@route('POST', r'/invitations/(\d+)/respond')
def resp_inv(h, c, b, i): return respond(h, c, b, i, 'pending', 'user')
@route('POST', r'/join-requests/(\d+)/respond')
def resp_jr(h, c, b, i): return respond(h, c, b, i, 'join_request', 'leader')
@route('GET', '/user/invitations')
def my_inv(h, c, b):
    return {'invitations': [dict(r) for r in c.execute("SELECT m.id,t.name team_name,t.id team_id,hk.title hackathon,hk.id hackathon_id,u.anonymous_username invited_by FROM team_members m JOIN teams t ON t.id=m.team_id JOIN hackathons hk ON hk.id=t.hackathon_id JOIN users u ON u.id=t.creator_id WHERE m.user_id=? AND m.status='pending'", (need(h),))]}
def incoming_jr(c, uid):
    return [dict(r) for r in c.execute("SELECT m.id,t.name team_name,hk.title hackathon,u.anonymous_username requester,m.user_id requester_id,hk.id hackathon_id FROM team_members m JOIN teams t ON t.id=m.team_id JOIN hackathons hk ON hk.id=t.hackathon_id JOIN users u ON u.id=m.user_id WHERE t.creator_id=? AND m.status='join_request'", (uid,))]
@route('GET', '/user/registrations')
def my_regs(h, c, b):
    uid = need(h); out = []
    for r in c.execute('SELECT g.*,hk.title,hk.event_date FROM registrations g JOIN hackathons hk ON hk.id=g.hackathon_id WHERE g.user_id=? ORDER BY hk.event_date', (uid,)):
        t = my_team(c, r['hackathon_id'], uid); d = dict(r); d['team_status_details'] = json.loads(d['team_status_details'] or '{}'); d['team'] = team_view(c, t['id']) if t else None; out.append(d)
    return {'registrations': out}
def convo_list(c, uid):
    out = []
    for r in c.execute('SELECT * FROM conversations WHERE user1_id=? OR user2_id=? ORDER BY updated_at DESC', (uid, uid)):
        o = user(c, r['user2_id'] if r['user1_id'] == uid else r['user1_id']); last = c.execute('SELECT text FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT 1', (r['id'],)).fetchone()
        un = c.execute('SELECT COUNT(*) FROM messages WHERE conversation_id=? AND sender_id!=? AND is_read=0', (r['id'], uid)).fetchone()[0]
        out.append({'id': r['id'], 'hackathon_id': r['hackathon_id'], 'other': pub(o), 'last': last['text'] if last else '', 'unread': un, 'online': o['id'] in SOCKS, 'blocked': blocked(c, uid, o['id'])})
    return out
@route('GET', '/user/dashboard')
def dashboard(h, c, b):
    uid = need(h); regs = my_regs(h, c, b)['registrations']; hosted = [dict(r) for r in c.execute('SELECT * FROM hackathons WHERE created_by=?', (uid,))]
    inv = my_inv(h, c, b)['invitations']; jr = incoming_jr(c, uid); cv = convo_list(c, uid)
    return {'stats': {'registered': len(regs), 'hosted': len(hosted), 'pending_invitations': len(inv), 'active_chats': len(cv)},
            'registrations': regs, 'hosted': hosted, 'invitations': inv, 'join_requests': jr, 'conversations': cv, 'upcoming': [{'title': r['title'], 'event_date': r['event_date']} for r in regs]}

# ---------- chat & safety ----------
def my_convo(c, cid, uid):
    r = c.execute('SELECT * FROM conversations WHERE id=? AND (user1_id=? OR user2_id=?)', (cid, uid, uid)).fetchone()
    if not r: raise Err('Conversation not found', 404)
    return r
@route('GET', '/conversations')
def convos(h, c, b): return {'conversations': convo_list(c, need(h))}
@route('POST', '/conversations')
def start_convo(h, c, b):
    uid = need(h); o = int(b.get('user_id', 0)); hid = int(b.get('hackathon_id', 0))
    if o == uid or not user(c, o): raise Err('Invalid user')
    if blocked(c, uid, o): raise Err('Messaging unavailable', 403)
    a, z = sorted([uid, o]); c.execute('INSERT OR IGNORE INTO conversations(hackathon_id,user1_id,user2_id) VALUES(?,?,?)', (hid, a, z))
    return {'id': c.execute('SELECT id FROM conversations WHERE hackathon_id=? AND user1_id=? AND user2_id=?', (hid, a, z)).fetchone()[0]}
def add_msg(c, cid, uid, text):
    r = my_convo(c, cid, uid); o = r['user2_id'] if r['user1_id'] == uid else r['user1_id']
    if blocked(c, uid, o): raise Err('Messaging unavailable', 403)
    text = (text or '').strip()[:2000]
    if not text: raise Err('Message is empty')
    mid = c.execute('INSERT INTO messages(conversation_id,sender_id,text) VALUES(?,?,?)', (cid, uid, text)).lastrowid
    c.execute('UPDATE conversations SET updated_at=CURRENT_TIMESTAMP WHERE id=?', (cid,))
    return {'id': mid, 'conversation_id': cid, 'sender': user(c, uid)['anonymous_username'], 'sender_id': uid, 'text': text}, o
@route('GET', r'/conversations/(\d+)/messages')
def msgs(h, c, b, cid):
    uid = need(h); my_convo(c, cid, uid); c.execute('UPDATE messages SET is_read=1 WHERE conversation_id=? AND sender_id!=?', (cid, uid))
    return {'messages': [dict(r) | {'mine': r['sender_id'] == uid} for r in c.execute('SELECT id,sender_id,text,created_at FROM messages WHERE conversation_id=? ORDER BY id', (cid,))]}
@route('POST', r'/conversations/(\d+)/messages')
def send(h, c, b, cid):
    uid = need(h); m, o = add_msg(c, cid, uid, b.get('text')); c.commit(); push([uid, o], {'type': 'message', 'message': m}); return m
@route('POST', r'/users/(\d+)/block')
def block(h, c, b, oid):
    uid = need(h)
    if oid == uid or not user(c, oid): raise Err('Invalid user')
    c.execute('INSERT OR IGNORE INTO blocks(blocker_id,blocked_id) VALUES(?,?)', (uid, oid)); return {'ok': True}
@route('POST', r'/users/(\d+)/report')
def report(h, c, b, oid):
    uid = need(h)
    if not user(c, oid): raise Err('Invalid user', 404)
    c.execute('INSERT INTO reports(reporter_id,reported_id,hackathon_id,reason) VALUES(?,?,?,?)', (uid, oid, b.get('hackathon_id'), (b.get('reason') or '')[:500])); return {'ok': True}

HEAVY = {'/api/auth/login', '/api/auth/register'}
@route('GET', '/health')
def health(h, c, b): return {'ok': True}
class API(tornado.web.RequestHandler):
    def run(self, f, args):
        c = conn()
        try:
            body = json.loads(self.request.body) if self.request.body else {}
            r = f(self, c, body, *args); c.commit(); return 200, r
        except Err as e: c.rollback(); return e.code, {'error': str(e)}
        except (ValueError, KeyError, TypeError): c.rollback(); return 400, {'error': 'Invalid request'}
        except sqlite3.IntegrityError as e: c.rollback(); return 409, {'error': 'Conflict: ' + str(e)}
        finally: c.close()
    async def handle(self):
        for m, rx, f in ROUTES:
            mo = rx.match(self.request.path) if m == self.request.method else None
            if not mo: continue
            args = [int(x) for x in mo.groups()]
            if self.request.path in HEAVY:  # password hashing runs off the event loop so other requests are not blocked
                code, r = await tornado.ioloop.IOLoop.current().run_in_executor(None, self.run, f, args)
            else: code, r = self.run(f, args)
            self.set_status(code); self.set_header('Content-Type', 'application/json'); return self.write(json.dumps(r))
        self.set_status(404); self.write({'error': 'Not found'})
    get = post = put = delete = handle

class WS(tornado.websocket.WebSocketHandler):
    def open(self):
        v = self.get_secure_cookie('uid')
        if not v: return self.close(4401)
        self.uid = int(v); SOCKS.setdefault(self.uid, set()).add(self)
    def on_close(self):
        if hasattr(self, 'uid'): SOCKS.get(self.uid, set()).discard(self)
    def on_message(self, raw):
        d = json.loads(raw); c = conn()
        try:
            if d.get('type') == 'send_message':
                m, o = add_msg(c, int(d['conversation_id']), self.uid, d.get('text')); c.commit(); push([self.uid, o], {'type': 'message', 'message': m})
            elif d.get('type') == 'typing':
                r = my_convo(c, int(d['conversation_id']), self.uid); push([r['user2_id'] if r['user1_id'] == self.uid else r['user1_id']], {'type': 'typing', 'conversation_id': r['id']})
        except Err as e: self.write_message(json.dumps({'type': 'error', 'error': str(e)}))
        finally: c.close()

def make_app():
    st = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')
    return tornado.web.Application([(r'/api/chat/ws', WS), (r'/api/.*', API), (r'/()', tornado.web.StaticFileHandler, {'path': st, 'default_filename': 'index.html'}),
        (r'/(.*)', tornado.web.StaticFileHandler, {'path': st})], cookie_secret=os.environ.get('HACKMATE_SECRET', 'dev-secret-change-me'), compress_response=True)
if __name__ == '__main__':
    seed(); make_app().listen(int(os.environ.get('PORT', 5000)), address='0.0.0.0'); print('HackMate running'); tornado.ioloop.IOLoop.current().start()
